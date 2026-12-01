"""Read frames only from the Windows picker helper or an explicit offline fixture."""

from pathlib import Path
from collections import deque
import subprocess
import sys
from threading import Condition, Event, Thread
from time import perf_counter
from typing import BinaryIO

from PIL import Image

from .augment_advice import OFFER_STAGES
from .augment_capture import OfferReader
from .board_capture import BoardReader
from .hud import HudReader, Layout, ROOT
from .service import CaptureStatus, Feed
from .shop import ShopReader
from .state import FRESH_SECONDS, ConfirmReadings

MAX_PIXELS = 16_000_000
STATUSES: dict[bytes, CaptureStatus] = {
    b"PICKING": "picking",
    b"CAPTURING": "capturing",
    b"DECLINED": "declined",
    b"ENDED": "ended",
    b"UNSUPPORTED": "unsupported",
    b"ERROR": "error",
}


def read_packet(stream: BinaryIO) -> CaptureStatus | tuple[Image.Image, float] | None:
    line = stream.readline(100)
    if not line:
        return None
    if not line.endswith(b"\n"):
        raise ValueError("Invalid capture packet")
    line = line.strip()
    if line in STATUSES:
        return STATUSES[line]
    tag, width, height, ticks = line.split()
    if tag != b"FRAME":
        raise ValueError("Unknown capture packet")
    width, height, ticks = int(width), int(height), int(ticks)
    if width < 1 or height < 1 or width * height > MAX_PIXELS or ticks < 0:
        raise ValueError("Invalid frame dimensions or timestamp")
    size = width * height * 4
    data = stream.read(size)
    if len(data) != size:
        raise ValueError("Incomplete capture frame")
    return Image.frombytes("RGB", (width, height), data, "raw", "BGRX"), ticks / 10_000_000


class CaptureWorker:
    def __init__(self, feed: Feed, fixture: Path | None = None) -> None:
        self.feed = feed
        self.fixture = fixture
        self.stop = Event()
        self.thread = Thread(target=self.run, daemon=True)
        self.last_layout: Layout | None = None
        self.offer_reader: OfferReader | None = None
        self.shop_reader: ShopReader | None = None
        self.board_reader: BoardReader | None = None
        self.offer_stage: tuple[str, float] | None = None

    def run(self) -> None:
        reader = None
        try:
            if self.fixture is None and sys.platform != "win32":
                self.feed.set_capture("unsupported")
                return
            reader = HudReader()
            self.offer_reader = OfferReader(reader.ocr)
            self.shop_reader = ShopReader(reader.ocr, reader.pool)
            self.board_reader = BoardReader(reader.ocr)
            confirmed = ConfirmReadings()
            if self.fixture is not None:
                self.feed.set_capture("fixture")
                with Image.open(self.fixture) as asset:
                    frames = asset.convert("RGB")
                while not self.stop.is_set():
                    timestamp = perf_counter()
                    self.feed.frame_received(frames.size)
                    self.analyze(reader, confirmed, frames, timestamp)
                    self.stop.wait(0.45)
            else:
                self.native(reader, confirmed)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            self.feed.set_capture("error", str(error)[:240])
            print(f"Capture stopped: {error}", file=sys.stderr, flush=True)
        finally:
            if reader is not None:
                reader.close()

    def analyze(self, reader: HudReader, confirmed: ConfirmReadings, image: Image.Image, timestamp: float) -> None:
        observation = reader.observe(image)
        layout_changed = observation.layout != self.last_layout
        if layout_changed:
            confirmed.reset()
        self.last_layout = observation.layout
        readings = confirmed.update(observation.readings, timestamp)
        catalog, _ = self.feed.catalog()
        offer = None
        if observation.visible_stage in OFFER_STAGES:
            self.offer_stage = observation.visible_stage, timestamp
        elif observation.visible_stage is not None:
            self.offer_stage = None
        if self.offer_reader and self.offer_stage and timestamp - self.offer_stage[1] < FRESH_SECONDS:
            stage = self.offer_stage[0]
            offer = self.offer_reader.read(image, observation.layout, stage, catalog)
            if offer is not None:
                self.offer_stage = stage, timestamp
        shop = self.shop_reader.read(image, observation.layout, catalog, timestamp) if self.shop_reader else None
        roster = None
        if self.board_reader:
            home_hud = observation.visible_stage is not None and observation.readings["level"].value is not None
            shop_visible = shop is not None and any(slot.champion is not None for slot in shop.slots)
            roster = self.board_reader.read(image, observation.layout, catalog, timestamp, home_hud, shop_visible)
        if perf_counter() - timestamp >= FRESH_SECONDS:
            confirmed.reset()
            if self.shop_reader:
                self.shop_reader.agreement.reset()
            if self.board_reader:
                self.board_reader.reset()
        self.feed.update(readings, timestamp, {
            "frameSize": image.size,
            "layout": observation.layout.name,
            "viewport": observation.layout.viewport,
            "layoutChanged": layout_changed,
            "hudScaleTried": observation.layout.scale,
            "missingAnchors": observation.missing_anchors,
            "candidates": {field: reading.value for field, reading in observation.readings.items()},
            "confirmed": [field for field, reading in readings.items() if reading.value is not None],
            "attempts": observation.attempts,
            "roster": self.board_reader.last_attempt if self.board_reader else None,
        }, offer, shop, roster)

    def native(self, reader: HudReader, confirmed: ConfirmReadings) -> None:
        packaged = ROOT / "capture" / "tft-capture.exe"
        executable = packaged if packaged.is_file() else ROOT / "build" / "tft-capture.exe"
        last_timestamp = -1.0
        with subprocess.Popen(
            [str(executable)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ) as child:
            # Drain the pipe even while OCR is busy and retain only the newest unread frame.
            pending: deque[tuple[Image.Image, float]] = deque(maxlen=1)
            ready = Condition()
            finished = False

            def receive() -> None:
                nonlocal finished
                try:
                    status: CaptureStatus = "picking"
                    while not self.stop.is_set():
                        packet = read_packet(child.stdout)
                        if packet is None:
                            if not self.stop.is_set():
                                self.feed.set_capture("ended" if child.wait(timeout=2) == 0 else "error")
                            break
                        if isinstance(packet, str):
                            status = packet
                            self.feed.set_capture(status, "Windows capture helper reported an error" if status == "error" else None)
                            if status not in ("picking", "capturing"):
                                break
                            continue
                        self.feed.frame_received(packet[0].size)
                        with ready:
                            if pending:
                                self.feed.frame_skipped("Newer frame arrived while OCR was busy")
                            pending.append(packet)
                            ready.notify()
                except (OSError, ValueError, subprocess.SubprocessError) as error:
                    if not self.stop.is_set():
                        self.feed.set_capture("error", str(error)[:240])
                finally:
                    with ready:
                        finished = True
                        ready.notify()

            pipe_reader = Thread(target=receive, daemon=True)
            pipe_reader.start()
            try:
                while not self.stop.is_set():
                    with ready:
                        ready.wait_for(lambda: pending or finished or self.stop.is_set(), timeout=0.25)
                        if finished or self.stop.is_set():
                            break
                        if not pending:
                            continue
                        image, timestamp = pending.pop()
                    age = perf_counter() - timestamp
                    if timestamp <= last_timestamp or not 0 <= age < FRESH_SECONDS:
                        reason = "Frame timestamp did not advance" if timestamp <= last_timestamp else f"Frame timestamp outside freshness window ({round(age * 1000)} ms old)"
                        self.feed.frame_skipped(reason)
                        confirmed.reset()
                        continue
                    if timestamp - last_timestamp > FRESH_SECONDS:
                        confirmed.reset()
                    last_timestamp = timestamp
                    self.analyze(reader, confirmed, image, timestamp)
            finally:
                if child.poll() is None:
                    child.terminate()
                pipe_reader.join(timeout=2)

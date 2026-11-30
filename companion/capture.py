"""Read frames only from the Windows picker helper or an explicit offline fixture."""

from pathlib import Path
import subprocess
import sys
from threading import Event, Thread
from time import perf_counter
from typing import BinaryIO

from PIL import Image

from .hud import HudReader, ROOT
from .service import CaptureStatus, FRESH_SECONDS, Feed
from .state import ConfirmReadings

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

    def run(self) -> None:
        reader = None
        try:
            if self.fixture is None and sys.platform != "win32":
                self.feed.set_capture("unsupported")
                return
            reader = HudReader()
            confirmed = ConfirmReadings()
            if self.fixture is not None:
                self.feed.set_capture("fixture")
                with Image.open(self.fixture) as asset:
                    frames = asset.convert("RGB")
                while not self.stop.is_set():
                    timestamp = perf_counter()
                    self.feed.update(confirmed.update(reader.read(frames)), timestamp)
                    self.stop.wait(0.45)
            else:
                self.native(reader, confirmed)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            self.feed.set_capture("error")
            print(f"Capture stopped: {error}", file=sys.stderr, flush=True)
        finally:
            if reader is not None:
                reader.close()

    def native(self, reader: HudReader, confirmed: ConfirmReadings) -> None:
        packaged = ROOT / "capture" / "tft-capture.exe"
        executable = packaged if packaged.is_file() else ROOT / "build" / "tft-capture.exe"
        last_timestamp = -1.0
        status: CaptureStatus = "picking"
        with subprocess.Popen(
            [str(executable)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ) as child:
            # Termination releases any pending pipe read when the server shuts down.
            def stop_helper() -> None:
                self.stop.wait()
                if child.poll() is None:
                    child.terminate()

            Thread(target=stop_helper, daemon=True).start()
            try:
                while not self.stop.is_set():
                    packet = read_packet(child.stdout)
                    if packet is None:
                        break
                    if isinstance(packet, str):
                        status = packet
                        self.feed.set_capture(status)
                        if status in ("declined", "ended", "unsupported", "error"):
                            break
                        continue
                    im, timestamp = packet
                    if not (timestamp > last_timestamp and 0 <= perf_counter() - timestamp < FRESH_SECONDS):
                        confirmed.previous.clear()
                        continue
                    if timestamp - last_timestamp > FRESH_SECONDS:
                        confirmed.previous.clear()
                    last_timestamp = timestamp
                    self.feed.update(confirmed.update(reader.read(im)), timestamp)
                if status in ("picking", "capturing") and not self.stop.is_set():
                    self.feed.set_capture("error" if child.wait(timeout=2) else "ended")
            finally:
                if child.poll() is None:
                    child.terminate()

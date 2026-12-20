"""Read frames only from the Windows picker helper or an explicit offline fixture."""

from pathlib import Path
from collections import deque
from dataclasses import dataclass
import subprocess
import sys
from threading import Condition, Event, Lock, Thread
from time import perf_counter
from typing import BinaryIO

import numpy as np
from PIL import Image

from .academy_overlay import AcademyOverlayReader
from .augment_advice import OFFER_STAGES
from .augment_capture import OfferReader, reroll_button_row
from .board_items import BoardItemReader, return_home
from .carousel_advice import PVE_OPENER
from .carousel_capture import CarouselReader, HeldAugmentReader, carousel_round, viewport_frame
from .hud import HudReader, HudView, Layout, ROOT
from .item_bench import ItemBenchReader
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
SCAN_MESSAGES = {
    "Return Home control visible": "Return to your board to scan items.",
    "Chooser or carousel visible": "Return to your board to scan items.",
    "board health bars unconfirmed": "No friendly unit bars were readable.",
    "item catalog unavailable": "Item data is unavailable right now.",
    "equipped items unread": "No readable icons on your units or tray.",
}


def timed(timings: dict, name: str, reader, *args, **kwargs):
    started = perf_counter()
    try:
        return reader(*args, **kwargs)
    finally:
        timings[name] = round((perf_counter() - started) * 1000, 1)


@dataclass
class RingMode:
    stage: str
    layout: Layout
    size: tuple[int, int]
    last_stage_check: float
    last_icon: float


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
        self._thread_lock = Lock()
        self._match = None
        self.last_layout: Layout | None = None
        self.last_frame_size: tuple[int, int] | None = None
        self.academy_overlay: AcademyOverlayReader | None = None
        self.offer_reader: OfferReader | None = None
        self.shop_reader: ShopReader | None = None
        self.item_reader: ItemBenchReader | None = None
        self.board_reader: BoardItemReader | None = None
        self.carousel_reader: CarouselReader | None = None
        self.ring_mode: RingMode | None = None
        self.held_reader: HeldAugmentReader | None = None
        self.offer_stage: tuple[str, float] | None = None
        self.offer_layout: tuple[tuple[int, int], Layout] | None = None
        self.checked_chooser_stage: str | None = None
        self.match_stage: str | None = None
        self.match_stage_at: float | None = None

    def restart(self) -> None:
        with self._thread_lock:
            if not self.thread.is_alive() and not self.stop.is_set() and sys.platform == "win32" and self.fixture is None:
                self.thread = Thread(target=self.run, daemon=True)
                self.thread.start()

    def run(self) -> None:
        reader = None
        try:
            if self.fixture is None and sys.platform != "win32":
                self.feed.set_capture("unsupported")
                return
            reader = HudReader()
            self.academy_overlay = AcademyOverlayReader(reader.ocr)
            self.offer_reader = OfferReader(reader.ocr)
            self.shop_reader = ShopReader(reader.ocr, reader.pool)
            self.item_reader = ItemBenchReader()
            self.board_reader = BoardItemReader()
            self.carousel_reader = CarouselReader()
            self.held_reader = HeldAugmentReader()
            confirmed = ConfirmReadings()
            if self.fixture is not None:
                self.feed.set_capture("fixture")
                with Image.open(self.fixture) as asset:
                    frames = asset.convert("RGB")
                while not self.stop.is_set():
                    timestamp = perf_counter()
                    self.feed.frame_received(frames.size)
                    self.analyze(reader, confirmed, frames, timestamp)
                    self.stop.wait(0.2 if self.ring_mode else 0.45)
            else:
                self.native(reader, confirmed)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            self.feed.set_capture("error", str(error)[:240])
            print(f"Capture stopped: {error}", file=sys.stderr, flush=True)
        finally:
            if reader is not None:
                reader.close()

    def analyze_ring(self, reader: HudReader, image: Image.Image, timestamp: float) -> bool:
        mode = self.ring_mode
        if not mode or not self.carousel_reader:
            return False
        if image.size != mode.size:
            return False
        catalog, _ = self.feed.catalog()
        if catalog is None:
            return False
        if timestamp - mode.last_stage_check >= 1.5:
            stage = reader.read_stage(HudView(image, mode.layout, reader.ocr)).value
            mode.last_stage_check = timestamp
            if stage is not None and stage != mode.stage:
                return False
        ring = self.carousel_reader.read(image, mode.layout, catalog, mode.stage, False, timestamp, fast=True)
        tray = None
        if self.carousel_reader.identified:
            mode.last_icon = timestamp
            if self.item_reader:
                # The ring still uses its fast path. Only sample an already
                # located tray if its borders remain visible in this frame.
                tray = self.item_reader.read(image, mode.layout, catalog, timestamp, known_grid_only=True)
        self.feed.update({}, timestamp, carousel=ring, bench=tray, ring_only=True)
        # Let the final item disappear immediately, then return to ordinary
        # capture if the ring has been empty long enough to indicate a transition.
        if timestamp - mode.last_icon > 1.15:
            self.ring_mode = None
        return True

    def analyze(self, reader: HudReader, confirmed: ConfirmReadings, image: Image.Image, timestamp: float) -> None:
        match, reset_at = self.feed.match_marker()
        if reset_at is not None and timestamp < reset_at:
            return
        if self._match is not None and match != self._match:
            confirmed.reset()
            self.ring_mode = self.last_layout = self.offer_stage = self.offer_layout = None
            self.checked_chooser_stage = None
            self.match_stage = self.match_stage_at = None
            if self.carousel_reader:
                self.carousel_reader.reset()
            if self.board_reader:
                self.board_reader = BoardItemReader()
            if self.item_reader:
                self.item_reader = ItemBenchReader()
            if self.held_reader:
                self.held_reader.reset()
            if isinstance(reader, HudReader):
                reader.frame_size = None
                if self.shop_reader:
                    self.shop_reader = ShopReader(reader.ocr, reader.pool)
                if self.academy_overlay:
                    self.academy_overlay = AcademyOverlayReader(reader.ocr)
        self._match = match
        manual_scan = self.feed.pending_item_scan(timestamp)
        if manual_scan is not None:
            self.scan_items_now(image, timestamp, manual_scan)
            return
        if self.analyze_ring(reader, image, timestamp):
            return
        if self.ring_mode:
            self.ring_mode = None
            self.carousel_reader.reset()
        started = perf_counter()
        timings = {}
        observation = timed(timings, "hud", reader.observe, image)
        layout_changed = observation.layout != self.last_layout
        if layout_changed:
            confirmed.reset()
        self.last_layout = observation.layout
        self.last_frame_size = image.size
        candidates = {**observation.readings, "xp": observation.xp}
        readings = confirmed.update(candidates, timestamp)
        catalog, _ = self.feed.catalog()
        if observation.visible_stage:
            if observation.visible_stage.startswith("1-") and self.match_stage and not self.match_stage.startswith("1-"):
                self.offer_stage = None
                self.checked_chooser_stage = None
                if self.board_reader:
                    self.board_reader = BoardItemReader()
                if self.held_reader:
                    self.held_reader.reset()
            self.match_stage = observation.visible_stage
            self.match_stage_at = timestamp
        offer = None
        chooser = {"stage": observation.visible_stage, "headingFound": None,
                   "reason": "Chooser scan skipped without a recent augment round"}
        if observation.visible_stage in OFFER_STAGES:
            if not self.offer_stage or self.offer_stage[0] != observation.visible_stage:
                self.offer_layout = None
            self.offer_stage = observation.visible_stage, timestamp
        elif observation.visible_stage is not None:
            self.offer_stage = self.offer_layout = None
            self.checked_chooser_stage = None
        stage = (self.offer_stage[0] if self.offer_stage and timestamp - self.offer_stage[1] < 2 * FRESH_SECONDS else None)
        transition = False
        if (stage is None and observation.visible_stage is None and self.match_stage_at is not None
                and timestamp - self.match_stage_at < 2 * FRESH_SECONDS):
            stage = {"1-4": "2-1", "3-1": "3-2", "4-1": "4-2"}.get(self.match_stage)
            transition = stage is not None
        own_view = observation.readings["level"].value is not None
        local_hud = own_view or observation.readings["gold"].value is not None
        chooser_layout = (self.offer_layout[1] if self.offer_layout and self.offer_layout[0] == image.size
                          else observation.layout)
        buttons = (timed(timings, "chooserCue", reroll_button_row, image, chooser_layout,
                         tracking=self.offer_layout is not None) if self.offer_reader else None)
        if stage is None and buttons is not None:
            stage = {"1-4": "2-1", "3-1": "3-2", "4-1": "4-2"}.get(observation.visible_stage)
            transition = stage is not None
        # Rims are direct evidence. Use heading OCR around an offer round when
        # the shop is hidden, or once when it is visible and the round begins.
        check_heading = stage is not None and (not local_hud or self.offer_layout is not None
                                              or stage != self.checked_chooser_stage)
        if self.offer_reader and (buttons is not None or check_heading):
            offer = timed(timings, "chooser", self.offer_reader.read, image, chooser_layout, stage, catalog,
                          button_row=buttons, buttons_checked=True)
            chooser = self.offer_reader.last_attempt
            self.checked_chooser_stage = stage
            if transition:
                chooser["trigger"] = "Visible chooser after " + self.match_stage
            elif buttons is not None:
                chooser["trigger"] = "Reroll button rims"
            self.offer_layout = (image.size, chooser_layout) if chooser.get("chooserFound") else None
            if offer is not None and stage is not None:
                self.offer_stage = stage, timestamp
        chooser_open = bool(chooser.get("chooserFound"))
        shop = (timed(timings, "shop", self.shop_reader.read, image, observation.layout, catalog, timestamp)
                if self.shop_reader and not chooser_open and local_hud else None)
        ring_stage = observation.visible_stage
        if ring_stage is None and self.match_stage_at is not None and timestamp - self.match_stage_at < FRESH_SECONDS:
            ring_stage = self.match_stage
        carousel = None
        if self.carousel_reader:
            if not own_view and not chooser_open and carousel_round(ring_stage):
                carousel = timed(timings, "carousel", self.carousel_reader.read, image, observation.layout,
                                 catalog, ring_stage, own_view, timestamp, fast=True)
            else:
                self.carousel_reader.reset()
        if carousel and self.carousel_reader.identified and carousel_round(ring_stage):
            self.ring_mode = RingMode(ring_stage, observation.layout, image.size, timestamp, timestamp)
            confirmed.reset()
        board = None
        board_attempt = None
        opener_home = False
        if self.board_reader:
            named_shop = bool(local_hud and shop and any(slot.champion for slot in shop.slots))
            shop_evidence = "Confirmed shop slot" if named_shop else None

            def verify_shop(arena: Image.Image | None = None) -> bool:
                nonlocal shop_evidence
                if shop_evidence is not None:
                    return True
                if local_hud and observation.level_anchor is not None and reader.buy_xp_visible(image, observation):
                    shop_evidence = "Buy XP label on the local shop"
                elif arena is not None and isinstance(reader, HudReader) and reader.item_scan_shop_visible(arena):
                    shop_evidence = "Shop controls visible in the arena frame"
                return shop_evidence is not None

            board = timed(timings, "board", self.board_reader.read, image, observation.layout, catalog,
                          observation.visible_stage, timestamp, home_shop=named_shop,
                          overlay=chooser_open or carousel is not None, verify_shop=verify_shop)
            if (not self.board_reader.home_view and self.item_reader and catalog is not None and local_hud
                    and observation.visible_stage in ("1-1", *PVE_OPENER) and not chooser_open and carousel is None):
                # The empty tray at 1-1 predates the first planning transition.
                # Read it for loot provenance only. The equipped-item guard stays in force.
                pixels = np.asarray(viewport_frame(image, observation.layout), dtype=np.int16)
                opener_home = not return_home(pixels) and verify_shop()
            board_attempt = {**(self.board_reader.last_attempt or {}), "homeShop": shop_evidence is not None,
                             "homeView": self.board_reader.home_view, "shopEvidence": shop_evidence, "stage": observation.visible_stage,
                             "viewport": observation.layout.viewport, "window": self.board_reader.window.reason,
                             "overlay": chooser_open or carousel is not None}
        home_planning = bool(self.board_reader and self.board_reader.home_view)
        held = None
        held_stage = observation.visible_stage
        if held_stage is None and self.match_stage_at is not None and timestamp - self.match_stage_at < 2 * FRESH_SECONDS:
            held_stage = self.match_stage
        local_board = not (board_attempt or {}).get("scouting") and not (chooser_open or carousel or carousel_round(held_stage))
        if self.held_reader and (offer and offer.stage in OFFER_STAGES or
                                local_board and self.held_reader.needs_scan(catalog, held_stage, timestamp)):
            held = timed(timings, "heldAugments", self.held_reader.observe, image, observation.layout, catalog,
                         held_stage, offer, timestamp, local_board)
        tray = None
        if self.item_reader:
            scouting = (board_attempt or {}).get("scouting")
            if scouting:
                self.item_reader.reset()
                self.item_reader.last_attempt = {"visible": False, "attempted": False, "reason": "Return Home control visible"}
            else:
                tray = timed(timings, "tray", self.item_reader.read, image, observation.layout, catalog, timestamp)
        overlay_comp = (timed(timings, "academyOverlay", self.academy_overlay.read, image, catalog)
                        if self.academy_overlay else None)
        timings["pass"] = round((perf_counter() - started) * 1000, 1)
        text_layout = observation.text_layout or observation.layout
        self.feed.update(readings, timestamp, {
            "timingsMs": timings,
            "frameSize": image.size,
            "layout": observation.layout.name,
            "viewport": observation.layout.viewport,
            "layoutChanged": layout_changed,
            "hudScaleTried": text_layout.scale,
            "textViewport": text_layout.viewport,
            "missingAnchors": observation.missing_anchors,
            "candidates": {field: reading.value for field, reading in candidates.items()},
            "confirmed": [field for field, reading in readings.items() if reading.value is not None],
            "attempts": observation.attempts,
            "xp": observation.xp_reason,
            "augmentChooser": chooser,
            "heldAugments": self.held_reader.last_attempt if self.held_reader else None,
            "itemBench": self.item_reader.last_attempt if self.item_reader else None,
            "boardItems": board_attempt,
            "academyOverlay": self.academy_overlay.last_attempt if self.academy_overlay else None,
            "carouselCandidates": len(carousel.candidates) if carousel else None,
        }, offer, shop, tray, carousel, (catalog.patch, held) if catalog and held is not None else None,
            board, academy_pin=(catalog, overlay_comp) if catalog and overlay_comp else None,
            loot_eligible=home_planning or opener_home)

    def scan_items_now(self, image: Image.Image, timestamp: float, token: float) -> None:
        layout = self.last_layout if self.last_frame_size == image.size else None
        layout = layout or Layout("Full frame", (0, 0, *image.size))
        catalog, _ = self.feed.catalog()
        board_reader, bench_reader = BoardItemReader(), ItemBenchReader()
        recent_carousel = (self.match_stage_at is not None and timestamp - self.match_stage_at < FRESH_SECONDS
                           and carousel_round(self.match_stage))
        blocked = bool(self.ring_mode or recent_carousel or reroll_button_row(image, layout) is not None)
        board = board_reader.scan_now(image, layout, catalog, overlay=blocked)
        bench = None
        if not blocked and not board_reader.last_attempt["scouting"]:
            bench = bench_reader.read(image, layout, catalog, timestamp, one_shot=True)

        reason = board_reader.last_attempt["reason"]
        if reason == "item catalog unavailable" or blocked or board_reader.last_attempt["scouting"]:
            message = SCAN_MESSAGES[reason]
        elif board is None and bench is not None:
            message = "Scanned the tray. No equipped items were readable."
        elif board is not None and not board.counts and not (bench and bench.counts):
            message = ("No items on your units or tray." if not board.unread and bench and not bench.unread
                       else "No readable icons on your units or tray.")
        elif board is None:
            message = SCAN_MESSAGES[reason]
        else:
            message = None
        self.feed.finish_item_scan(token, timestamp, board, bench, message,
                                   {"boardItems": board_reader.last_attempt, "itemBench": bench_reader.last_attempt})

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
                        self.feed.frame_received(packet[0].size, packet[1])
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
            fast_capture = False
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
                    last_timestamp = timestamp
                    self.analyze(reader, confirmed, image, timestamp)
                    if bool(self.ring_mode) != fast_capture:
                        fast_capture = bool(self.ring_mode)
                        try:
                            child.stdin.write(b"F" if fast_capture else b"N")
                            child.stdin.flush()
                        except BrokenPipeError:
                            break
            finally:
                if child.poll() is None:
                    child.terminate()
                pipe_reader.join(timeout=2)

"""Serve the most recent ranked HUD observation on loopback."""

from collections import Counter, deque
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from .augment_advice import OFFER_STAGES, AugmentPlan, MatchContext, offer_verdict, recommend
from .augment_capture import OfferReading
from .board_items import BoardReading
from .carousel_advice import RING_FRESH_SECONDS, CarouselReading, OpenerLoot, carousel_state
from .carousel_capture import artwork
from .comp_recommendation import MatchEvidence, comp_state
from .equipped_inventory import ITEM_EXPIRY_SECONDS, ITEM_MAX_FRAME_AGE, ItemLocations, remaining_targets
from .item_bench import OTHER, BenchReading, icon_art, item_bench_state
from .live_data import METATFT, RANKS, Catalog, Comp, LiveCatalog, get_json, numeric_patch
from .observation_labels import labels
from .plan_view import pinned_plan
from .shop import ShopReading, shop_state
from .site_preview import SEARCH_PAGES, framing_status
from .state import FRESH_SECONDS, HUD_FIELDS, MAX_ANALYSIS_AGE, ConfirmReadings, Field, Reading, Value, game_state

LOOPBACK = "127.0.0.1"
FEED_PORT = 8765
ITEM_SCAN_SECONDS = 30.0
CLIENT_DISCONNECTS = (ConnectionAbortedError, BrokenPipeError, ConnectionResetError)
STATUS_PAGE = Path(__file__).with_name("status.html")
VIEW_FILES = {
    "/": ("main.html", "text/html; charset=utf-8"),
    "/status": ("status.html", "text/html; charset=utf-8"),
    "/main.css": ("main.css", "text/css; charset=utf-8"),
    "/main.js": ("main.js", "text/javascript; charset=utf-8"),
    "/item_advisor.js": ("item_advisor.js", "text/javascript; charset=utf-8"),
    "/smeech.js": ("smeech.js", "text/javascript; charset=utf-8"),
    "/ring.js": ("ring.js", "text/javascript; charset=utf-8"),
    "/comp_icons.js": ("comp_icons.js", "text/javascript; charset=utf-8"),
    "/carousel.js": ("carousel.js", "text/javascript; charset=utf-8"),
    "/carousel.css": ("carousel.css", "text/css; charset=utf-8"),
}

type CaptureStatus = Literal["picking", "capturing", "declined", "ended", "error", "unsupported", "fixture"]


def valid_plan(entry: dict) -> bool:
    if not isinstance(entry, dict) or set(entry) - {"completedOverrides", "enteredAugments", "urgent", "selection", "componentPins"} != {
        "id", "match", "components", "queue", "completed"
    }:
        return False
    ident, match, components, queue, completed = (entry[key] for key in ("id", "match", "components", "queue", "completed"))
    if (ident is not None and (not isinstance(ident, str) or len(ident) > 120)) or type(match) is not int:
        return False
    selection = entry.get("selection", "manual")
    if selection not in ("manual", "sync", "reset") or (selection == "reset" and ident is not None):
        return False
    if not isinstance(components, dict) or any(
        key not in labels()[0] or type(count) is not int or not 0 <= count <= 99 for key, count in components.items()
    ):
        return False
    overrides = entry.get("completedOverrides", [])
    pins = entry.get("componentPins", [])
    if (not isinstance(pins, list) or len(pins) > len(labels()[0])
            or any(not isinstance(key, str) or key not in labels()[0] for key in pins)):
        return False
    entered_augments = entry.get("enteredAugments", [])
    if (not isinstance(entered_augments, list) or len(entered_augments) > len(OFFER_STAGES)
            or any(ident is not None and (not isinstance(ident, str) or len(ident) > 120) for ident in entered_augments)
            or type(entry.get("urgent", False)) is not bool):
        return False
    return (isinstance(queue, list) and len(queue) <= 128 and all(isinstance(row, list) and len(row) == 2
            and all(isinstance(part, str) and len(part) <= 120 for part in row) for row in queue)
            and isinstance(completed, list) and len(completed) <= 128
            and all(isinstance(item, str) and len(item) <= 120 for item in completed)
            and isinstance(overrides, list) and len(overrides) <= 128
            and all(isinstance(item, str) and len(item) <= 120 for item in overrides))


class Feed:
    def __init__(self, catalog: LiveCatalog | None = None) -> None:
        self._lock = Lock()
        self._capture: CaptureStatus = "picking"
        self._captured: float | None = None
        self._analysis_finished: float | None = None
        self._updated_at: str | None = None
        self._readings: dict[Field, Reading] = {}
        self._last_known: dict[Field, tuple[Value, str]] = {}
        self._game = None
        self._readable = False
        self._received = 0
        self._analyzed = 0
        self._skipped = 0
        self._frame_size: tuple[int, int] | None = None
        self._received_at: float | None = None
        self._stream_since: float | None = None
        self._last_attempt: dict | None = None
        self._item_history: deque[dict] = deque(maxlen=12)
        self._last_skip: str | None = None
        self._capture_error: str | None = None
        self._catalog = catalog
        self._comp: str | None = None
        self._pin_source: Literal["manual", "hero"] | None = None
        self._overlay_comp: str | None = None
        self._overlay_votes = ConfirmReadings(("comp",))
        self._offer: tuple[OfferReading, float] | None = None
        self._chooser_stage: str | None = None
        self._chooser_offer: OfferReading | None = None
        self._chooser_misses = 0
        self._popup_view: dict | None = None
        self._popup_sample: tuple[int, str | None, str] | None = None
        self._chooser_revision = 0
        self._spent_titles: dict[int, str] = {}
        self._shop: tuple[ShopReading, float] | None = None
        self._bench: tuple[BenchReading, float] | None = None
        self._bench_known: tuple[BenchReading, float] | None = None
        self._board: tuple[BoardReading, float] | None = None
        self._board_current = False
        self._inventory_finished: float | None = None
        self._locations = ItemLocations()
        self._component_pins: tuple[str, ...] = ()
        self._carousel: tuple[CarouselReading, float] | None = None
        self._ring_only = False
        self._held: tuple[str, tuple[tuple[str, str], ...]] | None = None
        self._hero_lock: tuple[str, str] | None = None
        self._before_hero = None
        self._marked_augments: dict[str, str] = {}
        self._item_scan: tuple[float, str, str | None] | None = None
        self._last_item_scan: dict | None = None
        self._loot = OpenerLoot()
        self._loot_patch: str | None = None
        self._last_stage: str | None = None
        self._match = 0
        self._reset_at: float | None = None
        self._entered: dict[str, int] = {}
        self._queue: tuple[tuple[str, str], ...] | None = None
        self._completed: tuple[str, ...] = ()
        self._completed_overrides: frozenset[str] = frozenset()
        self._entered_augments: tuple[str | None, ...] = ()
        self._urgent = False

    def catalog(self):
        return self._catalog.read() if self._catalog is not None else (None, "unavailable")

    def request_item_scan(self) -> float:
        with self._lock:
            if self._item_scan and self.item_scan_result(perf_counter())["status"] == "pending":
                return self._item_scan[0]
            token = perf_counter()
            self._item_scan = ((token, "pending", None) if self._capture in ("capturing", "fixture")
                               else (token, "empty", "No game capture is active."))
            return token

    def item_scan_result(self, now: float) -> dict | None:
        if self._item_scan is None:
            return None
        token, status, message = self._item_scan
        if status == "pending" and now - token >= ITEM_SCAN_SECONDS:
            status, message = "empty", "Still waiting for a fresh game frame. Try Analyze again."
        result = {"id": token, "status": status}
        if message is not None:
            result["message"] = message
        return result

    def pending_item_scan(self, captured: float) -> float | None:
        with self._lock:
            scan = self.item_scan_result(perf_counter())
            return scan["id"] if scan and scan["status"] == "pending" and captured >= scan["id"] else None

    def finish_item_scan(self, token: float, captured: float, board: BoardReading | None, bench: BenchReading | None,
                         message: str | None, attempt: dict) -> None:
        with self._lock:
            now = perf_counter()
            if (self.item_scan_result(now) != {"id": token, "status": "pending"}
                    or captured < token or self._capture not in ("capturing", "fixture")):
                return
            self._last_item_scan = {**attempt, "frameAgeAtCompletionMs": round((now - captured) * 1000)}
            if not 0 <= now - captured < ITEM_MAX_FRAME_AGE:
                self._item_scan = token, "empty", "The scan took too long. Try Analyze again."
                return
            if board is not None or bench is not None:
                self._record_inventory(bench, board, captured, now)
            confirmed = any(reading and (reading.counts or not reading.unread) for reading in (board, bench))
            self._item_scan = (token, "read", message) if confirmed else (
                token, "empty", message or "No readable items on your board or tray.")

    def _record_inventory(self, bench: BenchReading | None, board: BoardReading | None,
                          captured: float, finished: float) -> None:
        self._bench = (bench, captured) if bench is not None else None
        if bench and (bench.counts or not bench.unread):
            self._bench_known = bench, captured
        self._board_current = board is not None
        if board is not None:
            self._board = board, captured
        if bench is None and board is None:
            return
        self._inventory_finished = finished
        patch = bench.patch if bench is not None else board.patch
        catalog, _ = self.catalog()
        recipes = ({item.id: item.recipe for item in catalog.items if item.recipe}
                   if catalog and catalog.patch == patch else {})
        self._locations.record(patch, Counter(dict(bench.counts)) if bench is not None else None,
                               Counter(dict(board.counts)) if board is not None and board.patch == patch else None,
                               recipes, captured, tray_partial=bool(bench and bench.unread),
                               board_partial=bool(board and board.unread),
                               tray_cleared=Counter(dict(bench.cleared)) if bench else None)

    def held_augments(self, catalog: Catalog | None) -> dict[str, str]:
        detected = dict(self._held[1]) if self._held and catalog and self._held[0] == catalog.patch else {}
        entered = {stage: ident for stage, ident in zip(OFFER_STAGES, self._entered_augments) if ident}
        return {**detected, **entered, **self._marked_augments}

    def mark_augment(self, match: int, stage: str, ident: str) -> bool:
        with self._lock:
            if match != self._match:
                return False
            catalog, _ = self.catalog()
            if self._marked_augments.get(stage) == ident:
                del self._marked_augments[stage]
            else:
                offer = self._chooser_offer
                if not (catalog and offer and offer.patch == catalog.patch and offer.stage == stage and ident in offer.ids):
                    return False
                self._marked_augments[stage] = ident
            # An explicit correction can undo the anchor it displaced. Icon
            # misses alone still leave a confirmed hero lock in place.
            if self._hero_lock and catalog:
                locked = next((comp for comp in catalog.comps if comp.id == self._hero_lock[0]), None)
                if locked and locked.featured not in self.held_augments(catalog).values():
                    comp, queue, source = self._before_hero
                    if comp != self._comp:
                        self._comp, self._queue = comp, queue
                    self._pin_source = source
                    self._hero_lock = self._before_hero = None
            self.lock_hero_goal(catalog)
            self._popup_sample = None
            return True

    def lock_hero_goal(self, catalog: Catalog | None) -> None:
        if self._hero_lock or catalog is None or self._comp is None:
            return
        taken = self.held_augments(catalog)
        hero_ids = {ident for ident in taken.values() if ident.endswith("_HeroAugment")}
        if not hero_ids:
            return
        heroes = {a.id: a.name for a in catalog.augments if a.id in hero_ids}
        choices = [comp for comp in catalog.comps if comp.featured in heroes]
        if choices:
            chosen = next((comp for comp in choices if comp.id == self._comp), choices[0])
            self._before_hero = self._comp, self._queue, self._pin_source
            self._hero_lock = chosen.id, heroes[chosen.featured]
            if self._comp != chosen.id:
                self._comp, self._queue = chosen.id, None
            self._pin_source = "hero"

    def set_comp(self, ident: str | None) -> bool:
        with self._lock:
            catalog, _ = self.catalog()
            self.lock_hero_goal(catalog)
            if self._hero_lock:
                return ident == self._hero_lock[0]
            if ident is not None and (catalog is None or not any(c.id == ident for c in catalog.comps)):
                return False
            self._comp = ident
            self._pin_source = "manual" if ident is not None else None
            self._queue = None
            return True

    def set_plan(self, entry: dict) -> bool:
        with self._lock:
            if entry["match"] != self._match:
                return False
            catalog, _ = self.catalog()
            ident = entry["id"]
            self.lock_hero_goal(catalog)
            if self._hero_lock and ident != self._hero_lock[0]:
                return False
            selection = entry.get("selection", "manual")
            if selection == "sync" and ident != self._comp:
                return False
            if ident is not None and (not catalog or not any(c.id == ident for c in catalog.comps)):
                return False
            items = {item.id for item in catalog.items if item.kind != "components"} if catalog else set()
            champions = {champ.id for champ in catalog.champions} if catalog else set()
            if any(item not in items or holder and holder not in champions for item, holder in entry["queue"]):
                return False
            overrides = entry.get("completedOverrides", [])
            if any(item not in items for item in (*entry["completed"], *overrides)):
                return False
            self._comp = ident
            if selection != "sync" and not self._hero_lock:
                self._pin_source = "manual" if selection == "manual" and ident is not None else None
            if selection == "reset":
                self.close_chooser()
            self._entered = entry["components"].copy()
            self._component_pins = tuple(entry.get("componentPins", ()))
            self._queue = tuple((item, holder) for item, holder in entry["queue"])
            self._completed = tuple(entry["completed"])
            self._completed_overrides = frozenset((*entry["completed"], *overrides))
            self._entered_augments = tuple(entry.get("enteredAugments", ()))
            self.lock_hero_goal(catalog)
            self._urgent = entry.get("urgent", False)
            return True

    def clear_plan(self) -> None:
        self._comp = None
        self._pin_source = None
        self._overlay_comp = None
        self._overlay_votes.reset()
        self._entered.clear()
        self._component_pins = ()
        self._locations = ItemLocations()
        self.close_chooser()
        self._queue = None
        self._completed = ()
        self._completed_overrides = frozenset()
        self._entered_augments = ()
        self._hero_lock = self._before_hero = None
        self._marked_augments.clear()
        self._item_scan = None
        self._last_item_scan = None
        self._urgent = False
        self._board, self._board_current = None, False
        self._inventory_finished = None
        self._bench_known = None
        self._item_history.clear()

    def clear_game(self, timestamp: float) -> None:
        self._match += 1
        self._reset_at = timestamp
        self.clear_plan()
        self._captured = self._analysis_finished = self._updated_at = None
        self._readings = {}
        self._last_known.clear()
        self._game = None
        self._readable = False
        self._offer = self._shop = self._bench = self._carousel = self._held = None
        self._ring_only = False
        self._loot = OpenerLoot()
        self._loot_patch = self._last_stage = None
        self._received = self._analyzed = self._skipped = 0
        self._stream_since = self._received_at = self._frame_size = self._last_attempt = self._last_skip = None
        self._capture_error = None

    def new_game(self) -> int:
        with self._lock:
            self.clear_game(perf_counter())
            if self._catalog is not None:
                self._catalog.refresh_now()
            return self._match

    def match_marker(self) -> tuple[int, float | None]:
        with self._lock:
            return self._match, self._reset_at

    def set_capture(self, status: CaptureStatus, error: str | None = None) -> None:
        with self._lock:
            self._capture = status
            self._capture_error = error
            if status not in ("capturing", "fixture"):
                self._readable = False
                self._stream_since = None
                self._offer = None
                self.close_chooser()
                self._shop = None
                self._bench = None
                self._board_current = False
                self._carousel = None
            if status in ("ended", "declined", "error", "unsupported"):
                self.clear_game(perf_counter())
                self._capture_error = error

    def frame_received(self, size: tuple[int, int], captured: float | None = None) -> None:
        with self._lock:
            if captured is not None and self._reset_at is not None and captured < self._reset_at:
                return
            received = perf_counter()
            if self._stream_since is None or received - self._received_at >= FRESH_SECONDS:
                self._stream_since = received
            self._received += 1
            self._frame_size = size
            self._received_at = received

    def frame_skipped(self, reason: str) -> None:
        with self._lock:
            self._skipped += 1
            self._last_skip = reason

    def observation_current(self, captured: float, now: float) -> bool:
        if not 0 <= now - captured:
            return False
        if now - captured < FRESH_SECONDS:
            return True
        # Credit the last admitted pass for its OCR time only while new frames
        # keep arriving. Once capture or analysis stalls, the values expire.
        return (now - captured < MAX_ANALYSIS_AGE
                and self._analysis_finished is not None and captured <= self._analysis_finished
                and self._stream_since is not None and self._stream_since <= self._analysis_finished
                and self._received_at is not None and self._received_at >= captured
                and 0 <= now - self._received_at < FRESH_SECONDS
                and 0 <= now - self._analysis_finished < FRESH_SECONDS)

    def inventory_current(self, captured: float, now: float) -> bool:
        return (self.observation_current(captured, now)
                or self._inventory_finished is not None and 0 <= now - self._inventory_finished < FRESH_SECONDS
                and 0 <= now - captured < ITEM_MAX_FRAME_AGE)

    def diagnostics(self) -> dict:
        with self._lock:
            now = perf_counter()
            catalog, catalog_status = self.catalog()
            return {
                "capture": self._capture,
                "catalog": {"status": catalog_status, "patch": catalog.patch if catalog else None,
                            "set": catalog.game_set if catalog else None},
                "captureError": self._capture_error,
                "framesReceived": self._received,
                "framesAnalyzed": self._analyzed,
                "framesSkipped": self._skipped,
                "frameSize": self._frame_size,
                "lastFrameReceivedAgeMs": None if self._received_at is None else round((now - self._received_at) * 1000),
                "lastSkip": self._last_skip,
                "lastAttempt": self._last_attempt,
                "lastItemScan": self._last_item_scan,
                "itemHistory": list(self._item_history),
                "manualInventory": {"components": self._entered.copy(), "completed": dict(Counter(self._completed)),
                                    "completedOverrides": sorted(self._completed_overrides)},
                "pinSource": self._pin_source,
                "ringOnly": self._ring_only,
            }

    def update(self, readings: dict[Field, Reading], captured: float, attempt: dict | None = None,
               offer: OfferReading | None = None, shop: ShopReading | None = None,
               bench: BenchReading | None = None, carousel: CarouselReading | None = None,
               held: tuple[str, tuple[tuple[str, str], ...]] | None = None,
               board: BoardReading | None = None, academy_pin: tuple[Catalog, Comp] | None = None,
               *, ring_only: bool = False, loot_eligible: bool = True) -> None:
        with self._lock:
            if self._reset_at is not None and captured < self._reset_at:
                return
            self._readings = readings
            completed = perf_counter()
            age = completed - captured
            running = self._capture in ("capturing", "fixture")
            receiving = self._received_at is not None and 0 <= completed - self._received_at < FRESH_SECONDS
            active = running and 0 <= age < (MAX_ANALYSIS_AGE if receiving else FRESH_SECONDS)
            items_active = running and 0 <= age < ITEM_MAX_FRAME_AGE
            self._ring_only = ring_only
            if ring_only:
                self._analyzed += 1
            self._analysis_finished = completed if active else None
            stage = readings.get("stage", Reading()).value
            if active and isinstance(stage, str):
                if stage.startswith("1-") and self._last_stage is not None and not self._last_stage.startswith("1-"):
                    self.clear_game(captured)
                    self._readings = readings
                    self._analysis_finished = completed
                self._last_stage = stage
            if active and academy_pin and self.catalog()[0] is academy_pin[0]:
                candidate = academy_pin[1]
                if self._overlay_comp is None or self._overlay_comp == candidate.id:
                    self._overlay_comp = candidate.id
                    self._overlay_votes.reset()
                elif self._overlay_votes.update({"comp": Reading(candidate.id)}, captured)["comp"].value is not None:
                    self._overlay_comp = candidate.id
                    self._overlay_votes.reset()
            if offer is not None and offer.stage is None and self._chooser_stage is not None:
                offer = replace(offer, stage=self._chooser_stage)
            self._offer = (offer, captured) if active and offer is not None else None
            if active:
                chooser_visible = bool(attempt and (attempt.get("augmentChooser") or {}).get("chooserFound"))
                if offer is not None and (offer.stage is None or offer.stage in OFFER_STAGES):
                    if self._chooser_stage and offer.stage and self._chooser_stage != offer.stage:
                        self.close_chooser()
                    self._chooser_stage = offer.stage or self._chooser_stage
                    self.record_chooser(offer)
                    self._chooser_misses = 0
                elif chooser_visible:
                    self._chooser_misses = 0
                elif self._chooser_offer is not None:
                    visible_round = carousel.stage if carousel is not None else stage
                    if isinstance(visible_round, str) and (
                            visible_round not in OFFER_STAGES or
                            self._chooser_stage is not None and visible_round != self._chooser_stage):
                        self.close_chooser()
                    elif readings.get("level", Reading()).value is not None:
                        self._chooser_misses += 1
                        if self._chooser_misses >= 2:
                            self.close_chooser()
            self._shop = (shop, captured) if active and shop is not None else None
            self._record_inventory(bench if items_active else None, board if items_active else None, captured, completed)
            self._carousel = (carousel, captured) if active and carousel is not None else None
            if active and held is not None:
                self._held = held
                self.lock_hero_goal(self.catalog()[0])
            if active and isinstance(stage, str):
                loot_sample = bench if loot_eligible else None
                components = None
                if loot_sample and loot_sample.patch is not None and not loot_sample.unread:
                    if self._loot_patch != loot_sample.patch:
                        self._loot = OpenerLoot()
                        self._loot_patch = loot_sample.patch
                    components = tuple((ident, count) for ident, count in loot_sample.counts if ident in labels()[0])
                self._loot.record(stage, captured, components)
            if attempt is not None:
                self._analyzed += 1
                self._last_attempt = {**attempt, "frameAgeAtCompletionMs": round(age * 1000), "frameAdmitted": active}
                tray_attempt, board_attempt = attempt.get("itemBench"), attempt.get("boardItems")
                if tray_attempt or board_attempt:
                    event = {"stage": (board_attempt or {}).get("stage") or stage,
                             "frameAdmitted": active,
                             "tray": (tray_attempt or {}).get("agreement") or (tray_attempt or {}).get("reason"),
                             "board": (board_attempt or {}).get("reason"),
                             "planning": (board_attempt or {}).get("window"),
                             "trayCounts": dict(bench.counts) if self._bench else None,
                             "boardCounts": dict(board.counts) if self._board_current else None}
                    if not self._item_history or self._item_history[-1] != event:
                        self._item_history.append(event)
            self._readable = (
                active
                and any(row.value is not None for row in readings.values())
            )
            if self._readable:
                self._captured = captured
                timestamp = datetime.now(UTC) - timedelta(seconds=age)
                self._updated_at = timestamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")
                self._game = game_state(readings)
                for field, reading in readings.items():
                    if reading.value is not None:
                        self._last_known[field] = (reading.value, self._updated_at)

    def measured(self, field: Field, live: bool) -> int | None:
        value = self._readings.get(field, Reading()).value if live else None
        return value if isinstance(value, int) else None

    def close_chooser(self) -> None:
        self._chooser_stage = None
        self._chooser_offer = None
        self._chooser_misses = 0
        self._popup_view = None
        self._popup_sample = None
        self._spent_titles.clear()

    def record_chooser(self, sample: OfferReading) -> None:
        previous = self._chooser_offer
        if previous is None or (sample.patch is not None and sample.patch != previous.patch):
            self._chooser_offer = sample
            self._spent_titles.clear()
            self._chooser_revision += 1
            return
        if sample.patch != previous.patch:
            return

        ids, availability = [], []
        changed = False
        for slot, (old, new, last_button, button) in enumerate(zip(previous.ids, sample.ids, previous.rerollable, sample.rerollable)):
            # Keep the last good title through cropped or failed OCR. A different
            # title in the same slot spends that slot's reroll. A name seen in
            # another slot is competing OCR evidence, not a new card.
            if new == self._spent_titles.get(slot):
                new = None
            replacement = bool(old and new and new != old and new not in previous.ids)
            spent = last_button is True and button is False
            if (replacement or spent) and old:
                self._spent_titles[slot] = old
            if replacement or old is None and new not in previous.ids:
                ident = new
            else:
                ident = None if spent else old
            available = last_button if button is None else button
            if replacement or last_button is False:
                available = False
            ids.append(ident)
            availability.append(available)
            changed = changed or replacement or available != last_button or bool(old is None and ident and slot in self._spent_titles)
        self._chooser_offer = OfferReading(sample.stage or previous.stage, sample.patch, tuple(ids), tuple(availability))
        latched = self._popup_view and self._popup_view["verdict"]["action"] in ("reroll", "take")
        if changed or not latched and tuple(ids) != previous.ids:
            self._chooser_revision += 1

    def augment_state(self, now: float, live: bool, catalog: Catalog | None, data_status: str,
                      selected: Comp | None, advice_comp: Comp | None, plan: AugmentPlan) -> dict:
        basis = ({"kind": "goal" if selected else "top-ranked", "id": advice_comp.id, "name": advice_comp.name}
                 if advice_comp else None)
        comps = [] if catalog is None else [
            {"id": c.id, "name": c.name, "tier": c.tier} for c in sorted(catalog.comps, key=lambda c: c.name.casefold())
        ]
        patch = catalog.patch if catalog else None
        selected_id = selected.id if selected else None
        result = {"status": "idle", "dataStatus": data_status, "patch": patch, "stage": None,
                  "selectedComp": selected_id, "basis": basis, "comps": comps, "offers": [], "popup": {"open": False}}
        offer = self._chooser_offer
        if offer is None:
            return result
        fresh = bool(self._offer and self.observation_current(self._offer[1], now))
        popup = {"open": True, "stage": self._chooser_stage, "fresh": fresh, "patch": patch,
                 "selectedComp": selected_id, "basis": basis, "offers": [], "verdict": {"action": "unavailable"}}
        result["popup"] = popup
        if catalog is None or offer.patch != patch:
            result.update(status="unavailable", stage=offer.stage)
            return result

        sample = (self._chooser_revision, selected_id, patch)
        if sample != self._popup_sample:
            ctx = MatchContext(offer.stage, self.measured("gold", live), self.measured("hp", live),
                               self.measured("level", live))
            marked = self._marked_augments.get(offer.stage)
            chooser_plan = replace(plan, held=tuple(ident for ident in plan.held if ident != marked))
            offers = recommend(offer.ids, catalog, ctx, advice_comp, chooser_plan, rerollable=offer.rerollable)
            self._popup_view = {"basis": basis, "offers": offers, "verdict": offer_verdict(offers),
                                "basedOn": ["Academy augment fit", *[key for key, value in (
                                    ("gold", ctx.gold), ("HP", ctx.hp), ("level", ctx.level),
                                ) if value is not None]]}
            self._popup_sample = sample
        view = self._popup_view
        popup.update(basis=view["basis"], offers=view["offers"], verdict=view["verdict"])
        if ident := self._marked_augments.get(offer.stage):
            popup["marked"] = ident
            augment = next((row for row in catalog.augments if row.id == ident), None)
            if augment:
                popup["verdict"] = {"action": "taken", "name": augment.name}
        if fresh:
            offers = view["offers"]
            result.update(stage=offer.stage, offers=offers, basedOn=view["basedOn"], basis=view["basis"],
                          status="ready" if all(row["name"] for row in offers) else "partial")
        return result

    def read(self) -> dict:
        with self._lock:
            now = perf_counter()
            age = None if self._captured is None else now - self._captured
            live = (
                self._capture in ("capturing", "fixture")
                and self._readable and self._captured is not None and self.observation_current(self._captured, now)
            )
            fields = {}
            for field in HUD_FIELDS:
                reading = self._readings.get(field, Reading())
                fresh = live and reading.value is not None
                known = self._last_known.get(field)
                fields[field] = {
                    "confidence": reading.confidence,
                    "fresh": fresh,
                    "observedAt": self._updated_at if fresh else None,
                    "lastKnown": None if known is None else {"value": known[0], "observedAt": known[1]},
                }
            status = "live" if live else "stale" if self._game is not None else "idle"
            catalog, data_status = self.catalog()
            self.lock_hero_goal(catalog)
            selected = next((c for c in catalog.comps if c.id == self._comp), None) if catalog else None
            shop = self._shop[0] if self._shop and self.observation_current(self._shop[1], now) else None
            bench = self._bench[0] if self._bench and self.inventory_current(self._bench[1], now) else None
            carousel = self._carousel[0] if self._carousel and 0 <= now - self._carousel[1] < RING_FRESH_SECONDS else None
            offer = self._offer[0] if self._offer and self.observation_current(self._offer[1], now) else None
            patch = catalog.patch if catalog else None
            known_board = self._board if catalog and self._board and self._board[0].patch == patch else None
            board_fresh = bool(known_board and self._board_current and self.inventory_current(known_board[1], now))
            kinds = {i.id: i.kind for i in catalog.items} if catalog else dict.fromkeys(labels()[0], "components")
            locations = self._locations if self._locations.patch == patch else ItemLocations()
            locations.expire(now)
            board_counts = dict(locations.equipped)
            current_board = dict(known_board[0].counts) if board_fresh else {}
            shown_loose = {i: n for i, n in locations.loose.items() if i in kinds and i not in self._completed_overrides}
            shown_equipped = {i: n for i, n in locations.equipped.items()
                              if i in kinds and i not in self._entered and i not in self._completed_overrides}
            owned_ids = shown_loose.keys() | shown_equipped.keys() | self._entered.keys() | set(self._completed)
            owned_totals = []
            manual_completed = Counter(self._completed)
            for ident in sorted(owned_ids):
                loose = self._entered.get(ident, shown_loose.get(ident, 0))
                equipped = shown_equipped.get(ident, 0)
                total = loose + equipped + manual_completed[ident]
                if total and ident in kinds:
                    owned_totals.append({"id": ident, "count": total, "loose": loose, "equipped": equipped})
            strip = {
                "loose": dict(sorted((i, n) for i, n in locations.loose.items() if kinds.get(i) == "components")),
                "equipped": dict(sorted((i, n) for i, n in locations.equipped.items() if i in kinds and kinds[i] != "components")),
            }
            captured_components = tuple((ident, count) for ident, count in current_board.items()
                                        if kinds.get(ident) == "components" and ident not in self._entered)
            captured_completed = Counter({ident: count for ident, count in current_board.items()
                                          if ident in kinds and kinds[ident] != "components"
                                          and ident not in self._completed_overrides})
            def bench_completed(reading: BenchReading | None) -> Counter:
                if not catalog or not reading or reading.patch != patch:
                    return Counter()
                return Counter({ident: count for ident, count in reading.counts if ident in kinds
                                and kinds[ident] != "components" and ident not in self._completed_overrides})

            attached = captured_components if board_fresh else ()
            automatic = (captured_completed if board_fresh else Counter()) + bench_completed(bench)
            completed = (*self._completed, *automatic.elements())
            fresh_bench = bool(catalog and bench and bench.patch == patch and (bench.counts or not bench.unread))
            raw_components = {ident: count for ident, count in bench.counts if kinds.get(ident) == "components"} if fresh_bench else {}
            effective = {**raw_components, **self._entered}
            components = tuple(sorted((key, count) for key, count in effective.items() if count))
            inventory_known = fresh_bench or bool(self._entered) or board_fresh
            effective_bench = (BenchReading(patch, components, bench.confidence if fresh_bench else 0.0,
                                            bench.unread if fresh_bench else 0) if catalog and inventory_known else None)
            live_champions = set(catalog.champions) if catalog and shop else set()
            held = self._held[1] if self._held and self._held[0] == patch else ()
            augment_held = self.held_augments(catalog)
            offered = (tuple(ident for ident in offer.ids if ident)
                       if offer and offer.patch == patch and offer.stage not in self._marked_augments else ())
            stage = self._readings.get("stage", Reading()).value if live else None
            evidence = MatchEvidence(
                stage if isinstance(stage, str) else (carousel.stage if carousel and carousel.patch == patch else None),
                self.measured("gold", live), self.measured("hp", live), self.measured("level", live),
                components,
                tuple(slot.champion.id for slot in shop.slots if slot.champion in live_champions)
                if shop and shop.patch == patch else (),
                (offer.stage, offered) if offered else None, tuple(sorted(augment_held.items())), completed, attached,
            )
            detected = next((c for c in catalog.comps if c.id == self._overlay_comp), None) if catalog else None
            plan = selected
            if selected and self._queue is not None:
                plan = replace(selected, item_targets=tuple(item for item, _ in self._queue),
                               target_holders=tuple(holder for _, holder in self._queue))
            current_plan = remaining_targets(plan, automatic if self._queue is not None else Counter(completed))
            decisions, advice_comp = comp_state(catalog, evidence, selected, locked=self._hero_lock is not None)
            if (advice_comp is None and catalog and self._chooser_offer and self._chooser_offer.patch == patch
                    and self._chooser_offer.stage not in self._marked_augments):
                held_offers = tuple(ident for ident in self._chooser_offer.ids if ident)
                if held_offers:
                    _, advice_comp = comp_state(
                        catalog, replace(evidence, offered=(self._chooser_offer.stage, held_offers)), None)
            advice_plan = current_plan if selected else remaining_targets(advice_comp, Counter(completed))
            augment_plan = AugmentPlan(components, advice_plan.item_targets if advice_plan else None, completed,
                                       tuple(augment_held.values()), self._urgent)
            if self._hero_lock:
                decisions["lock"] = {"comp": self._hero_lock[0], "augment": self._hero_lock[1]}
            if selected is None:
                decisions["tempo"] = {"action": "unavailable", "text": "Choose a goal comp."}
            augment_names = {a.id: a.name for a in catalog.augments} if catalog and (offered or augment_held) else {}
            taken = [{"round": round_, "id": ident, "name": augment_names[ident]}
                     for round_, ident in sorted(augment_held.items()) if ident in augment_names]
            decisions["heldAugments"] = [row["name"] for row in taken]
            bag = self._loot.snapshot() if self._loot_patch == patch else ()
            # The carousel and displayed queue share held ownership through
            # capture gaps. Unknown locations never supply recipe components.
            loose = {i: n for i, n in shown_loose.items() if kinds[i] == "components"}
            loose.update(self._entered)
            ring_completed = Counter({row["id"]: row["count"] - manual_completed[row["id"]]
                                      for row in owned_totals if kinds[row["id"]] != "components"})
            ring_plan = remaining_targets(plan, ring_completed if self._queue is not None
                                          else ring_completed + manual_completed)
            ring_evidence = replace(evidence, components=tuple(sorted((i, n) for i, n in loose.items() if n)),
                                    equipped=tuple(sorted((i, n) for i, n in shown_equipped.items() if kinds[i] == "components")))
            ring_inventory = (inventory_known or bool(locations.equipped)
                              or self._bench_known is not None and self._bench_known[0].patch == patch
                              and 0 <= now - self._bench_known[1] < ITEM_EXPIRY_SECONDS)
            item_names = {i.id: i.name for i in catalog.items} if catalog and (evidence.components or completed or board_counts) else {}
            shop_inputs = [{"id": slot.champion.id, "name": slot.champion.name, "cost": slot.champion.cost}
                           if slot.champion in live_champions else None for slot in shop.slots] if shop and shop.patch == patch else []
            observed_bench = item_bench_state(bench, catalog, current_plan, data_status)
            inventory = item_bench_state(effective_bench, catalog, current_plan, data_status, attached)
            board_rows = [{"id": ident, "name": item_names[ident], "count": count}
                          for ident, count in board_counts.items() if ident in item_names]
            augment = self.augment_state(now, live, catalog, data_status, selected, advice_comp, augment_plan)
            augment["taken"] = taken
            augment["marks"] = self._marked_augments.copy()
            ring = carousel_state(catalog, ring_plan, carousel, ring_evidence, ring_inventory, bag, self._component_pins)
            ring["queue"] = list(ring_plan.item_targets) if ring_plan else []
            if carousel:
                ring.update(sample=self._carousel[1], sampleAgeMs=round((now - self._carousel[1]) * 1000))
            return {
                "status": status,
                "match": self._match,
                "pin": {"id": selected.id if selected else None, "source": self._pin_source},
                "academyOverlay": {"id": detected.id, "name": detected.name} if detected else None,
                "goal": {"id": selected.id, "name": selected.name, "source": self._pin_source} if selected else None,
                "updatedAt": self._updated_at,
                "game": self._game,
                "source": "fixture" if self._capture == "fixture" else "screen-capture",
                "capture": self._capture,
                "ageMs": None if age is None else max(0, round(age * 1000)),
                "fields": fields,
                "augment": augment,
                "shop": shop_state(shop, catalog, selected, self.measured("gold", live), data_status),
                "itemBench": observed_bench,
                "boardItems": {"fresh": board_fresh, "lastKnown": board_rows,
                               "unreadSlots": known_board[0].unread if known_board else None,
                               "ageMs": round((now - known_board[1]) * 1000) if known_board else None},
                "inventory": {**inventory, "entered": self._entered.copy(), "completed": list(completed),
                              "equippedComponents": dict(attached),
                              "itemTotals": owned_totals,
                              "ownedStrip": strip,
                              "observedCompleted": dict(automatic),
                              "displayBoardItems": shown_equipped,
                              "displayBenchItems": {i: n for i, n in shown_loose.items() if kinds[i] != "components"}},
                "itemScan": self.item_scan_result(now),
                "compRecommendation": decisions,
                "plan": pinned_plan(catalog, selected, evidence.components, fresh_bench) if selected else None,
                "carousel": ring,
                "inputs": {
                    "patch": patch, "pinnedComp": selected.name if selected else None,
                    "catalogRevision": catalog.carousel_revision if catalog else None,
                    "hud": {field: self._readings[field].value if fields[field]["fresh"] else None for field in HUD_FIELDS},
                    "shop": shop_inputs, "benchConfirmed": fresh_bench,
                    "components": [{"id": ident, "name": item_names[ident], "count": count}
                                   for ident, count in evidence.components if ident in item_names],
                    "enteredComponents": self._entered.copy(),
                    "completedItems": [{"id": ident, "name": item_names[ident]}
                                       for ident in completed if ident in item_names],
                    "equippedComponents": dict(attached),
                    "offerRound": offer.stage if offered else None,
                    "offered": [augment_names.get(ident) for ident in offer.ids] if offered else [],
                    "offerIds": list(offer.ids) if offered else [],
                    "held": [{"round": stage, "name": augment_names.get(ident), "id": ident} for stage, ident in held],
                    "carouselBag": dict(bag),
                },
            }


def make_server(feed: Feed, port: int = FEED_PORT, restart_capture=None) -> ThreadingHTTPServer:
    pages = {route: (mime, STATUS_PAGE.with_name(name).read_bytes()) for route, (name, mime) in VIEW_FILES.items()}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.serve_route()

        def do_HEAD(self) -> None:
            self.serve_route()

        def do_OPTIONS(self) -> None:
            self.serve_route()

        def do_POST(self) -> None:
            self.serve_route()

        def serve_route(self) -> None:
            actual_port = self.server.server_port
            if self.headers.get("Host") not in (
                f"{LOOPBACK}:{actual_port}", f"localhost:{actual_port}"
            ):
                self.respond(403, "text/plain", b"Forbidden")
                return
            origin = self.headers.get("Origin")
            location = f"http://{self.headers['Host']}"
            if (origin is not None and origin != location) or self.headers.get("Sec-Fetch-Site") in (
                "cross-site", "same-site"
            ) or self.command == "OPTIONS":
                self.respond(403, "text/plain", b"Forbidden")
                return
            parsed = urlsplit(self.path)
            if parsed.path == "/analyze-items" and self.command == "POST":
                if origin != location:
                    self.respond(403, "text/plain", b"Forbidden")
                    return
                self.respond(202, "application/json", json.dumps({"id": feed.request_item_scan()}).encode())
                return
            if parsed.path == "/new-game" and self.command == "POST":
                if origin != location:
                    self.respond(403, "text/plain", b"Forbidden")
                    return
                match = feed.new_game()
                if restart_capture is not None:
                    restart_capture()
                self.respond(200, "application/json", json.dumps({"match": match}).encode())
                return
            if parsed.path in ("/comp", "/plan-context", "/mark-augment") and self.command == "POST":
                self.apply_plan(parsed.path, origin == location)
                return
            if self.command not in ("GET", "HEAD"):
                self.respond(405, "text/plain", b"Method not allowed")
                return
            if self.path == "/state":
                data = json.dumps(feed.read(), allow_nan=False, separators=(",", ":")).encode()
                self.respond(200, "application/json", data)
            elif self.path == "/catalog":
                catalog, status = feed.catalog()
                headers = {"X-Catalog-Status": status}
                if catalog and catalog.carousel_revision:
                    headers["ETag"] = f'"{catalog.carousel_revision}"'
                if status == "saved" and catalog and catalog.fetched_at:
                    headers["X-Catalog-Fetched-At"] = catalog.fetched_at
                self.respond(200, "application/json", catalog.carousel_snapshot if catalog and catalog.carousel_snapshot else b"null",
                             headers)
            elif parsed.path in ("/meta/overall", "/meta/items", "/meta/emblem"):
                self.serve_meta(parsed.path, parse_qs(parsed.query))
            elif parsed.path == "/site-framing":
                site = parse_qs(parsed.query).get("site", [""])[0]
                if site not in SEARCH_PAGES:
                    self.respond(404, "text/plain", b"Unknown site")
                    return
                result = framing_status(site, location)
                self.respond(200, "application/json", json.dumps({"status": result}).encode())
            elif self.path == "/diagnostics":
                data = json.dumps(feed.diagnostics(), allow_nan=False, indent=2).encode()
                self.respond(200, "application/json", data)
            elif self.path in pages:
                self.respond(200, *pages[self.path])
            elif self.path.startswith("/component-icons/"):
                ident = self.path.removeprefix("/component-icons/")
                icon = icon_art().get(ident) if not ident.startswith(OTHER) else None
                if icon is not None:
                    self.respond(200, "image/webp", icon)
                else:
                    self.respond(404, "text/plain", b"Not found")
            elif self.path.startswith(("/item-icons/", "/champion-icons/", "/augment-icons/", "/trait-icons/")):
                _, group, ident = self.path.split("/", 2)
                asset = {"item-icons": "items", "champion-icons": "portraits", "augment-icons": "augments",
                         "trait-icons": "traits"}[group]
                icon = artwork().get(asset, {}).get(ident)
                if icon:
                    self.respond(200, "image/webp", icon)
                else:
                    self.respond(404, "text/plain", b"Not found")
            else:
                self.respond(404, "text/plain", b"Not found")

        def serve_meta(self, path: str, query: dict) -> None:
            catalog, _ = feed.catalog()
            ident = query.get("id", [""])[0]
            if path == "/meta/emblem":
                valid = catalog and any(item.kind == "emblems" and item.id == ident for item in catalog.items)
                route = "/tft-explorer-api/unit_items"
                label = catalog.patch if catalog else ""
                base = numeric_patch(label)
                filters = dict(item=ident, patch=base, formatnoarray="true", compact="true")
                if revision := label[len(base):]:
                    filters["b_patch"] = revision
            else:
                valid = catalog and any(unit.id == ident for unit in catalog.champions)
                route = "/tft-stat-api/unit_detail_" + path.rsplit("/", 1)[1]
                filters = dict(unit=ident, patch="current",
                               permit_filter_adjustment="false" if query.get("strict") == ["1"] else "true")
                if path == "/meta/items":
                    filters["num_items"] = 3
            if not valid:
                self.respond(404, "text/plain", b"Unavailable")
                return
            try:
                data = get_json(METATFT, route, queue=1100, days=3, rank=RANKS, **filters)
                if feed.catalog()[0] is not catalog:
                    raise ValueError("Catalog changed")
            except (OSError, HTTPException, ValueError):
                self.respond(503, "text/plain", b"Unavailable")
                return
            self.respond(200, "application/json", json.dumps(data, allow_nan=False, separators=(",", ":")).encode())

        def apply_plan(self, path: str, same_origin: bool) -> None:
            if not same_origin or self.headers.get_content_type() != "application/json":
                self.respond(403, "text/plain", b"Forbidden")
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= (32768 if path == "/plan-context" else 1024):
                    raise ValueError
                entry = json.loads(self.rfile.read(length))
                if path == "/plan-context":
                    if not valid_plan(entry):
                        raise ValueError
                    saved = feed.set_plan(entry)
                elif path == "/mark-augment":
                    if (not isinstance(entry, dict) or set(entry) != {"match", "stage", "id"}
                            or type(entry["match"]) is not int or entry["stage"] not in OFFER_STAGES
                            or not isinstance(entry["id"], str) or not 0 < len(entry["id"]) <= 120):
                        raise ValueError
                    saved = feed.mark_augment(entry["match"], entry["stage"], entry["id"])
                else:
                    if not isinstance(entry, dict) or set(entry) != {"id"}:
                        raise ValueError
                    ident = entry["id"]
                    if ident is not None and (not isinstance(ident, str) or len(ident) > 120):
                        raise ValueError
                    saved = feed.set_comp(ident)
            except (ValueError, UnicodeError):
                self.respond(400, "text/plain", b"Invalid selection")
                return
            if saved:
                self.respond(204, "text/plain", b"")
            else:
                self.respond(409, "text/plain", b"Offer unavailable" if path == "/mark-augment" else b"Comp unavailable")

        def respond(
            self, status: int, content_type: str, body: bytes, headers: dict | None = None
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            if status != 204:
                self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self' 'unsafe-inline'; "
                             "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
                             "frame-src https://tftacademy.com https://www.metatft.com; "
                             "frame-ancestors 'none'; base-uri 'none'")
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            try:
                self.end_headers()
                if self.command != "HEAD" and body:
                    self.wfile.write(body)
            except CLIENT_DISCONNECTS:
                self.close_connection = True

        def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
            # The base handler writes parser errors and unsupported methods without respond().
            try:
                super().send_error(code, message, explain)
            except CLIENT_DISCONNECTS:
                self.close_connection = True

        def log_message(self, format: str, *args: object) -> None:
            # Polling and browser refreshes are routine and need no console log.
            pass

    return ThreadingHTTPServer((LOOPBACK, port), Handler)

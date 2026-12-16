"""Read flat equipped-item tiles under anonymous health bars during home planning."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from io import BytesIO
from itertools import product

import numpy as np
from PIL import Image

from .carousel_capture import ArtMatcher, MIN_MARGIN, artwork, carousel_round, viewport_box, viewport_frame
from .comp_recommendation import round_number
from .equipped_inventory import ITEM_AGREEMENT_SECONDS
from .hud import Layout, REFERENCE_SIZE
from .live_data import Catalog
from .state import FRESH_SECONDS

# Reference coordinates after height-normalizing the centered game view.
ARENA = (278, 148, 1642, 655)
BOARD_Y = (270, 626)
BOARD_X = (400, 1530)
FRONTIER = 54  # Leave time for the transition and analysis latency.
PLANNING_START = 245
ITEM_SIDE = 25
COUNTER_ART_FRACTION = .82


@dataclass(frozen=True)
class BoardReading:
    patch: str
    counts: tuple[tuple[str, int], ...]
    confidence: float
    unread: int = 0


@dataclass(frozen=True)
class Bar:
    x: int
    y: int
    width: int
    enemy: bool


def runs(row: np.ndarray):
    edges = np.flatnonzero(np.diff(np.pad(row, 1)))
    return zip(edges[::2], edges[1::2])


def cyan(pixels: np.ndarray) -> np.ndarray:
    r, g, b = pixels.transpose(2, 0, 1)
    return (g >= 140) & (b >= 150) & (g - r >= 56) & (b - r >= 65) & (b - g >= -12)


def planning_bar(pixels: np.ndarray, scale_hint: float = 1.0) -> int | None:
    """Find the centered timer trough across common HUD scales."""
    smallest, largest = min(.85, scale_hint), max(1.15, scale_hint)
    center = REFERENCE_SIZE[0] / 2
    top, left = round(32 * smallest), round(center - 272 * largest)
    min_edge, max_edge = round(center + 160 * smallest), round(center + 275 * largest)
    strip = pixels[top:round(71 * largest), left:max_edge + 15]
    mask = cyan(strip)
    spans = Counter(
        (int(a), int(b)) for row in mask for a, b in runs(row)
        if 20 * smallest <= b - a <= 490 * largest and min_edge <= left + b <= max_edge
    )
    candidates = []
    for (begin, end), thickness in spans.items():
        if not max(3, round(3 * smallest)) <= thickness <= round(13 * largest):
            continue
        rows = np.flatnonzero(np.all(mask[:, begin:end], axis=1))
        if len(rows) != thickness or rows[-1] - rows[0] + 1 != thickness:
            continue
        start, stop = int(rows[0]), int(rows[-1]) + 1
        if start == 0 or stop == len(strip) or begin < 6:
            continue
        # A scaled capture can insert a soft edge between cyan and the trough.
        above = (strip[max(0, start - 3):start, begin:end].max(axis=2) < 102).mean(axis=1).max()
        below = (strip[stop:stop + 3, begin:end].max(axis=2) < 102).mean(axis=1).max()
        empty = (strip[start:stop, begin - 6:begin].max(axis=2) < 95).mean()
        if min(above, below) >= .65 and empty >= .8:
            candidates.append(end - begin)
    return candidates[0] if len(candidates) == 1 else None


def return_home(pixels: np.ndarray) -> bool:
    """Recognize the large bottom-center blue scout/return control as a veto."""
    region = pixels[890:1040, 745:1175]
    r, g, b = region.transpose(2, 0, 1)
    edge = (g >= 100) & (b >= 126) & (b - r >= 47) & (g - r >= 30)
    edges = [(y, a, b) for y, row in enumerate(edge) for a, b in runs(row) if 145 <= b - a <= 320
             and a <= 215 <= b]
    return any(33 <= y2 - y1 <= 87 and abs(a1 - a2) <= 4 and abs(b1 - b2) <= 4
               for n, (y1, a1, b1) in enumerate(edges) for y2, a2, b2 in edges[n + 1:])


@lru_cache(maxsize=1)
def capacity_samples() -> tuple[np.ndarray, ...]:
    # The tall, skewed slash in the painted unit-capacity display is shown
    # during deployment. Its stroke stays centered and scales with height.
    x, y, h, slope, width = np.asarray(list(product(
        range(982, 1130, 3), range(186, 277, 3), (56, 64, 72, 80, 88, 96, 104, 112, 120),
        (-.55, -.66, -.77), (15, 19, 23, 28, 32),
    ))).T[:, :, None]

    def indices(fractions, offset):
        row = np.rint(y + h * np.asarray(fractions)).astype(np.int32)
        col = np.rint(x + slope * (row - y) + offset).astype(np.int32)
        return row * REFERENCE_SIZE[0] + col

    side = (.10, .22, .34, .46, .58, .70, .82, .90)
    return (indices(side, -4), indices(side, 4), indices(side, width + 4), indices(side, width - 4),
            indices((-.06, 1.06), width / 2), indices((.08, .93), width / 2))


def deployment_marker(image: Image.Image) -> bool:
    shade = np.asarray(image.convert("L"), dtype=np.int16).ravel()
    outer_l, inner_l, outer_r, inner_r, caps, inside = capacity_samples()
    # Keep the high-contrast profile and accept a faint stroke only when
    # every sampled point on both sides and both caps agrees in polarity.
    caps_delta = shade[caps] - shade[inside]
    visible = np.all(caps_delta >= 5, axis=1)
    left = shade[outer_l[visible]] - shade[inner_l[visible]]
    right = shade[outer_r[visible]] - shade[inner_r[visible]]
    strong = ((caps_delta[visible] >= 8).all(axis=1) & ((left >= 12).sum(axis=1) >= 6)
              & ((right >= 12).sum(axis=1) >= 6))
    faint = ((left >= 7).all(axis=1) & (right >= 7).all(axis=1))
    return bool(np.any(strong | faint))


@dataclass
class PlanningWindow:
    stage: str | None = None
    width: int | None = None
    timestamp: float | None = None
    armed: bool = False
    closed: bool = True
    falling: bool = False
    timer_missing: bool = False
    finished: bool = False
    reason: str = "No round transition observed"

    def confirm_deployment(self, width: int | None, captured: float) -> None:
        # A verified deployment view can identify planning even when we
        # attached after the start or missed the first full timer frame.
        if width is not None and width >= FRONTIER:
            self.width, self.timestamp = width, captured
            self.closed = self.falling = self.timer_missing = False
            self.armed = True
            self.reason = "Deployment marker confirmed planning"

    def observe(self, stage: str | None, width: int | None, captured: float) -> bool:
        if stage is not None and stage != self.stage:
            # Attaching mid-round cannot establish which countdown is showing.
            previous, current = round_number(self.stage), round_number(stage)
            consecutive = bool(previous and current in ((previous[0], previous[1] + 1), (previous[0] + 1, 1)))
            self.stage, self.width, self.timestamp = stage, None, None
            self.armed = self.falling = self.timer_missing = self.finished = False
            self.closed = not consecutive or carousel_round(stage)
            self.reason = "No consecutive planning round observed" if self.closed else "Awaiting full timer"
        if stage is None or self.closed:
            if stage is None:
                if self.timestamp is not None and (width is None or captured - self.timestamp >= FRESH_SECONDS):
                    self.closed = True
                self.reason = "Stage unread"
            return False
        if not self.armed:
            if width is None:
                return False
            self.armed = width >= PLANNING_START
            self.closed = not self.armed
            if self.closed:
                self.reason = "First timer was below planning start width"
        # One unread sample can occur while the countdown is still long. Do
        # not scan that frame, and only resume if the same timer is still high
        # and falling. A low, refilled or expired timer closes the round.
        recent = self.timestamp is not None and 0 < captured - self.timestamp < FRESH_SECONDS
        if width is None and self.falling and not self.timer_missing and recent and self.width >= PLANNING_START:
            self.timer_missing = True
            self.reason = "One timer frame unread; awaiting continued planning countdown"
            return False
        if self.timer_missing and (width is None or not recent or not PLANNING_START <= width < self.width):
            self.closed = True
            self.finished = width is not None and (width < FRONTIER or width > self.width + 3)
            self.reason = "Planning countdown did not resume after unread timer"
            return False
        self.timer_missing = False
        if (width is None or width < FRONTIER or self.width is not None and width > self.width + 3
                or self.timestamp is not None and not 0 < captured - self.timestamp < FRESH_SECONDS):
            self.closed = True
            self.finished = width is not None and (width < FRONTIER or self.width is not None and width > self.width + 3)
            if self.armed:
                self.reason = ("Timer unread" if width is None else "Timer nearly empty" if width < FRONTIER
                               else "Timer grew" if self.width is not None and width > self.width + 3 else "Frame gap")
            return False
        self.falling = self.falling or self.width is not None and width < self.width
        self.width, self.timestamp = width, captured
        self.reason = "Falling planning timer" if self.falling else "Waiting for timer to fall"
        return self.falling


def health_bars(pixels: np.ndarray, diagnostics: Counter | None = None) -> tuple[Bar, ...]:
    left, top, right, bottom = ARENA
    crop = pixels[top:bottom, left:right]
    r, g, b = crop.transpose(2, 0, 1)
    ally = (g >= 112) & (g - r >= 58) & (g - b >= 65)
    foe = (r >= 130) & (r - g >= 52) & (r - b >= 52)
    dark = crop.max(axis=2) < 74
    found = []
    for mask, enemy in ((ally, False), (foe, True)):
        for y in (np.flatnonzero(mask[2:-8].sum(axis=1) >= 22) + 2).tolist():
            row = mask[y]
            # Small separators in the fill can split one rail into runs.
            # Join only short gaps and still require the frame at both ends.
            row = row.copy()
            for a, b in runs(~row):
                if 0 < a < b < len(row) and b - a <= 3:
                    row[a:b] = True
            for x, end in runs(row):
                width = end - x
                if not 22 <= width <= 91 or x < 4 or end + 3 >= crop.shape[1]:
                    continue
                # A damaged unit can expose only the start of its green fill.
                # Recover the width only when that fill has a bordered dark rail.
                if width < 49:
                    lead_end = end
                    dark_run = next((b for a, b in runs(dark[y:y + 4, end:min(x + 94, crop.shape[1])].mean(axis=0) >= .75)
                                     if a == 0), 0)
                    end = lead_end + dark_run - 2
                    width = end - x
                    if not 49 <= width <= 91:
                        continue
                else:
                    lead_end = end
                if mask[y - 1, x + 7:lead_end - 7].mean() > .5:
                    continue
                if mask[y + 1, x + 4:lead_end - 4].mean() < .82:
                    continue
                if diagnostics is not None:
                    diagnostics["candidates"] += 1
                if dark[y - 2:y, x:end].mean() < .30 or dark[y:y + 4, end:end + 3].mean() < .46:
                    if diagnostics is not None:
                        diagnostics["topOrEnd"] += 1
                    continue
                # The mana strip can fill the area below the HP fill. Look for
                # the rail's dark bottom edge past it, scaled from the rail itself.
                bottom = min(len(dark), y + max(8, round(width * .17) + 1))
                if not np.any(dark[y + 5:bottom, x:end].mean(axis=1) >= .64):
                    if diagnostics is not None:
                        diagnostics["bottom"] += 1
                    continue
                if not enemy and mask[y, x:lead_end].mean() < .87:
                    continue
                found.append(Bar(left + int(x), top + y, int(width), enemy))
    return tuple(found)



@lru_cache(maxsize=1)
def matcher() -> ArtMatcher:
    return ArtMatcher(artwork()["items"])


@lru_cache(maxsize=1)
def upper_matcher() -> ArtMatcher:
    upper = {}
    for ident, art in artwork()["items"].items():
        with Image.open(BytesIO(art)) as image:
            cropped = image.crop((0, 0, image.width, round(image.height * COUNTER_ART_FRACTION)))
            buffer = BytesIO()
            cropped.save(buffer, format="PNG")
            upper[ident] = buffer.getvalue()
    return ArtMatcher(upper)


def tile_rims(mask: np.ndarray, xs: np.ndarray, ys: np.ndarray, side: int) -> np.ndarray:
    """Find the top and side edges of nearby squares before comparing art."""
    x = xs[None, :, None]
    y = ys[:, None, None]
    top = mask[y, x + np.arange(side)].mean(axis=2)
    rows = y + np.arange(round(side * .72))
    left = mask[rows, x].mean(axis=2)
    right = mask[rows, x + side - 1].mean(axis=2)
    return (top >= .76) & (left >= .69) & (right >= .69)


def slot_bottom(pixels: np.ndarray, rim: np.ndarray, x: int, y: int, size: int) -> str | None:
    upper = y + round(size * .72)
    lower = pixels[upper:y + size + 2, x + size // 4:x + size * 3 // 4]
    r, g, b = lower.transpose(2, 0, 1)
    # The gold stack count can cover the art even when most of the rim survives.
    counter = (r >= 185) & (g >= 145) & (b <= 100)
    if np.count_nonzero(counter) >= 5 and np.any(counter[-3:]):
        return "counter"
    return "whole" if rim[y + size - 1, x:x + size].mean() >= .69 else None


def read_slot(image: Image.Image, pixels: np.ndarray, dark: np.ndarray, left: int, top: int,
              sizes: list[int], slot: int, strict: bool, *, soft_rim: np.ndarray | None = None
              ) -> tuple[bool, dict[str, tuple[float, int, int]]]:
    bordered = False
    scores = {}
    slack = 5 if soft_rim is not None else 2
    ys = np.arange(top - slack, top + slack + 1)
    for side in sizes:
        expected_x = left + slot * side
        xs = np.arange(expected_x - slack, expected_x + slack + 1)
        strong = tile_rims(dark, xs, ys, side)
        candidates = strong
        if soft_rim is not None:
            sample = np.arange(3, side - 3, 4)
            interior = soft_rim[ys[:, None, None, None] + sample[:, None],
                                xs[None, :, None, None] + sample]
            candidates = strong | ((interior.mean(axis=(2, 3)) <= .80) & tile_rims(soft_rim, xs, ys, side))
        for iy, ix in np.argwhere(candidates):
            x, y = int(xs[ix]), int(ys[iy])
            border = slot_bottom(pixels, dark, x, y, side) if strong[iy, ix] else None
            soft = border is None and soft_rim is not None
            if soft:
                border = slot_bottom(pixels, soft_rim, x, y, side)
            if border is None:
                continue
            bordered |= not soft
            upper = border == "counter"
            template = upper_matcher() if upper else matcher()
            # A thicker or softened rim changes the art's crop. Require
            # stronger identification whenever using a less certain rim.
            for inset in ((1, 2) if soft_rim is not None else (1,)):
                inner = side - 2 * inset
                bottom = y + inset + (round(inner * COUNTER_ART_FRACTION) if upper else inner)
                ident, score, margin = template.closest(image.crop((x + inset, y + inset, x + side - inset, bottom)))
                if soft or inset > 1:
                    accepted = score >= .93 and margin >= .14
                else:
                    normal = score >= (.94 if strict else .91 if upper else .88) and margin >= MIN_MARGIN
                    accepted = normal or score >= (.88 if upper else .91) and margin >= .18
                if ident is not None and accepted:
                    bordered = True
                    if ident not in scores or score > scores[ident][0]:
                        scores[ident] = score, x, side
                    break
    return bordered, scores


def scan_items(image: Image.Image, pixels: np.ndarray, bars: tuple[Bar, ...],
               allowed: frozenset[str], rows: list[dict]) -> tuple[tuple[tuple[str, int], ...], float, int]:
    counts = Counter()
    lowest = 1.0
    unread = 0
    brightness = pixels.max(axis=2)
    dark = brightness < 69
    soft_rim = brightness < 102
    for bar in bars:
        scale = bar.width / 64
        left, top = bar.x - round(6 * scale), bar.y + round(10 * scale)
        scaled_side = round(ITEM_SIDE * scale)
        # The health rail and the equipped-item overlay can scale separately.
        # Test the reference icon pitch as well as the rail-scaled pitch.
        sizes = sorted(set(range(scaled_side - 2, scaled_side + 3)) | set(range(ITEM_SIDE - 2, ITEM_SIDE + 3)))
        fallback_sizes = sorted(set(range(scaled_side - 5, scaled_side + 6)) | set(range(ITEM_SIDE - 5, ITEM_SIDE + 6)))
        slots = []
        broadened = []
        seen_tiles = []
        item_offset = None
        gap = False
        for slot in range(3):
            bordered, scores = read_slot(image, pixels, dark, left, top, sizes, slot, gap)
            if not scores:
                # The item strip doesn't always start directly under the health
                # fill. Still require a framed tile and a strong match nearby.
                wider_border, scores = read_slot(image, pixels, dark, left, top, fallback_sizes, slot, True,
                                                soft_rim=soft_rim)
                bordered = bordered or wider_border
                broadened.append(slot + 1)
            if not bordered:
                gap = True
                slots.append(None)
                continue
            # A framed but unresolved tile is different from an empty slot.
            if len(scores) != 1 or not scores.keys() <= allowed:
                unread += 1
                slots.append("unread")
            else:
                ident, (score, x, side) = next(iter(scores.items()))
                center = x + side / 2
                if any(abs(center - seen) < side / 2 for seen in seen_tiles):
                    slots.append(None)
                    continue
                seen_tiles.append(center)
                if item_offset is None:
                    item_offset = x - left - slot * side
                counts[ident] += 1
                lowest = min(lowest, score)
                slots.append(ident)
        # A missing leading rim can be an occluded tile. Count it as unread
        # when a later tile in the same row provides positive evidence.
        last = max((i for i, slot in enumerate(slots) if slot), default=-1)
        for i in range(last):
            if slots[i] is None:
                slots[i] = "unread"
                unread += 1
        rows.append({"rail": [bar.x, bar.y, bar.width], "iconSizes": sizes, "slots": slots,
                         "itemOffsetPx": item_offset, "expandedSlots": broadened,
                         "expandedSizes": fallback_sizes if broadened else []})
    return tuple(sorted(counts.items())), lowest, unread


@dataclass
class BoardItemReader:
    window: PlanningWindow = field(default_factory=PlanningWindow)
    previous: list[tuple[Bar, tuple[str | None, ...], float]] = field(default_factory=list)
    viewport: tuple[float, float, float, float] | None = None
    patch: str | None = None
    last_attempt: dict | None = None
    home_view: bool = field(default=False, init=False)
    last_home_shop: float | None = None

    def reset(self) -> None:
        self.previous.clear()
        self.home_view = False
        self.last_home_shop = None

    def read(self, frame: Image.Image, layout: Layout, catalog: Catalog | None, stage: str | None, captured: float,
             *, home_shop: bool, overlay: bool, verify_shop: Callable[[Image.Image], bool] | None = None
             ) -> BoardReading | None:
        view = viewport_box(layout)
        if view != self.viewport or (catalog and catalog.patch) != self.patch or (stage is not None and stage != self.window.stage):
            self.reset()
            self.viewport, self.patch = view, catalog.patch if catalog else None
        image = viewport_frame(frame, layout)
        pixels = np.asarray(image, dtype=np.int16)
        width = planning_bar(pixels, layout.scale)
        phase = self.window.observe(stage, width, captured)
        blocked = overlay or carousel_round(stage or self.window.stage)
        scouting = return_home(pixels)
        marker = not blocked and not scouting and not phase and deployment_marker(image)
        self.home_view = False
        self.last_attempt = {"timerPx": width, "deploymentMarker": marker, "planningEnded": self.window.finished,
                             "scouting": scouting, "shopHeld": False}
        if blocked or scouting:
            self.reset()
            self.last_attempt["reason"] = "Return Home control visible" if scouting else "Chooser or carousel visible"
            return None
        if not (phase or marker):
            if self.window.finished:
                self.reset()
            self.last_attempt["reason"] = "planning countdown unconfirmed"
            return None
        if home_shop or (verify_shop is not None and verify_shop(image)):
            self.last_home_shop = captured
        elif self.last_home_shop is None or captured - self.last_home_shop >= ITEM_AGREEMENT_SECONDS:
            self.last_attempt["reason"] = "home shop unconfirmed"
            return None
        else:
            self.last_attempt["shopHeld"] = True

        self.last_attempt["planningEvidence"] = "deployment marker" if marker else "falling timer"
        result = self._scan(image, pixels, catalog, captured)
        if marker and self.home_view and stage is not None and self.window.closed and not self.window.finished:
            self.window.confirm_deployment(width, captured)
        return result

    def scan_now(self, frame: Image.Image, layout: Layout, catalog: Catalog | None,
                 *, overlay: bool = False) -> BoardReading | None:
        """Inspect the current friendly rails with the automatic reader's matcher."""
        image = viewport_frame(frame, layout)
        pixels = np.asarray(image, dtype=np.int16)
        scouting = return_home(pixels)
        self.last_attempt = {"scanRequested": True, "scouting": scouting}
        if scouting or overlay:
            self.last_attempt["reason"] = "Return Home control visible" if scouting else "Chooser or carousel visible"
            return None
        return self._scan(image, pixels, catalog, None)

    def _scan(self, image: Image.Image, pixels: np.ndarray, catalog: Catalog | None,
              captured: float | None) -> BoardReading | None:
        if catalog is None:
            self.last_attempt["reason"] = "item catalog unavailable"
            return None
        rail_diagnostics = Counter()
        bars = tuple(bar for bar in health_bars(pixels, rail_diagnostics) if BOARD_Y[0] <= bar.y < BOARD_Y[1])
        own = tuple(bar for bar in bars if not bar.enemy)
        foreign = sum(bar.enemy and BOARD_X[0] <= bar.x + bar.width / 2 < BOARD_X[1] for bar in bars)
        self.last_attempt.update(bars=len(own), foreignBars=foreign, railDiagnostics=dict(rail_diagnostics))
        if captured is not None and foreign >= 2:
            self.reset()
            self.last_attempt["reason"] = "foreign health bars on the board"
            return None
        if not own or len(own) > 12:
            self.last_attempt["reason"] = "board health bars unconfirmed"
            return None
        self.home_view = True
        allowed = frozenset(item.id for item in catalog.items if item.kind not in ("consumables", "charms"))
        rows = []
        counts, confidence, unread = scan_items(image, pixels, own, allowed, rows)
        self.last_attempt.update(rows=rows, counts=dict(counts), unread=unread)
        if captured is None:
            self.last_attempt["reason"] = "confirmed" if not unread or counts else "equipped items unread"
            return BoardReading(catalog.patch, counts, confidence, unread)

        prior = [row for row in self.previous if 0 < captured - row[2] < ITEM_AGREEMENT_SECONDS]
        agreed = Counter()
        matching_rows = confirmed_slots = unresolved_slots = 0
        current = []
        for rail, row in zip(own, rows):
            slots = tuple(row["slots"])
            current.append((rail, slots, captured))
            neighbors = [old for old in prior if abs(rail.x - old[0].x) <= 7 and abs(rail.y - old[0].y) <= 7]
            if len(neighbors) != 1:
                unresolved_slots += len(slots)
                continue
            old = neighbors[0]
            prior.remove(old)
            matching_rows += 1
            for ident, previous in zip(slots, old[1]):
                if ident != previous or ident == "unread":
                    unresolved_slots += 1
                    continue
                confirmed_slots += 1
                if ident:
                    agreed[ident] += 1
        self.previous = current + prior
        unresolved_slots += len(prior)
        self.last_attempt.update(matchingBars=matching_rows, confirmedCounts=dict(agreed), confirmedUnread=unresolved_slots)
        if not matching_rows or (not confirmed_slots and not unread):
            self.last_attempt["reason"] = "awaiting another frame"
            return None
        self.last_attempt["reason"] = "partial" if unresolved_slots else "confirmed"
        return BoardReading(catalog.patch, tuple(sorted(agreed.items())), confidence, unresolved_slots)

"""Read the left-side inventory tray and rank craftable items for the selected guide."""

from base64 import b64decode
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
import json
from math import sqrt
from pathlib import Path

from PIL import Image, ImageStat

from .equipped_inventory import ITEM_AGREEMENT_SECONDS, craft_count
from .hud import REFERENCE_SIZE, Layout, edge_viewports
from .live_data import Catalog, Comp, Item
from .observation_labels import labels

ICON_FILE = Path(__file__).with_name("item_icons.json")
STRIP_WIDTH = 140
ROWS = 10
MIN_SIMILARITY = .81
MIN_MARGIN = .085
OTHER = "other:"
TILE = 47
PITCH = 54
BENCH_SCALES = (1.0, 1.15, .85, .90, 1.05, 1.20, 1.25)
type SlotOrigin = tuple[int, int, float]


@dataclass(frozen=True)
class BenchReading:
    patch: str | None
    counts: tuple[tuple[str, int], ...]
    confidence: float
    unread: int
    cleared: tuple[tuple[str, int], ...] = ()


@lru_cache
def icon_art() -> dict[str, bytes]:
    return {ident: b64decode(data, validate=True) for ident, data in json.loads(ICON_FILE.read_bytes()).items()}


def signature(image: Image.Image) -> tuple[float, ...]:
    """Normalize brightness while retaining each channel and the art's spatial layout."""
    image = image.convert("RGB").resize((16, 16), Image.Resampling.LANCZOS)
    rgb = image.tobytes()
    mean = sum(rgb) / len(rgb)
    values = tuple(pixel - mean for pixel in rgb)
    spread = sqrt(sum(value * value for value in values))
    return tuple(value / spread for value in values) if spread else values


@lru_cache
def templates() -> dict[str, tuple[float, ...]]:
    return {ident: signature(Image.open(BytesIO(data))) for ident, data in icon_art().items()}


def match_icon(image: Image.Image, bank: dict[str, tuple[float, ...]] | None = None) -> tuple[str | None, float]:
    observed = signature(image)
    references = templates() if bank is None else bank
    ranks = sorted(((sum(a * b for a, b in zip(observed, ref)), ident) for ident, ref in references.items()),
                   reverse=True)
    if not ranks:
        return None, 0.0
    score, ident = ranks[0]
    if score < MIN_SIMILARITY or len(ranks) > 1 and score - ranks[1][0] < MIN_MARGIN:
        return None, 0.0
    return ident, min(1.0, score)


@lru_cache(maxsize=1)
def current_item_matcher():
    # Carousel also uses the tray's component templates. Load its wider art
    # bank lazily so the two readers can share their existing assets.
    from .carousel_capture import ArtMatcher, artwork

    return ArtMatcher(artwork()["items"])


def tray_item(image: Image.Image, known: frozenset[str], use_current_art: bool) -> tuple[str | None, float]:
    legacy, score = match_icon(image)
    # Older completed-item icons are useful negative references for the
    # component matcher. Their names can change or be reused across sets.
    component = legacy if legacy in known and not legacy.startswith(OTHER) else None
    if not use_current_art:
        return component, score
    modern, modern_score = current_item_matcher().identify(image)
    if component and modern in known and component != modern:
        return None, 0.0
    if component:
        return component, score
    return (modern, modern_score) if modern in known else (None, 0.0)


def bench_region(viewport: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = viewport
    height = REFERENCE_SIZE[1]
    span = min(x1 - x0, round(STRIP_WIDTH * (y1 - y0) / height))
    return x0, y0, x0 + span, y1


def edge_strength(pixels, left: int, top: int, size: int) -> float:
    """Measure the continuous raised rim inside the dark outer boundary."""
    inner = round(size * .05)
    stop = size - 1
    points = tuple(round(size * fraction) for fraction in (.26, .50, .74))
    sides = (
        ((left + k, top + inner, left + k, top) for k in points),
        ((left + k, top + stop - inner, left + k, top + stop) for k in points),
        ((left + inner, top + k, left, top + k) for k in points),
        ((left + stop - inner, top + k, left + stop, top + k) for k in points),
    )
    contrasts = [sorted(sum(pixels[x, y]) - sum(pixels[x0, y0]) for x, y, x0, y0 in side)[1] / 3
                 for side in sides]
    if sum(value >= 14 for value in contrasts) < 3:
        return 0.0
    return sum(min(value, 70) for value in contrasts) / 4


@dataclass(frozen=True)
class Grid:
    left: int
    top: int
    scale: float

    @property
    def size(self) -> int:
        return round(TILE * self.scale)

    def column(self, pixels, col: int) -> list[SlotOrigin]:
        x = self.left + round(PITCH * self.scale * col)
        slots = []
        for row in range(ROWS):
            position = self.top + round(PITCH * self.scale * row)
            strength, y = max((edge_strength(pixels, x, position + dy, self.size), position + dy)
                              for dy in (0, -1, 1, -2, 2))
            slots.append((x, y if strength else position, strength))
        return slots


def find_grid(stripe: Image.Image, scale_hint: float, previous: Grid | None,
              attempt: dict | None = None, *, search: bool = True) -> tuple[Grid | None, list[SlotOrigin]]:
    pixels = stripe.load()
    if previous is not None:
        rows = previous.column(pixels, 0)
        if sum(bool(score) for _, _, score in rows) >= 9:
            if attempt is not None:
                attempt.update(grid=[previous.left, previous.top], scale=previous.scale, rims=sum(bool(s) for _, _, s in rows))
            return previous, rows
    if not search:
        return None, []

    best = None
    best_rows = []
    best_quality = (0, 0.0, float("-inf"))
    evaluated = set()
    for scale in dict.fromkeys((scale_hint, *BENCH_SCALES)):
        size = round(TILE * scale)
        for x in range(round(9 * scale) - 1, round(9 * scale) + 2):
            for y in range(165, 390):
                if not edge_strength(pixels, x, y, size):
                    continue
                for leading in range(3):
                    top = y - round(leading * PITCH * scale)
                    grid = Grid(x, top, scale)
                    if top < 165 or grid in evaluated:
                        continue
                    evaluated.add(grid)
                    rows = grid.column(pixels, 0)
                    quality = (sum(bool(score) for _, _, score in rows), sum(score for _, _, score in rows),
                               -abs(top - (540 - 280 * scale)))
                    if quality > best_quality:
                        best, best_rows, best_quality = grid, rows, quality
        if best_quality[0] == ROWS:
            break
    if attempt is not None:
        attempt.update(grid=[best.left, best.top] if best else None, scale=best.scale if best else None, rims=best_quality[0])
    return (best, best_rows) if best_quality[0] >= 8 else (None, [])


def read_inventory(frame: Image.Image, layout: Layout, previous: Grid | None, known: frozenset[str], use_current_art: bool,
                   attempt: dict | None = None, *, search: bool = True):
    stripe = frame.resize((STRIP_WIDTH, REFERENCE_SIZE[1]), Image.Resampling.BILINEAR, box=bench_region(layout.viewport))
    grid, slots = find_grid(stripe, layout.scale, previous, attempt, search=search)
    if grid is None:
        return None
    second = grid.column(stripe.load(), 1)
    # Trait badges next to the collapsed tray do not have a repeated square rim.
    open_column = sum(bool(score) for _, _, score in second) >= 5
    slots += second if open_column else []
    observed = []
    recovered = 0
    pad = round(5 * grid.scale)
    pixels = stripe.load()
    for x, y, rim in slots:
        artwork = stripe.crop((x + pad, y + pad, x + grid.size - pad, y + grid.size - pad))
        r, g, b = pixels[x + grid.size // 2, y + round(grid.size * .05)]
        if max(ImageStat.Stat(artwork).mean) < 19 and not (r > b + 13 and g > b + 7):
            observed.append(("", 1.0) if rim else (None, 0.0))
            continue
        ident, score = tray_item(artwork, known, use_current_art)
        if ident in known and (rim or score >= .95):
            observed.append((ident, score))
            recovered += int(rim == 0)
        else:
            observed.append((None, 0.0))
    if attempt is not None:
        attempt["recoveredRims"] = recovered
    return grid, observed


class ItemBenchReader:
    def __init__(self) -> None:
        self._grid: Grid | None = None
        self._grid_viewport = None
        self._catalog_key = None
        self._pending: tuple[list[tuple[str | None, float]], float] | None = None
        self._confirmed: dict[int, str] = {}
        self.last_attempt: dict | None = None

    def reset(self) -> None:
        self._pending = None

    def read(self, frame: Image.Image, layout: Layout, catalog: Catalog | None, captured: float,
             *, one_shot: bool = False, known_grid_only: bool = False) -> BenchReading | None:
        self.last_attempt = None
        patch = catalog.patch if catalog else None
        known = frozenset(item.id for item in catalog.items if item.kind not in ("consumables", "charms")) if catalog else frozenset(labels()[0])
        key = (patch, known)
        if self._catalog_key != key:
            self.reset()
            self._confirmed.clear()
            self._grid, self._grid_viewport = None, None
            self._catalog_key = key

        viewports = edge_viewports(frame, layout)
        if known_grid_only:
            if self._grid is None or self._grid_viewport not in viewports:
                return None
            viewports = (self._grid_viewport,)
        if self._grid_viewport in viewports:
            viewports = (self._grid_viewport, *(vp for vp in viewports if vp != self._grid_viewport))
        regions, scans = [], []
        for viewport in viewports:
            regions.append(bench_region(viewport))
            attempt = {"region": regions[-1], "scaleHint": layout.scale}
            scans.append(attempt)
            previous = self._grid if self._grid_viewport == viewport else None
            inventory = read_inventory(frame, Layout(layout.name, viewport, layout.scale), previous, known,
                                       catalog is not None, attempt, search=not known_grid_only)
            if inventory is not None:
                break
        if inventory is None:
            self.reset()
            self.last_attempt = {"visible": False, "attempted": True, "regions": regions, "scans": scans, "reason": "No repeated slot grid"}
            return None

        grid, slots = inventory
        if previous != grid:
            self.reset()
            self._confirmed.clear()
        self._grid, self._grid_viewport = grid, viewport
        raw = Counter(ident for ident, _ in slots if ident)
        self.last_attempt = {"visible": True, "attempted": True, "regions": regions, "scans": scans, "scale": grid.scale,
                             "slots": len(slots), "unread": sum(ident is None for ident, _ in slots),
                             "candidates": dict(raw)}
        before = Counter(ident for ident in self._confirmed.values() if ident)
        confirmed = []
        old = self._pending
        self._pending = slots, captured
        if one_shot:
            confirmed = [(index, ident, score) for index, (ident, score) in enumerate(slots) if ident is not None]
        elif old and 0 < captured - old[1] < ITEM_AGREEMENT_SECONDS:
            confirmed = [(index, ident, min(score, prior_score))
                         for index, ((ident, score), (prior, prior_score)) in enumerate(zip(slots, old[0]))
                         if ident is not None and ident == prior]
        if not confirmed:
            self.last_attempt["agreement"] = "No readable slots on request" if one_shot else "Awaiting another frame"
            return None

        self._confirmed.update((index, ident) for index, ident, _ in confirmed)
        counts = Counter(ident for _, ident, _ in confirmed if ident)
        cleared = before - Counter(ident for ident in self._confirmed.values() if ident)
        # An expanded column disappearing is occlusion, so it cannot clear a slot.
        unread = max(len(slots), max(self._confirmed, default=-1) + 1) - len(confirmed)
        score = min((confidence for _, ident, confidence in confirmed if ident), default=1.0)
        self.last_attempt.update(agreement="Confirmed on request" if one_shot else "Confirmed",
                                 confidence=round(score if counts else 0, 3), confirmedSlots=len(confirmed),
                                 unresolvedSlots=unread, cleared=dict(cleared))
        return BenchReading(patch, tuple(sorted(counts.items())), score, unread, tuple(sorted(cleared.items())))


def craftable_items(counts: Counter, item_index: dict[str, Item], comp: Comp,
                    equipped: tuple[tuple[str, int], ...] = ()) -> list[dict]:
    wants = Counter(comp.item_targets)
    attached = Counter(dict(equipped))
    choices = []
    for priority, ident in enumerate(dict.fromkeys(comp.item_targets), 1):
        recipe = item_index[ident].recipe if ident in item_index else ()
        possible, loose_only = craft_count(recipe, counts, attached)
        if possible:
            choices.append({
                "id": ident, "name": item_index[ident].name, "priority": priority, "count": min(possible, wants[ident]),
                "recipe": [{"id": part, "name": item_index[part].name, "count": needed}
                           for part, needed in Counter(recipe).items()],
                **({"onBoard": min(possible, wants[ident]) - loose_only} if min(possible, wants[ident]) > loose_only else {}),
            })
    return choices


def item_bench_state(reading: BenchReading | None, catalog: Catalog | None, comp: Comp | None,
                     data_status: str, equipped: tuple[tuple[str, int], ...] = ()) -> dict:
    if catalog is None:
        comp = None
    result = {"status": "stale" if catalog else "unavailable", "dataStatus": data_status, "fresh": False,
              "confidence": 0.0, "unreadSlots": None, "components": [], "completed": [],
              "comp": {"id": comp.id, "name": comp.name, "tier": comp.tier} if comp else None,
              "suggestionStatus": "unavailable", "suggestions": []}
    if catalog:
        result["suggestionStatus"] = "stale" if comp else "read-only"
    if reading is None or (catalog and reading.patch != catalog.patch):
        return result

    index = {item.id: item for item in catalog.items} if catalog else {}
    names = {ident: item.name for ident, item in index.items() if item.kind == "components"} if catalog else labels()[0]
    counts = Counter({ident: count for ident, count in reading.counts if ident in names})
    completed = {ident: count for ident, count in reading.counts if ident in index and ident not in names}
    unread = reading.unread + sum(count for ident, count in reading.counts if ident not in counts and ident not in completed)
    if unread and not (counts or completed):
        result.update(status="stale", unreadSlots=unread)
        return result
    result.update(status="partial" if unread else "live", fresh=True, confidence=round(reading.confidence, 3),
                  unreadSlots=unread, components=[
                      {"id": ident, "name": names[ident], "count": count, "icon": f"/component-icons/{ident}"}
                      for ident, count in counts.items()
                  ], completed=[{"id": ident, "name": index[ident].name, "count": count, "icon": f"/item-icons/{ident}"}
                                for ident, count in completed.items()])
    if comp:
        result.update(suggestionStatus="ready", suggestions=craftable_items(counts, index, comp, equipped))
    return result

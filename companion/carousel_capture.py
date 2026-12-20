"""Match visible 2D carousel item art and optional champion portraits."""

from base64 import b64decode
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from itertools import combinations
import json
from pathlib import Path

import numpy as np
from PIL import Image

from .augment_advice import OFFER_STAGES
from .augment_capture import OfferReading
from .carousel_advice import Candidate, CarouselReading
from .comp_recommendation import round_number
from .hud import Layout, REFERENCE_SIZE
from .item_bench import icon_art
from .live_data import Catalog
from .state import FRESH_SECONDS

ASSET_FILE = Path(__file__).with_name("set19_icons.json")
CAROUSEL_BOX = (465, 205, 1455, 842)
AUGMENT_BOX = (391, 133, 673, 348)
HELD_ICON_SIZES = (14, 16, 17, 18, 20, 22, 24, 26)
ITEM_SIZES = (12, 14, 16, 18, 20, 22)
MIN_COARSE = .84
MIN_FINE = .84
MIN_MARGIN = .074


@lru_cache
def artwork() -> dict[str, dict[str, bytes]]:
    return {key: {ident: b64decode(data, validate=True) for ident, data in images.items()}
            for key, images in json.loads(ASSET_FILE.read_bytes()).items()}


def normalized(values: np.ndarray) -> np.ndarray:
    values = values - values.mean(axis=-1, keepdims=True)
    return values / np.maximum(np.linalg.norm(values, axis=-1, keepdims=True), 1e-6)


def signature(image: Image.Image, side: int) -> np.ndarray:
    pixels = np.asarray(image.convert("RGB").resize((side, side), Image.Resampling.BOX), dtype=np.float32)
    return normalized(pixels.reshape(-1))


@dataclass(frozen=True)
class Tile:
    ident: str | None
    x: int
    y: int
    side: int
    confidence: float


class ArtMatcher:
    def __init__(self, images: dict[str, bytes]) -> None:
        self.ids = tuple(images)
        samples = [Image.open(BytesIO(data)) for data in images.values()]
        self.coarse = np.asarray([signature(sample, 4) for sample in samples], dtype=np.float32)
        self.fine = np.asarray([signature(sample, 12) for sample in samples], dtype=np.float32)

    def closest(self, image: Image.Image) -> tuple[str | None, float, float]:
        if not self.ids:
            return None, 0.0, 0.0
        resemblance = np.einsum("ij,j->i", self.fine, signature(image, 12), optimize=False)
        best = int(resemblance.argmax())
        score = float(resemblance[best])
        runner_up = float(np.partition(resemblance, -2)[-2]) if len(self.ids) > 1 else 0.0
        return self.ids[best], score, score - runner_up

    def identify(self, image: Image.Image) -> tuple[str | None, float]:
        ident, score, margin = self.closest(image)
        if score < MIN_FINE or margin < MIN_MARGIN:
            return None, score
        return ident, score

    def locate(self, image: Image.Image, sizes: tuple[int, ...], allowed: frozenset[str] | None = None,
               maximum: int = 14) -> list[Tile]:
        if not self.ids:
            return []
        columns = [i for i, ident in enumerate(self.ids) if allowed is None or ident in allowed]
        if not columns:
            return []
        references = self.coarse[columns]
        pixels = np.asarray(image.convert("RGB"), dtype=np.float32)
        integral = np.pad(pixels.cumsum(axis=0).cumsum(axis=1), ((1, 0), (1, 0), (0, 0)))
        finds = []
        for side in sizes:
            xs = np.arange(0, image.width - side + 1, 2)
            ys = np.arange(0, image.height - side + 1, 2)
            if not len(xs) or not len(ys):
                continue
            y, x = np.meshgrid(ys, xs, indexing="ij")
            x, y = x.reshape(-1), y.reshape(-1)
            coarse = []
            edges = [round(side * i / 4) for i in range(5)]
            for top, bottom in zip(edges, edges[1:]):
                for left, right in zip(edges, edges[1:]):
                    summation = (integral[y + bottom, x + right] - integral[y + top, x + right]
                                 - integral[y + bottom, x + left] + integral[y + top, x + left])
                    coarse.append(summation / ((bottom - top) * (right - left)))
            cube = normalized(np.concatenate(coarse, axis=-1))
            # Explicit einsum avoids spawning a BLAS thread team for small per-frame reads.
            proximity = np.einsum("ij,kj->ik", cube, references, optimize=False).max(axis=1)
            plausible = np.flatnonzero(proximity >= MIN_COARSE)
            if len(plausible) > 110:
                plausible = plausible[np.argpartition(proximity[plausible], -110)[-110:]]
            for pos in plausible:
                left, top = int(x[pos]), int(y[pos])
                ident, confidence = self.identify(image.crop((left, top, left + side, top + side)))
                if confidence < .94 and proximity[pos] >= .90:
                    for dx, dy in ((0, -1), (1, 0), (-1, 0), (0, 1), (1, -1), (-1, -1), (1, 1), (-1, 1)):
                        bx, by = int(x[pos]) + dx, int(y[pos]) + dy
                        if 0 <= bx <= image.width - side and 0 <= by <= image.height - side:
                            alternative, score = self.identify(image.crop((bx, by, bx + side, by + side)))
                            if alternative is not None and (ident is None or score > confidence):
                                ident, confidence, left, top = alternative, score, bx, by
                if (ident is not None and (allowed is None or ident in allowed)) or confidence >= MIN_FINE:
                    finds.append(Tile(ident if allowed is None or ident in allowed else None,
                                      left, top, side, confidence))

        picks = []
        for tile in sorted(finds, key=lambda tile: (tile.ident is not None, tile.confidence), reverse=True):
            cx, cy = tile.x + tile.side / 2, tile.y + tile.side / 2
            if any(abs(cx - pick.x - pick.side / 2) < max(tile.side, pick.side) * .66
                   and abs(cy - pick.y - pick.side / 2) < max(tile.side, pick.side) * .66 for pick in picks):
                continue
            picks.append(tile)
            if len(picks) == maximum:
                break
        return picks


def viewport_box(layout: Layout) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = layout.viewport
    width, height = REFERENCE_SIZE
    unit = min((x1 - x0) / width, (y1 - y0) / height)
    source_w = width * unit
    left = (x0 + x1 - source_w) / 2
    vertical = (y0 + y1 - height * unit) / 2
    return left, vertical, left + source_w, vertical + height * unit


def viewport_frame(frame: Image.Image, layout: Layout) -> Image.Image:
    return frame.resize(REFERENCE_SIZE, Image.Resampling.BILINEAR, box=viewport_box(layout))


def ring_frame(frame: Image.Image, layout: Layout) -> Image.Image:
    x0, y0, x1, y1 = layout.viewport
    width, height = REFERENCE_SIZE
    unit = min((x1 - x0) / width, (y1 - y0) / height)
    left, top = (x0 + x1 - width * unit) / 2, (y0 + y1 - height * unit) / 2
    x, y, right, bottom = CAROUSEL_BOX
    return frame.resize(((right - x) // 2, (bottom - y) // 2), Image.Resampling.BILINEAR,
                        box=(left + x * unit, top + y * unit, left + right * unit, top + bottom * unit))


def carousel_round(stage: str | None) -> bool:
    value = round_number(stage)
    return bool(value and 2 <= value[0] <= 6 and value[1] == 4)


class CarouselReader:
    def __init__(self) -> None:
        self._patch: str | None = None
        self._items: ArtMatcher | None = None
        self._portraits: ArtMatcher | None = None
        self._previous: tuple[str, float, Counter, Counter] | None = None
        self.identified = 0

    def reset(self) -> None:
        self._previous = None
        self.identified = 0

    def matchers(self, catalog: Catalog) -> tuple[ArtMatcher, ArtMatcher]:
        if self._patch != catalog.patch:
            reference = artwork() if catalog.game_set == 19 else {}
            items = reference.get("items", {})
            old = icon_art()
            shown = {item.id: items.get(item.id, old.get(item.id)) for item in catalog.items
                     if item.kind in ("components", "craftables", "emblems", "radiants", "ornns", "supports")}
            portraits = reference.get("portraits", {})
            self._items = ArtMatcher({ident: data for ident, data in shown.items() if data is not None})
            self._portraits = ArtMatcher({champ.id: portraits[champ.id] for champ in catalog.champions if champ.id in portraits})
            self._patch = catalog.patch
            self.reset()
        return self._items, self._portraits

    def read(self, frame: Image.Image, layout: Layout, catalog: Catalog | None, stage: str | None,
             own_view: bool, timestamp: float, *, fast: bool = False) -> CarouselReading | None:
        if catalog is None or not carousel_round(stage) or own_view:
            self.reset()
            return None
        item_art, portrait_art = self.matchers(catalog)
        area = ring_frame(frame, layout)
        components = frozenset(item.id for item in catalog.items if item.kind == "components")
        allowed = components if fast and int(stage[0]) < 5 else None
        tiles = item_art.locate(area, ITEM_SIZES, allowed)
        self.identified = sum(tile.ident is not None for tile in tiles)
        options = []
        observed_items = Counter()
        observed_pairs = Counter()
        portrait_counts = Counter()
        for tile in tiles:
            champion = None if fast else self.portrait(area, tile, portrait_art)
            if tile.ident is not None:
                observed_items[tile.ident] += 1
                if champion is not None:
                    portrait_counts[champion] += 1
            options.append((tile, champion))
        # A portrait claimed by two neighboring item tiles cannot identify either holder.
        for tile, champion in options:
            if tile.ident and champion and portrait_counts[champion] == 1:
                observed_pairs[(tile.ident, champion)] += 1
        previous = self._previous
        self._previous = (stage, timestamp, observed_items, observed_pairs)
        prior_items, prior_pairs = (previous[2:] if previous and previous[0] == stage
                                   and 0 < timestamp - previous[1] < FRESH_SECONDS else (Counter(), Counter()))
        counts = prior_items & observed_items
        pairs = prior_pairs & observed_pairs
        candidates = []
        for tile, champion in sorted(options, key=lambda row: (row[0].ident is None, row[1] is None, -row[0].confidence)):
            item = tile.ident if counts[tile.ident] > 0 else None
            confirmed = champion if item and pairs[(item, champion)] > 0 else None
            if item:
                counts[item] -= 1
            if confirmed:
                pairs[(item, confirmed)] -= 1
            x = round((CAROUSEL_BOX[0] + 2 * tile.x + tile.side) / REFERENCE_SIZE[0], 4)
            y = round((CAROUSEL_BOX[1] + 2 * tile.y + tile.side) / REFERENCE_SIZE[1], 4)
            candidates.append(Candidate(item, confirmed, x, y))
        candidates.sort(key=lambda row: (row.y, row.x))
        return CarouselReading(catalog.patch, stage, tuple(candidates))

    @staticmethod
    def portrait(image: Image.Image, tile: Tile, portraits: ArtMatcher) -> str | None:
        if not portraits.ids:
            return None
        side = tile.side
        cx, cy = tile.x + side / 2, tile.y + side / 2
        matches = set()
        for width in (side, side - 2, side + 2):
            step = (side + width) / 2 + 2
            for dx, dy in ((-step, 0), (step, 0), (0, -step), (0, step)):
                for sx, sy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                    left, top = round(cx + dx + sx - width / 2), round(cy + dy + sy - width / 2)
                    if 0 <= left <= image.width - width and 0 <= top <= image.height - width:
                        ident, score = portraits.identify(image.crop((left, top, left + width, top + width)))
                        if ident and score >= .90:
                            matches.add(ident)
        return next(iter(matches)) if len(matches) == 1 else None


class HeldAugmentReader:
    """Confirm the left-side pedestal icons even if no offer was observed."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._patch = None
        self._matcher = None
        self._offers: dict[str, set[str]] = {}
        self._held: dict[str, str] = {}
        self._pending = None
        self._last_scan = None
        self.last_attempt: dict | None = None

    def needs_scan(self, catalog: Catalog | None, stage: str | None, timestamp: float) -> bool:
        current = round_number(stage)
        if catalog is None or catalog.game_set != 19 or current is None or current < (2, 1):
            return False
        slots = sum(round_number(round_) <= current for round_ in OFFER_STAGES)
        interval = .8 if len(self._held) < slots else 2.5
        return self._patch != catalog.patch or self._last_scan is None or timestamp - self._last_scan >= interval

    def observe(self, frame: Image.Image, layout: Layout, catalog: Catalog | None, stage: str | None,
                offer: OfferReading | None, timestamp: float, own_view: bool) -> tuple[tuple[str, str], ...]:
        if catalog is None or catalog.game_set != 19:
            return ()
        if self._patch != catalog.patch:
            # A patch label change within a match need not forget its choices.
            self._pending = None
            self._matcher = None
            self._patch = catalog.patch
        if offer and offer.stage in OFFER_STAGES and offer.patch == catalog.patch:
            self._offers.setdefault(offer.stage, set()).update(ident for ident in offer.ids if ident)
        elif own_view and (current := round_number(stage)) is not None and current >= (2, 1):
            self._last_scan = timestamp
            stages = [round_ for round_ in OFFER_STAGES if round_number(round_) <= current]
            self.find(frame, layout, catalog, stages, timestamp)
        return tuple(sorted(self._held.items()))

    def find(self, frame: Image.Image, layout: Layout, catalog: Catalog, stages: list[str], timestamp: float) -> None:
        by_id = {a.id: a for a in catalog.augments}
        if self._matcher is None:
            gallery = artwork()["augments"]
            self._matcher = ArtMatcher({ident: gallery[ident] for ident in by_id if ident in gallery})
        eligible = frozenset(ident for ident, augment in by_id.items()
                             if not augment.stages or set(stages).intersection(augment.stages))
        x, y, right, bottom = AUGMENT_BOX
        x0, y0, x1, _ = viewport_box(layout)
        unit = (x1 - x0) / REFERENCE_SIZE[0]
        region = (x0 + x * unit, y0 + y * unit, x0 + right * unit, y0 + bottom * unit)
        area = frame.resize(((right - x) // 2, (bottom - y) // 2), Image.Resampling.BILINEAR, box=region)
        tiles = sorted((tile for tile in self._matcher.locate(area, HELD_ICON_SIZES, eligible, maximum=5)
                        if tile.ident and tile.confidence >= .91), key=lambda tile: tile.x)
        self.last_attempt = {"region": [round(n) for n in region], "sizes": HELD_ICON_SIZES,
                             "icons": [[tile.ident, round(tile.confidence, 3)] for tile in tiles]}
        ids = tuple(tile.ident for tile in tiles)
        if not ids or len(ids) != len(set(ids)) or len(ids) > len(stages):
            self._pending = None
            return

        # The pedestals display picks in round order. If one icon is obscured,
        # only assign a round when every eligible alignment agrees on it.
        assignments = []
        for rounds in combinations(stages, len(ids)):
            if all(
                (not by_id[ident].stages or round_ in by_id[ident].stages)
                and self._held.get(round_, ident) == ident
                and (ident not in self._held.values() or self._held.get(round_) == ident)
                and (ident in self._offers.get(round_, ()) or all(ident not in seen for seen in self._offers.values()))
                for round_, ident in zip(rounds, ids)
            ):
                assignments.append(set(zip(rounds, ids)))
        sample = set.intersection(*assignments) if assignments else set()
        self.last_attempt["matched"] = sorted(sample)
        if self._pending and 0 < timestamp - self._pending[0] < 4:
            self._held.update(sample & self._pending[1])
        self._pending = (timestamp, sample)

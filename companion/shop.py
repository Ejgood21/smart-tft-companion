"""Read and confirm the names and prices in the five visible shop slots."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from subprocess import SubprocessError

from PIL import Image

from .hud import MIN_CONFIDENCE, REFERENCE_SIZE, Layout, Tesseract, Word
from .live_data import Catalog, Champion, Comp
from .ocr_names import glyph_key, normalize_name, single_glyph_change
from .roster import OwnedUnit
from .state import ConfirmReadings, Reading

SLOT_KEYS = ("1", "2", "3", "4", "5")
PRICES = "12345"
# At reference size, each footer is 202 pixels wide. Anchor the row at
# the screen center and bottom, so ultrawide captures don't stretch it.
SHOP_LEFT = -411
SLOT_WIDTH = 202
ROW_HEIGHT = 32
ROW_STRIDE = 42
NAME_BOUNDS = (7, 166)
PRICE_BOUNDS = (174, 196)


@dataclass(frozen=True)
class ShopSlot:
    champion: Champion | None = None
    confidence: float = 0.0


@dataclass(frozen=True)
class ShopReading:
    patch: str
    slots: tuple[ShopSlot, ...]


def match_champion(
    name: str, price: str, name_confidence: float, price_confidence: float,
    champions: tuple[Champion, ...],
) -> Champion | None:
    if len(price) != 1 or price not in PRICES or min(name_confidence, price_confidence) < MIN_CONFIDENCE:
        return None
    key = normalize_name(name)
    if not key:
        return None
    folded = glyph_key(key)
    candidates = [
        (champion, normalized)
        for champion in champions if champion.cost == int(price)
        and glyph_key(normalized := normalize_name(champion.name)) == folded
    ]
    if len(candidates) != 1:
        return None
    champion, normalized = candidates[0]
    if key == normalized:
        return champion
    if (len(key) >= 4 and name_confidence >= 0.82 and single_glyph_change(normalized, key)
            and not any(normalize_name(other.name) == key for other in champions)):
        return champion
    return None


def slot_words(words: list[Word]) -> list[list[Word]]:
    lines: list[list[Word]] = [[] for _ in SLOT_KEYS]
    for word in words:
        middle = word.y + word.height / 2
        slot = int(middle // ROW_STRIDE)
        if 0 <= slot < len(lines) and 8 <= word.height <= 27 and middle % ROW_STRIDE < ROW_HEIGHT:
            lines[slot].append(word)
    return [sorted(row, key=lambda word: word.x) for row in lines]


def confirmed_price(words: list[Word]) -> Word | None:
    if len(words) == 1 and len(words[0].text) == 1 and words[0].text in PRICES:
        return words[0] if words[0].confidence >= MIN_CONFIDENCE else None
    return None


def footer_rows(frame: Image.Image, viewport: tuple[int, int, int, int], hud_scale: float,
                bounds: tuple[int, int]) -> Image.Image | None:
    x0, y0, x1, y1 = viewport
    center = (x0 + x1) / 2
    ref_width, ref_height = REFERENCE_SIZE
    scale = min((x1 - x0) / ref_width, (y1 - y0) / ref_height) * hud_scale
    width = bounds[1] - bounds[0]
    rows = Image.new("RGB", (width, len(SLOT_KEYS) * ROW_STRIDE))
    top = y1 - 38 * scale
    bottom = top + ROW_HEIGHT * scale
    for slot in range(len(SLOT_KEYS)):
        left = center + (SHOP_LEFT + SLOT_WIDTH * slot + bounds[0]) * scale
        right = left + width * scale
        if not (x0 <= left < right <= x1 and y0 <= top < bottom <= y1):
            return None
        crop = frame.resize((width, ROW_HEIGHT), Image.Resampling.BICUBIC, box=(left, top, right, bottom))
        rows.paste(crop, (0, ROW_STRIDE * slot))
    return rows


class ShopReader:
    def __init__(self, ocr: Tesseract, pool: ThreadPoolExecutor) -> None:
        self.ocr = ocr
        self.pool = pool
        self.agreement = ConfirmReadings(SLOT_KEYS)
        self._catalog: Catalog | None = None
        self._viewport: tuple[int, int, int, int] | None = None
        self._scales: tuple[float, ...] = ()
        self._index = 0
        self._last_scale: float | None = None
        self._working_scale: float | None = None
        self._missed = False

    def read(self, frame: Image.Image, layout: Layout, catalog: Catalog | None,
             captured: float) -> ShopReading | None:
        if catalog is None:
            self.agreement.reset()
            self._catalog = None
            return None
        if self._catalog is not catalog:
            if (self._catalog is None or self._catalog.patch != catalog.patch
                    or self._catalog.champions != catalog.champions):
                self.agreement.reset()
            self._catalog = catalog
        if layout.viewport != self._viewport:
            self.agreement.reset()
            self._viewport = layout.viewport
            self._scales = tuple(dict.fromkeys((layout.scale, 1.0, 0.85, 1.15)))
            self._index = 0
            self._working_scale = None
            self._missed = False

        scale = self._scales[self._index]
        if scale != self._last_scale:
            self.agreement.reset()
            self._last_scale = scale
        observed = self.scan(frame, layout, scale, catalog.champions)
        if any(slot.champion for slot in observed):
            self._working_scale, self._missed = scale, False
        else:
            if self._working_scale != scale or self._missed:
                self._index = (self._index + 1) % len(self._scales)
            self._missed = True

        readings = {
            key: Reading(slot.champion.id if slot.champion else None, slot.confidence)
            for key, slot in zip(SLOT_KEYS, observed)
        }
        confirmed = self.agreement.update(readings, captured)
        return ShopReading(catalog.patch, tuple(
            ShopSlot(slot.champion if confirmed[key].value is not None else None, confirmed[key].confidence)
            for key, slot in zip(SLOT_KEYS, observed)
        ))

    def scan(self, frame: Image.Image, layout: Layout, scale: float,
             champions: tuple[Champion, ...]) -> tuple[ShopSlot, ...]:
        names = footer_rows(frame, layout.viewport, scale, NAME_BOUNDS)
        prices = footer_rows(frame, layout.viewport, scale, PRICE_BOUNDS)
        if names is None or prices is None:
            return (ShopSlot(),) * len(SLOT_KEYS)
        price_job = self.pool.submit(self.words, prices, None, PRICES)
        names_found = self.words(names, None)
        prices_found = price_job.result()
        name_slots, price_slots = slot_words(names_found), slot_words(prices_found)
        result = [self.parse_slot(name, price, champions) for name, price in zip(name_slots, price_slots)]
        if not (names_found or prices_found) or all(slot.champion for slot in result):
            return tuple(result)

        # Low-contrast digits can vanish during automatic contrast adjustment.
        # Retain any accepted price so a retry can't override it to fit a name.
        needs_price_retry = any(not confirmed_price(price) for price in price_slots)
        price_retry = self.pool.submit(self.words, prices, 115, PRICES) if needs_price_retry else None
        other_names = slot_words(self.words(names, 115))
        other_prices = slot_words(price_retry.result()) if price_retry else price_slots
        for index, slot in enumerate(result):
            if slot.champion is None:
                price = price_slots[index] if confirmed_price(price_slots[index]) else other_prices[index]
                original = self.parse_slot(name_slots[index], price, champions)
                alternate = self.parse_slot(other_names[index], price, champions)
                if original.champion and alternate.champion and original.champion != alternate.champion:
                    continue
                result[index] = original if original.champion else alternate
        return tuple(result)

    def words(self, image: Image.Image, threshold: int | None, chars: str | None = None) -> list[Word]:
        try:
            return self.ocr.words(image, (0, 0, *image.size), psm=6, chars=chars,
                                  threshold=threshold, white_text=True, upscale=2)
        except (OSError, ValueError, SubprocessError):
            return []

    @staticmethod
    def parse_slot(name: list[Word], price: list[Word], champions: tuple[Champion, ...]) -> ShopSlot:
        price_word = confirmed_price(price)
        if not name or price_word is None:
            return ShopSlot()
        name_confidence = min(token.confidence for token in name)
        champion = match_champion(" ".join(token.text for token in name), price_word.text,
                                  name_confidence, price_word.confidence, champions)
        return ShopSlot(champion, min(name_confidence, price_word.confidence) if champion else 0.0)


def shop_state(reading: ShopReading | None, catalog: Catalog | None, comp: Comp | None,
               gold: int | None, data_status: str, owned: dict[str, OwnedUnit] | None = None) -> dict:
    current = reading is not None and catalog is not None and reading.patch == catalog.patch
    champions = set(catalog.champions) if catalog else set()
    slots = []
    for index, slot in enumerate(reading.slots if current else (ShopSlot(),) * len(SLOT_KEYS), 1):
        champion = slot.champion if slot.champion in champions else None
        action = None
        priority = None
        upgrade_stars = None
        if catalog is None:
            action = "unavailable"
        elif champion is not None and comp is not None:
            if champion.id not in comp.final_units:
                action = "ignore"
            elif gold is None:
                action = "gold-unread"
            else:
                action = "buy" if gold >= champion.cost else "unaffordable"
            if action in ("buy", "unaffordable", "gold-unread") and owned and (unit := owned.get(champion.id)):
                upgrade = unit.next_upgrade
                if upgrade and upgrade[1] == 1:
                    priority, upgrade_stars = "upgrade", upgrade[0]
                elif unit.board_stars == 1 and unit.copies == 1:
                    priority = "board-copy"
        slots.append({
            "slot": index, "fresh": champion is not None,
            "name": champion.name if champion else None, "cost": champion.cost if champion else None,
            "confidence": slot.confidence if current else 0.0, "action": action,
            "priority": priority, "upgradeStars": upgrade_stars,
        })
    count = sum(slot["fresh"] for slot in slots)
    status = "unavailable" if catalog is None else "live" if count == len(SLOT_KEYS) else "partial" if count else "stale"
    return {"status": status, "dataStatus": data_status, "slots": slots,
            "comp": {"id": comp.id, "name": comp.name, "tier": comp.tier} if comp else None}

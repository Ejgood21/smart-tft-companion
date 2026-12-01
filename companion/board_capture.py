"""Observe star badges and independently visible labels in the player's arena."""

from dataclasses import dataclass
import re
from subprocess import SubprocessError

from PIL import Image, ImageChops

from .hud import MIN_CONFIDENCE, REFERENCE_SIZE, Layout, Tesseract
from .live_data import Catalog, Champion
from .ocr_names import glyph_key, normalize_name, single_glyph_change
from .roster import BENCH_SLOTS, RosterReading, UnitSlot
from .state import ConfirmReadings, Reading

# The arena camera retains its aspect ratio as the HUD widens. Project the
# perspective rows and bench into a 1080p reference area with centered framing.
BOARD_ROWS = ((560, 115, 449), (602, 118, 521), (528, 123, 596), (566, 129, 676))
BENCH_ROW = (423, 116.5, 787)
CELLS = tuple((round(left + pitch * col), foot_y - 103)
              for row, (left, pitch, foot_y) in enumerate((*BOARD_ROWS, BENCH_ROW))
              for col in range(BENCH_SLOTS if row == len(BOARD_ROWS) else 7))
SLOT_KEYS = tuple(str(i) for i in range(len(CELLS)))
BAR = re.compile(rb"\xff+")


@dataclass(frozen=True)
class Badge:
    x: int
    y: int
    width: int
    stars: int


def match_unit(text: str, confidence: float, champions: tuple[Champion, ...]) -> Champion | None:
    key = normalize_name(text)
    if not key or confidence < MIN_CONFIDENCE:
        return None
    folded = glyph_key(key)
    possible = [(c, name) for c in champions if glyph_key(name := normalize_name(c.name)) == folded]
    if len(possible) != 1:
        return None
    champion, name = possible[0]
    if key == name or confidence >= .85 and len(key) >= 4 and single_glyph_change(name, key):
        return champion
    return None


def reference_view(image: Image.Image, layout: Layout) -> Image.Image:
    x0, y0, x1, y1 = layout.viewport
    width, height = REFERENCE_SIZE
    scale = min((x1 - x0) / width, (y1 - y0) / height)
    dx, dy = width * scale / 2, height * scale / 2
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return image.resize(REFERENCE_SIZE, Image.Resampling.BILINEAR, box=(cx - dx, cy - dy, cx + dx, cy + dy))


def badge_stars(pixels, x: int, y: int, size: float) -> int | None:
    votes = [0, 0, 0]
    for py in range(y - round(4 * size), y + round(7 * size)):
        for px in range(x - round(11 * size), x - round(2 * size)):
            r, g, b = pixels[px, py]
            if r >= 135 and r - g >= 31 and g - b >= 18:
                votes[0] += 1
            elif b >= 134 and g - r >= 25 and b >= g:
                votes[1] += 1
            elif r >= 169 and 0 <= r - g <= 27 and g - b >= 72:
                votes[2] += 1
    ranked = sorted(enumerate(votes, 1), key=lambda pair: pair[1], reverse=True)
    stars, count = ranked[0]
    return stars if count >= 7 and count >= 2 * ranked[1][1] else None


def find_badges(view: Image.Image, scale: float) -> list[Badge]:
    x0, y0, x1, y1 = 345, 270, 1455, 745
    cropped = view.crop((x0, y0, x1, y1))
    r, g, b = cropped.split()
    maximum = r.point([255] * 43 + [0] * 213)
    minimum = g.point([0] * 155 + [255] * 101)
    mask = ImageChops.multiply(maximum, ImageChops.multiply(minimum, b.point([255] * 45 + [0] * 211))).tobytes()
    width = x1 - x0
    pixels = view.load()
    badges = []
    for i in range(y1 - y0):
        for run in BAR.finditer(mask[i * width:(i + 1) * width]):
            length = run.end() - run.start()
            if not 46 * scale <= length <= 83 * scale:
                continue
            x, y = x0 + run.start(), y0 + i
            if any(abs(badge.x - x) <= 4 and abs(badge.y - y) <= 4 for badge in badges):
                continue
            top = [pixels[x + round(length * fraction), y - round(2 * scale)] for fraction in (.15, .5, .85)]
            if sum(max(px) <= 90 for px in top) < 2:
                continue
            stars = badge_stars(pixels, x, y, scale)
            if stars:
                badges.append(Badge(x, y, length, stars))
    return badges


def assign_badges(badges: list[Badge]) -> dict[int, Badge]:
    placed = {}
    conflicts = set()
    for badge in badges:
        cx = badge.x + badge.width / 2
        near = sorted((abs(x - cx) + abs(y - badge.y), i) for i, (x, y) in enumerate(CELLS)
                      if abs(x - cx) <= 39 and abs(y - badge.y) <= 36)
        if not near or len(near) > 1 and near[1][0] - near[0][0] < 12:
            continue
        slot = near[0][1]
        if slot in placed:
            conflicts.add(slot)
        placed[slot] = badge
    return {slot: badge for slot, badge in placed.items() if slot not in conflicts}


class BoardReader:
    def __init__(self, ocr: Tesseract) -> None:
        self.ocr = ocr
        self.agreement = ConfirmReadings(SLOT_KEYS)
        self.badge_agreement = ConfirmReadings(SLOT_KEYS)
        self._layout: Layout | None = None
        self._patch = None
        self.last_attempt: dict | None = None

    def reset(self) -> None:
        self.agreement.reset()
        self.badge_agreement.reset()

    def read(self, image: Image.Image, layout: Layout, catalog: Catalog | None, captured: float,
             home_hud: bool, shop_visible: bool = False) -> RosterReading | None:
        if catalog is None or not home_hud:
            self.reset()
            self.last_attempt = None
            return None
        if layout != self._layout or catalog.patch != self._patch:
            self.reset()
            self._layout, self._patch = layout, catalog.patch

        view = reference_view(image, layout)
        badges = find_badges(view, layout.scale)
        if layout.scale != 1.0 and not badges:
            badges = find_badges(view, 1.0)
        placed = assign_badges(badges)
        if not placed and not shop_visible:
            self.reset()
            self.last_attempt = {"badges": len(badges), "placed": 0, "named": 0, "confirmed": 0}
            return None
        names = self.names(view, placed, catalog.champions)
        readings = {SLOT_KEYS[index]: Reading(f"{champion.id}:{placed[index].stars}", confidence)
                    for index, (champion, confidence) in names.items()}
        confirmed = self.agreement.update(readings, captured)
        confirmed_badges = self.badge_agreement.update({SLOT_KEYS[i]: Reading(badge.stars, 1.0)
                                                        for i, badge in placed.items()}, captured)
        slots = []
        for index, key in enumerate(SLOT_KEYS):
            badge = placed.get(index)
            accepted = confirmed[key]
            champion = names[index][0] if accepted.value is not None else None
            stars = confirmed_badges[key].value
            slots.append(UnitSlot(champion, stars if isinstance(stars, int) else None,
                                  accepted.confidence, badge is not None))
        self.last_attempt = {"badges": len(badges), "placed": len(placed), "named": len(names),
                             "confirmed": sum(slot.champion is not None for slot in slots)}
        return RosterReading(catalog.patch, tuple(slots))

    def names(self, view: Image.Image, placed: dict[int, Badge], champions: tuple[Champion, ...]) -> dict:
        if not placed:
            return {}
        width, height, stride = 128, 21, 31
        strip = Image.new("RGB", (width, len(placed) * stride))
        indexes = sorted(placed)
        for row, index in enumerate(indexes):
            badge = placed[index]
            center = badge.x + badge.width // 2
            bounds = (center - width // 2, badge.y - height - 8, center + width // 2, badge.y - 8)
            strip.paste(view.crop(bounds), (0, row * stride))
        try:
            words = self.ocr.words(strip, (0, 0, *strip.size), psm=6, threshold=145, white_text=True, upscale=2)
        except (OSError, ValueError, SubprocessError):
            return {}

        seen = {index: [] for index in indexes}
        for word in words:
            center = word.y + word.height / 2
            row = int(center // stride)
            if 0 <= row < len(indexes) and center % stride < height and 8 <= word.height <= 19:
                seen[indexes[row]].append(word)
        matches = {}
        for index, tokens in seen.items():
            if tokens:
                tokens.sort(key=lambda word: word.x)
                if abs((tokens[0].x + tokens[-1].x + tokens[-1].width) / 2 - width / 2) > 18:
                    continue
                name = " ".join(word.text for word in tokens)
                confidence = min(word.confidence for word in tokens)
                if champion := match_unit(name, confidence, champions):
                    matches[index] = (champion, confidence)
        return matches

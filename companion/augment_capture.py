"""Read visible augment titles from the consented game capture."""

from dataclasses import dataclass
from statistics import median
from subprocess import SubprocessError

import numpy as np
from PIL import Image

from .augment_advice import name_match, name_groups
from .hud import Layout, Tesseract, Word
from .live_data import Catalog
from .ocr_names import normalize_name

HEADINGS = ("chooseone", "selectanaugment", "chooseanaugment", "chooseyouraugment")


@dataclass(frozen=True)
class OfferReading:
    stage: str | None
    patch: str | None
    ids: tuple[str | None, ...]
    rerollable: tuple[bool | None, ...] = (None, None, None)


@dataclass(frozen=True)
class RerollButtons:
    y: float
    available: tuple[bool | None, ...]


def text_lines(words: list[Word], tolerance: float) -> list[list[Word]]:
    lines: list[list[Word]] = []
    for word in sorted(words, key=lambda w: w.y + w.height / 2):
        center = word.y + word.height / 2
        if lines and abs(center - (lines[-1][0].y + lines[-1][0].height / 2)) <= tolerance:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line, key=lambda w: w.x) for line in lines]


def line_text(line: list[Word]) -> str:
    return " ".join(word.text for word in line)


def reroll_button_row(image: Image.Image, layout: Layout, *, tracking: bool = False) -> RerollButtons | None:
    """Find the chooser controls and distinguish bright, dim and unverified buttons."""
    x0, y0, x1, y1 = layout.viewport
    height = y1 - y0
    width = min(x1 - x0, height * 16 / 9)
    center = (x0 + x1) / 2
    top, bottom = 770, 952
    search = image.resize((1920, bottom - top), Image.Resampling.BILINEAR,
                          box=(center - width / 2, y0 + top * height / 1080,
                               center + width / 2, y0 + bottom * height / 1080))
    gray = np.asarray(search.convert("L"), dtype=np.int16)
    best = None
    for scale in dict.fromkeys((layout.scale, 1.0, 1.15, .85)):
        centers = (round(960 - 410 * scale), 960, round(960 + 410 * scale))
        profiles = np.stack([gray[:, x - 26:x + 26].mean(axis=1) for x in centers])
        before = profiles[:, :-8] - profiles[:, 6:-2]
        after = profiles[:, 6:] - profiles[:, :-6]
        upper = np.flatnonzero(before.max(axis=0) >= 17)
        lower = np.flatnonzero(after.max(axis=0) >= 17) + 6
        for y in upper:
            for end in lower[(lower - y >= 38) & (lower - y <= 66)]:
                band = gray[y + 9:end - 7]
                section = band.mean(axis=0)
                states = []
                for slot, center_x in enumerate(centers):
                    left = np.arange(center_x - round(62 * scale), center_x - round(41 * scale))
                    right = np.arange(center_x + round(41 * scale), center_x + round(62 * scale))
                    strength = min(before[slot, y], after[slot, end - 6],
                                   (section[left] - section[left + 5]).max(),
                                   (section[right] - section[right - 5]).max())
                    dark = profiles[slot, y + 9:end - 7].mean() < 92
                    if not dark or strength < 17:
                        states.append(None)
                        continue
                    # A dim outline is only authoritative at a known row. Use
                    # absolute rim brightness so a dark background can't make
                    # a disabled control look like a bright one.
                    rim = max(profiles[slot, y], profiles[slot, end])
                    states.append(True if strength >= 25 and rim >= 116 else False if rim < 100 else None)
                bright, dim = states.count(True), states.count(False)
                if bright == 3:
                    return RerollButtons((top + (y + end) / 2) / 1080, tuple(states))
                if bright + dim < 2 or not (bright or tracking):
                    continue
                score = bright + dim, bright
                if best is None or score > best[0]:
                    best = score, RerollButtons((top + (y + end) / 2) / 1080, tuple(states))
    return best[1] if best else None


class OfferReader:
    def __init__(self, ocr: Tesseract) -> None:
        self.ocr = ocr
        self.last_attempt: dict = {}

    def words(self, image, box, threshold=None) -> list[Word]:
        try:
            return self.ocr.words(image, box, psm=11, threshold=threshold, white_text=threshold is not None,
                                  upscale=2 if image.height <= 1080 else 1)
        except (OSError, ValueError, SubprocessError):
            return []

    def read(self, image: Image.Image, layout: Layout, stage: str | None, catalog: Catalog | None,
             *, button_row: RerollButtons | None = None, buttons_checked: bool = False) -> OfferReading | None:
        self.last_attempt = {"stage": stage, "viewport": list(layout.viewport), "headingFound": False,
                             "heading": [], "titles": [], "reason": "Chooser heading not found"}
        x0, y0, x1, y1 = layout.viewport
        height = y1 - y0
        width = min(x1 - x0, height * 16 / 9)
        center = (x0 + x1) / 2

        def region(left, top, right, bottom):
            return (round(center + left * width), round(y0 + top * height),
                    round(center + right * width), round(y0 + bottom * height))

        header = region(-0.23, 0.09, 0.23, 0.45)
        heading_y = None
        for threshold in (() if button_row is not None else (None, 145)):
            words = self.words(image, header, threshold)
            self.log_crop("heading", header, threshold, words)
            for line in text_lines(words, height * 0.012):
                if any(phrase in normalize_name(line_text(line)) for phrase in HEADINGS):
                    heading_y = (min(word.y for word in line) - y0) / height
                    break
            if heading_y is not None:
                break
        if not buttons_checked and button_row is None:
            button_row = reroll_button_row(image, layout, tracking=heading_y is not None)
        available = button_row.available if button_row is not None else (None, None, None)
        self.last_attempt.update(headingFound=heading_y is not None, buttonRow=button_row.y if button_row else None,
                                 rerollable=available, chooserFound=heading_y is not None or button_row is not None)
        if heading_y is None and button_row is None:
            return None
        self.last_attempt["reason"] = "Item catalog unavailable" if catalog is None else "Checking titles"
        if catalog is None:
            return OfferReading(stage, None, (None, None, None), available)

        groups = name_groups(catalog)
        # Title text is below the choice heading. Three aligned label columns
        # distinguish the choice cards from text elsewhere in the game window.
        strip = (region(-0.42, heading_y + 0.09, 0.42, min(heading_y + 0.36, 0.73)) if heading_y is not None
                 else region(-0.42, button_row.y - 0.49, 0.42, button_row.y - 0.19))
        readings = self.titles(image, strip, center, width, height, groups, stage, None)
        # An empty string marks a conflicting read. A second profile can fill
        # a missing OCR result but cannot turn conflicting evidence into advice.
        if None in readings:
            second = self.titles(image, strip, center, width, height, groups, stage, 145)
            readings = tuple((a or b) if "" not in (a, b) and not (a and b and a != b) else None
                             for a, b in zip(readings, second))
        duplicated = {ident for ident in readings if ident and readings.count(ident) != 1}
        ids = tuple(ident if ident and ident not in duplicated else None for ident in readings)
        self.last_attempt.update(reason="Titles read" if all(ids) else "Some or all titles unread", ids=ids,
                                 stageVerified=stage is not None)
        return OfferReading(stage, catalog.patch, ids, available)

    def log_crop(self, part: str, region, threshold, words: list[Word]) -> None:
        self.last_attempt[part].append({"region": list(region), "threshold": threshold,
                                       "words": [{"text": w.text, "confidence": round(w.confidence, 3)} for w in words[:48]]})

    def titles(self, image, strip, center, width, height, groups, stage, threshold) -> tuple[str | None, ...]:
        columns: list[list[Word]] = [[], [], []]
        tokens = self.words(image, strip, threshold)
        self.log_crop("titles", strip, threshold, tokens)
        for word in tokens:
            if not height * 0.009 <= word.height <= height * 0.047:
                continue
            offset = (word.x + word.width / 2 - center) / width
            column = 0 if offset < -0.087 else 2 if offset > 0.087 else 1
            columns[column].append(word)

        hits: list[tuple[int, str, float]] = []
        for slot, words in enumerate(columns):
            lines = text_lines(words, height * 0.010)
            for index, line in enumerate(lines):
                confidence = min(word.confidence for word in line)
                text = line_text(line)
                found, unsafe = name_match(text, confidence, groups, stage)
                y = median(word.y + word.height / 2 for word in line)
                if found is None and not unsafe and index + 1 < len(lines):
                    lower = lines[index + 1]
                    if min(w.y for w in lower) - max(w.y + w.height for w in line) < height * 0.014:
                        found, unsafe = name_match(text + " " + line_text(lower),
                                                   min(confidence, min(word.confidence for word in lower)), groups, stage)
                if found is not None or unsafe:
                    hits.append((slot, found.id if found else "", y))
        if not hits:
            return (None, None, None)
        # Prefer the row with the most independently matched titles. Equal
        # competing rows leave any conflicting slot unread.
        aligned = [[hit for hit in hits if abs(hit[2] - anchor[2]) <= height * 0.037] for anchor in hits]
        support = [len({slot for slot, ident, _ in row if ident}) for row in aligned]
        if max(support) < 2:
            return tuple("" if any(col == slot and ident == "" for col, ident, _ in hits) else None for slot in range(3))
        winners = [row for row, count in zip(aligned, support) if count == max(support)]
        ids = [{ident for row in winners for col, ident, _ in row if col == slot} for slot in range(3)]
        return tuple((next(iter(options)) if len(options) == 1 else "") if options else None for options in ids)

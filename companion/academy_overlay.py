"""Read the Academy desktop pin from the selected capture’s top band."""

import subprocess

from PIL import Image, ImageChops

from .hud import Tesseract, Word
from .live_data import Catalog, Comp
from .ocr_names import glyph_key, normalize_name, one_edit, single_glyph_change, variant_base

NOT_VISIBLE = "Academy overlay not visible — capture the monitor, not just the game window."


def match_comp(title: str, confidence: float, catalog: Catalog) -> Comp | None:
    key = normalize_name(title)
    if not key or confidence < .70:
        return None
    folded = glyph_key(key)
    titles = [(normalize_name(comp.name), comp) for comp in catalog.comps]
    possible = [(name, comp) for name, comp in titles if glyph_key(name) == folded]
    if len(possible) != 1:
        return None
    name, comp = possible[0]
    if any(other_name != name and other_name.startswith(name) and variant_base(other.name) == name
           for other_name, other in titles):
        return None
    if name == key:
        return comp
    # Apply the augment reader's single-glyph rule and abstain when another
    # title is also close. Generic spelling edits cannot earn a match.
    if confidence < .78 or len(key) < 7 or not single_glyph_change(name, key):
        return None
    if any(other.id != comp.id and one_edit(key, title) for title, other in titles):
        return None
    return comp


def same_line(a: Word, b: Word) -> bool:
    return abs(a.y + a.height / 2 - b.y - b.height / 2) < max(a.height, b.height) * .55


class AcademyOverlayReader:
    def __init__(self, ocr: Tesseract) -> None:
        self.ocr = ocr
        self.last_attempt: dict = {}
        self._previous: tuple[tuple[int, int], bytes] | None = None
        self._size: tuple[int, int] | None = None
        self._pinned_region: tuple[int, int, int, int] | None = None
        self._pinned_pixels: bytes | None = None
        self._words: list[Word] = []
        self._markers: list[tuple[Word, Word]] = []

    def read(self, frame: Image.Image, catalog: Catalog | None) -> Comp | None:
        width, height = frame.size
        region = (0, 0, width, max(1, round(height * .10)))
        band = frame.crop(region)
        red, green, blue = band.convert("RGB").split()
        foreground = ImageChops.darker(ImageChops.darker(red, green), blue)
        mask = foreground.point([0] * 155 + [255] * 101)
        attempt = {"region": list(region), "visible": False, "reason": NOT_VISIBLE, "ocrRan": False}
        self.last_attempt = attempt
        same_pin = (self._size == frame.size and self._pinned_region is not None
                    and mask.crop(self._pinned_region).tobytes() == self._pinned_pixels)
        if not same_pin:
            self._pinned_region = self._pinned_pixels = None
            pixels = mask.size, mask.tobytes()
            if pixels != self._previous:
                attempt["ocrRan"] = True
                try:
                    self._words = sorted(self.ocr.words(foreground, (0, 0, *mask.size), psm=11, threshold=155,
                                                        upscale=1 if height >= 1200 else 2), key=lambda word: word.x)
                    self._markers = self.find_markers(foreground)
                except (OSError, subprocess.SubprocessError, ValueError):
                    attempt["reason"] = "Academy overlay OCR unavailable."
                    return None
                self._previous = pixels
        self._size = frame.size

        if not self._markers:
            return None
        words = self._words
        matches = {}
        attempt.update(visible=True, reason="Academy comp name unread.")
        for button, end in self._markers:
            line = [word for word in words if word.x + word.width + height * .004 < button.x and same_line(word, button)]
            title_words = []
            for word in reversed(line):
                if title_words and title_words[-1].x - word.x - word.width > max(word.height, title_words[-1].height) * 1.4:
                    break
                if button.x - word.x > height * .72:
                    break
                title_words.append(word)
            if not title_words:
                continue
            title = " ".join(word.text for word in reversed(title_words))
            confidence = min(word.confidence for word in title_words)
            attempt.update(title=title, confidence=round(confidence, 3))
            if catalog and (comp := match_comp(title, confidence, catalog)):
                matches[comp.id] = comp, title_words, end

        if catalog is None:
            attempt["reason"] = "Academy overlay visible, but the live comp catalog is unavailable."
        elif len(matches) == 1:
            comp, title, end = next(iter(matches.values()))
            # Ignore changes elsewhere in the game when the recognized row
            # is still present with identical text pixels.
            self._pinned_region = (max(0, round(title[-1].x) - 8), max(0, round(min(w.y for w in [*title, end])) - 8),
                                   min(width, round(end.x + end.width) + 8),
                                   min(mask.height, round(max(w.y + w.height for w in [*title, end])) + 8))
            self._pinned_pixels = mask.crop(self._pinned_region).tobytes()
            attempt.update(comp=comp.name, reason="Academy comp name matched the live catalog.")
            return comp
        elif attempt.get("title"):
            attempt["reason"] = "No unique live comp match for the Academy overlay name."
        return None

    def find_markers(self, foreground: Image.Image) -> list[tuple[Word, Word]]:
        markers = []
        for index, word in enumerate(self._words):
            label = normalize_name(word.text)
            if label == "allcomps":
                end = word
            elif label == "all":
                end = next((other for other in self._words[index + 1:]
                            if normalize_name(other.text) == "comps" and same_line(other, word)
                            and 0 <= other.x - word.x - word.width <= word.height), None)
                if end is None:
                    continue
            else:
                continue
            if min(word.confidence, end.confidence) < .70:
                # Sparse OCR locates the button. A tight line read can verify
                # it when the smaller letters have a low sparse-pass score.
                bounds = (max(0, round(word.x) - 8), max(0, round(min(word.y, end.y)) - 6),
                          min(foreground.width, round(end.x + end.width) + 8),
                          min(foreground.height, round(max(word.y + word.height, end.y + end.height)) + 6))
                label_words = self.ocr.words(foreground, bounds, psm=7)
                if (not label_words or min(token.confidence for token in label_words) < .70
                        or normalize_name(" ".join(token.text for token in label_words)) != "allcomps"):
                    continue
            markers.append((word, end))
        return markers

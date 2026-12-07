"""Read the Academy desktop pin from the top-left of the selected capture."""

import subprocess

from PIL import Image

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
        self._words: list[Word] = []

    def read(self, frame: Image.Image, catalog: Catalog | None) -> Comp | None:
        # Use the capture edge rather than the centered ultrawide HUD viewport.
        width, height = frame.size
        region = (0, 0, min(width, max(1, round(height * .69))), max(1, round(height * .040)))
        crop = frame.crop(region)
        pixels = crop.size, crop.tobytes()
        attempt = {"region": list(region), "visible": False, "reason": NOT_VISIBLE}
        self.last_attempt = attempt
        if pixels != self._previous:
            try:
                words = self.ocr.words(crop, (0, 0, *crop.size), psm=7, threshold=155, white_text=True)
            except (OSError, subprocess.SubprocessError, ValueError):
                attempt["reason"] = "Academy overlay OCR unavailable."
                return None
            self._previous = pixels
            self._words = sorted(words, key=lambda word: word.x)
        words = self._words
        markers = []
        for index, word in enumerate(words):
            if word.confidence < .75 or word.x < height * .20:
                continue
            label = normalize_name(word.text)
            if label == "allcomps":
                markers.append(word)
            elif label == "all":
                if any(normalize_name(other.text) == "comps" and other.confidence >= .75
                       and same_line(other, word) and 0 <= other.x - word.x - word.width <= word.height
                       for other in words[index + 1:]):
                    markers.append(word)
        if len(markers) != 1:
            return None

        button = markers[0]
        title_words = [word for word in words if 0 < word.x and word.x + word.width + height * .009 < button.x
                       and same_line(word, button)]
        title = " ".join(word.text for word in title_words)
        confidence = min((word.confidence for word in title_words), default=0.0)
        attempt.update(visible=True, title=title, confidence=round(confidence, 3), reason="Academy comp name unread.")
        if not title:
            return None
        if catalog is None:
            attempt["reason"] = "Academy overlay visible, but the live comp catalog is unavailable."
            return None
        comp = match_comp(title, confidence, catalog)
        if comp:
            attempt.update(comp=comp.name, reason="Academy comp name matched the live catalog.")
        else:
            attempt["reason"] = "No unique live comp match for the Academy overlay name."
        return comp

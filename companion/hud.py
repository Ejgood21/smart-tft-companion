"""Read only the ranked TFT HUD's four fields from a user-selected window."""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from hashlib import blake2b
from io import BytesIO, StringIO
import csv
from itertools import groupby
from math import cos, sin, tau
import os
from pathlib import Path
import re
import shutil
import subprocess
from threading import Lock

import numpy as np

from PIL import Image, ImageChops, ImageOps

from .state import FIELDS, HUD_FIELDS, Field, Reading

ROOT = Path(__file__).parent.parent
REFERENCE_SIZE = (1920, 1080)
MIN_CONFIDENCE = 0.72
GOLD_AGREEMENT_FLOOR = 0.40
GOLD_AGREEMENT_BEST_MIN = 0.60
DIGITS = "0123456789"
LEVEL_LABEL = re.compile(r"(?:lv[l1i]?|level)\.?\s*([0-9?]{0,2})", re.IGNORECASE)
STAGE_LABEL = re.compile(r"[1-9]-[1-9]")
XP_LABEL = re.compile(r"([0-9]{1,3})/([1-9][0-9]{0,2})")
XP_MIN_CONFIDENCE = 0.60
UPSCALE = 3
OCR_CACHE_SIZE = 96
LAYOUT_MISSES = 2
PORTRAIT_STRIP = (1798, 130, 1920, 879)
BADGE_STRIP = (1755, 141, 1859, 866)
RING_POINTS = {
    radius: [(round(radius * cos(tau * i / 12)), round(radius * sin(tau * i / 12))) for i in range(12)]
    for radius in range(18, 49, 2)
}

type Box = tuple[int, int, int, int]
type Region = tuple[float, float, float, float]


@dataclass(frozen=True)
class Word:
    text: str
    confidence: float
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class Layout:
    name: str
    viewport: Box
    scale: float = 1.0


def centered_115(layout: Layout) -> bool:
    return layout.name == "Centered 16:9 viewport" and layout.scale == 1.15


def edge_viewports(frame: Image.Image, layout: Layout) -> tuple[Box, ...]:
    """A centered HUD crop is a text OCR model. Side panels can still use the full width."""
    x0, y0, x1, y1 = layout.viewport
    if layout.name == "Centered 16:9 viewport" and (x0 > 0 or x1 < frame.width):
        return (0, y0, frame.width, y1), layout.viewport
    return (layout.viewport,)


def layouts(frame: Image.Image) -> list[Layout]:
    width, height = frame.size
    whole = (0, 0, width, height)
    candidates = [Layout("Full frame", whole)]
    ref_width, ref_height = REFERENCE_SIZE
    # Uniform dark bars can hide the viewport inside a capture of any aspect ratio.
    content = ImageOps.grayscale(frame).point([0] * 24 + [255] * 232).getbbox()
    if content is not None:
        x0, y0, x1, y1 = content
        if (x1 - x0 >= width * 0.6 and y1 - y0 >= height * 0.6 and
                max(x0 / width, y0 / height, 1 - x1 / width, 1 - y1 / height) >= 0.03):
            candidates.insert(0, Layout("Inside dark frame edges", content))
    if abs(width / height - ref_width / ref_height) > 0.05:
        fit = min(width / ref_width, height / ref_height)
        left = round((width - ref_width * fit) / 2)
        top = round((height - ref_height * fit) / 2)
        centered = (left, top, width - left, height - top)
        if all(candidate.viewport != centered for candidate in candidates):
            candidates.append(Layout("Centered 16:9 viewport", centered))
    scales = candidates + [
        replace(candidate, scale=scale)
        for scale in (0.85, 1.15) for candidate in candidates
    ]
    if width / height >= 2.25 and candidates[0].name != "Inside dark frame edges":
        centered = next((candidate for candidate in scales if candidate.name == "Centered 16:9 viewport"
                         and candidate.scale == 1.15), None)
        if centered:
            scales.remove(centered)
            scales.insert(0, centered)
    return scales


@dataclass
class Observation:
    layout: Layout
    attempts: dict[Field, list[dict]]
    readings: dict[Field, Reading]
    missing_anchors: list[Field]
    visible_stage: str | None
    xp: Reading = Reading()
    xp_reason: str | None = None
    level_anchor: Word | None = None
    text_layout: Layout | None = None


class HudView:
    # These fixed points are where the HUD groups are attached to the viewport.
    anchors = {"stage": (960, 0), "level": (960, 1080), "xp": (960, 1080), "gold": (960, 1080), "hp": (1920, 0)}

    def __init__(self, frame: Image.Image, layout: Layout, ocr: "Tesseract", *, quick: bool = False) -> None:
        x0, y0, x1, y1 = layout.viewport
        resampling = Image.Resampling.BILINEAR
        if (x1 - x0) * 2 < REFERENCE_SIZE[0] or (y1 - y0) * 2 < REFERENCE_SIZE[1]:
            # Keep thin strokes when either axis needs more than 2× enlargement.
            resampling = Image.Resampling.LANCZOS
        self.im = frame.resize(REFERENCE_SIZE, resampling, box=layout.viewport)
        self.frame = frame
        self.layout = layout
        self.ocr = ocr
        self.quick = quick
        self.attempts: dict[Field, list[dict]] = {field: [] for field in HUD_FIELDS}

    def regions(self, field: Field, box: Box, right_edge: int | None = None) -> tuple[Image.Image, Region, Region]:
        x0, y0, x1, y1 = self.layout.viewport
        width, height = REFERENCE_SIZE
        if right_edge is not None:
            # Edge HUD elements keep their aspect ratio even when the center is letterboxed.
            unit = (y1 - y0) / height
            left, top, right, bottom = box
            source = (right_edge + (left - width) * unit, y0 + top * unit,
                      right_edge + (right - width) * unit, y0 + bottom * unit)
            return self.frame, source, source
        left, top, right, bottom = box
        ax, ay = self.anchors[field]
        scale = self.layout.scale
        region = (ax + (left - ax) * scale, ay + (top - ay) * scale,
                  ax + (right - ax) * scale, ay + (bottom - ay) * scale)
        source = (x0 + region[0] * (x1 - x0) / width, y0 + region[1] * (y1 - y0) / height,
                  x0 + region[2] * (x1 - x0) / width, y0 + region[3] * (y1 - y0) / height)
        return self.im, region, source

    def pixels(self, field: Field, box: Box, right_edge: int | None = None) -> Image.Image:
        im, region, _ = self.regions(field, box, right_edge)
        left, top, right, bottom = box
        return im.resize((right - left, bottom - top), Image.Resampling.BILINEAR, box=region)

    def words(self, field: Field, box: Box, psm: int = 11, chars: str | None = None,
              threshold: int | None = None, *, right_edge: int | None = None, white_text: bool = False,
              native_pixels: bool = False, centered_scale: float | None = None) -> list[Word]:
        left, top, right, bottom = box
        im, region, source = self.regions(field, box, right_edge)
        x0, y0, x1, y1 = self.layout.viewport
        if centered_scale is not None:
            # The round bar keeps its width relative to the screen center on ultrawide.
            width, height = REFERENCE_SIZE
            vertical = (y1 - y0) / height * centered_scale
            horizontal = min((x1 - x0) / width * centered_scale, vertical)
            cx = (x0 + x1) / 2
            source = (cx + (left - width / 2) * horizontal, y0 + top * vertical,
                      cx + (right - width / 2) * horizontal, y0 + bottom * vertical)
            native_pixels = True
        frame_box = tuple(round(pos) for pos in source)
        attempt = {"region": list(frame_box), "psm": psm, "threshold": threshold, "words": []}
        if centered_scale is not None:
            attempt["position"] = f"Centered round label ({centered_scale:.0%})"
        if chars is not None:
            attempt["charWhitelist"] = chars
        if white_text:
            attempt["preprocessing"] = "white text"
        self.attempts[field].append(attempt)
        if right_edge is not None:
            x0, x1 = 0, self.frame.width
        if source[0] < x0 or source[1] < y0 or source[2] > x1 or source[3] > y1:
            attempt["error"] = "Region extends outside the viewport"
            return []
        if native_pixels and (frame_box[0] >= frame_box[2] or frame_box[1] >= frame_box[3]):
            attempt["error"] = "Region is smaller than a captured pixel"
            return []
        try:
            if native_pixels:
                sx = (right - left) / (frame_box[2] - frame_box[0])
                sy = (bottom - top) / (frame_box[3] - frame_box[1])
                words = [Word(word.text, word.confidence, left + (word.x - frame_box[0]) * sx,
                              top + (word.y - frame_box[1]) * sy, word.width * sx, word.height * sy)
                         for word in self.ocr.words(self.frame, frame_box, psm, chars, threshold, white_text)]
            elif not right_edge and self.layout.scale == 1:
                words = self.ocr.words(im, box, psm, chars, threshold, white_text)
            else:
                # Restore canonical crop size so glyph and anchor checks still use reference pixels.
                resample = Image.Resampling.BICUBIC if right_edge else Image.Resampling.BILINEAR
                crop = im.resize((right - left, bottom - top), resample, box=region)
                words = [Word(word.text, word.confidence, word.x + left, word.y + top, word.width, word.height)
                         for word in self.ocr.words(crop, (0, 0, crop.width, crop.height),
                                                    psm, chars, threshold, white_text)]
        except subprocess.TimeoutExpired:
            attempt["error"] = "OCR timed out"
            return []
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            attempt["error"] = f"OCR failed ({type(error).__name__})"
            return []
        attempt["words"] = [{"text": word.text[:80], "confidence": round(word.confidence, 3)}
                            for word in words[:24]]
        return words


class Tesseract:
    def __init__(self) -> None:
        packaged = ROOT / "ocr" / "tesseract.exe"
        if not packaged.is_file():
            packaged = ROOT / "build" / "ocr" / "tesseract.exe"
        executable = str(packaged) if packaged.is_file() else shutil.which("tesseract")
        if executable is None:
            raise OSError("Tesseract is unavailable")
        self.command = [executable, "stdin", "stdout", "-l", "eng"]
        if packaged.is_file():
            self.command += ["--tessdata-dir", str(packaged.parent / "tessdata")]
        self._cache: OrderedDict[tuple, tuple[Word, ...]] = OrderedDict()
        self._cache_lock = Lock()
        self._environment = {**os.environ, "OMP_THREAD_LIMIT": "1"}

    def words(self, im: Image.Image, box: Box, psm: int = 11, chars: str | None = None,
              threshold: int | None = None, white_text: bool = False, *, upscale: int = UPSCALE) -> list[Word]:
        crop = im.crop(box)
        if white_text:
            # Bright digits have signal in all three channels. The gold rim has less blue.
            red, green, blue = crop.convert("RGB").split()
            crop = ImageChops.darker(ImageChops.darker(red, green), blue)
        else:
            crop = ImageOps.grayscale(crop)
        if threshold is None:
            crop = ImageOps.invert(ImageOps.autocontrast(crop, cutoff=1))
        else:
            crop = crop.point([0 if intensity >= threshold else 255 for intensity in range(256)])
        key = (crop.size, psm, chars, upscale, blake2b(crop.tobytes(), digest_size=16).digest())
        with self._cache_lock:
            words = self._cache.get(key)
            if words is not None:
                self._cache.move_to_end(key)
        if words is None:
            words = self.recognize(crop, psm, chars, upscale)
            with self._cache_lock:
                self._cache[key] = words
                self._cache.move_to_end(key)
                if len(self._cache) > OCR_CACHE_SIZE:
                    self._cache.popitem(last=False)
        # Cached coordinates are relative to the exact preprocessed pixels.
        return [replace(word, x=word.x + box[0], y=word.y + box[1]) for word in words]

    def recognize(self, crop: Image.Image, psm: int, chars: str | None, upscale: int) -> tuple[Word, ...]:
        if upscale > 1:
            crop = crop.resize((crop.width * upscale, crop.height * upscale), Image.Resampling.BICUBIC)
        crop = ImageOps.expand(crop, border=12, fill="white")
        buffer = BytesIO()
        crop.save(buffer, format="PNG")
        command = self.command + ["--psm", str(psm), "-c", "tessedit_create_tsv=1"]
        if chars is not None:
            command += ["-c", f"tessedit_char_whitelist={chars}"]
        output = subprocess.run(
            command, input=buffer.getvalue(), capture_output=True, timeout=1.4, check=True,
            env=self._environment,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        rows = csv.DictReader(StringIO(output.stdout.decode("utf-8", "replace")), delimiter="\t")
        if rows.fieldnames is None or not {"level", "conf", "text", "left", "top", "width", "height"}.issubset(rows.fieldnames):
            raise ValueError("Tesseract did not return TSV results")
        result = []
        for row in rows:
            if row["level"] != "5" or not row["text"].strip():
                continue
            result.append(Word(
                row["text"].strip(), max(0.0, min(1.0, float(row["conf"]) / 100)),
                (int(row["left"]) - 12) / upscale,
                (int(row["top"]) - 12) / upscale,
                int(row["width"]) / upscale, int(row["height"]) / upscale,
            ))
        return tuple(result)


def unique(candidates: list[Reading]) -> Reading:
    valid = {reading.value for reading in candidates if reading.confidence >= MIN_CONFIDENCE}
    if len(valid) == 1:
        return max((r for r in candidates if r.value in valid), key=lambda r: r.confidence)
    return Reading(confidence=max((r.confidence for r in candidates), default=0.0))


def highlighted_portrait(strip: Image.Image) -> tuple[tuple[int, int, int] | None, bool]:
    """Locate a unique large gold portrait rim and distinguish ambiguous rows."""
    r, g, b = np.asarray(strip.convert("RGB"), dtype=np.int16).transpose(2, 0, 1)
    gold = (r >= 170) & (g >= 132) & (r - g >= -6) & (r - g <= 91) & (g - b >= 45)
    height, width = gold.shape
    flat = gold.ravel()
    matches = []
    for radius in range(26, 49, 2):
        xs = np.arange(max(radius, 48), min(width - radius, 94), 2)
        ys = np.arange(radius, height - radius, 2)
        centers = (ys[:, None] * width + xs).ravel()
        centers = centers[flat[centers + radius] & flat[centers + radius * width]]
        offsets = np.asarray([dy * width + dx for dx, dy in RING_POINTS[radius]])
        inner = np.asarray([dy * width + dx for dx, dy in RING_POINTS[radius - 8]])
        scores = flat[centers[:, None] + offsets].sum(axis=1)
        valid = (scores >= 10) & (flat[centers[:, None] + inner].sum(axis=1) <= scores - 3)
        matches.extend((int(score), int(index % width), int(index // width), radius)
                       for index, score in zip(centers[valid], scores[valid]))
    if not matches:
        return None, False
    _, x, y, radius = max(matches)
    if any(abs(y - other_y) > 35 for _, _, other_y, _ in matches):
        return None, True
    return (x + PORTRAIT_STRIP[0], y + PORTRAIT_STRIP[1], radius), False


def larger_hp_badge(strip: Image.Image) -> Box | None:
    """Find a single taller, left-aligned badge in a roster without a colored rim."""
    mask = ImageOps.grayscale(strip).point([0] * 195 + [255] * 61)
    row_ink = mask.resize((1, mask.height), Image.Resampling.BOX).get_flattened_data()
    badges = []
    for present, group in groupby(enumerate(row_ink), key=lambda row: row[1] != 0):
        rows = list(group)
        if not present or not 16 <= len(rows) <= 35:
            continue
        top, bottom = rows[0][0], rows[-1][0] + 1
        left, _, right, _ = mask.crop((0, top, mask.width, bottom)).getbbox()
        if left <= 66 and 8 <= right - left <= 70:
            x, y = BADGE_STRIP[:2]
            badges.append((x + left - 5, y + top - 5, x + right + 5, y + bottom + 5))
    return badges[0] if len(badges) == 1 else None


class HudReader:
    def __init__(self) -> None:
        self.ocr = Tesseract()
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.frame_size = None
        self.candidates: list[Layout] = []
        self.candidate_index = 0
        self.previous_layout: Layout | None = None
        self.layout_misses = 0
        self.stage_profiles: dict[Layout, tuple] = {}
        self.level_profiles: dict[Layout, tuple] = {}

    def close(self) -> None:
        self.pool.shutdown(cancel_futures=True)

    def read(self, frame: Image.Image) -> dict[Field, Reading]:
        return self.observe(frame).readings

    def observe(self, frame: Image.Image) -> Observation:
        if self.frame_size != frame.size:
            self.frame_size = frame.size
            self.previous_layout = None
            self.candidates = layouts(frame)
            self.candidate_index = self.layout_misses = 0
            self.stage_profiles.clear()
            self.level_profiles.clear()
        use_known = self.previous_layout is not None and self.layout_misses < LAYOUT_MISSES
        if not self.candidates or self.previous_layout is not None and not use_known:
            # Recheck frame edges only during recovery. A captured window can
            # gain padding while its outer resolution stays constant.
            self.candidates = layouts(frame)
            self.candidate_index %= len(self.candidates)
        layout = self.previous_layout if use_known else self.candidates[self.candidate_index]
        if not use_known and layout == self.previous_layout:
            self.candidate_index = (self.candidate_index + 1) % len(self.candidates)
            layout = self.candidates[self.candidate_index]
        view = HudView(frame, layout, self.ocr, quick=use_known)
        stage_job = self.pool.submit(self.read_stage, view)
        hp_job = self.pool.submit(self.read_hp, view)
        level, anchor, wide_level = self.read_level(view)
        xp_job = self.pool.submit(self.read_xp, view, anchor) if anchor is not None else None
        gold = self.read_gold(view, anchor) if anchor is not None else Reading()
        stage, hp = stage_job.result(), hp_job.result()
        xp = xp_job.result() if xp_job else Reading()
        missing = [field for field, reading in (("stage", stage), ("level", level)) if reading.value is None]
        # On the centered 115% profile the round and scoped level badge
        # establish the layout even when the separate gold crop is unreadable.
        trusted = not missing and (use_known or centered_115(layout) or not wide_level or gold.value is not None)
        if trusted:
            self.previous_layout = layout
            self.layout_misses = 0
        elif use_known:
            self.layout_misses += 1
        else:
            self.candidate_index = (self.candidate_index + 1) % len(self.candidates)
            self.layout_misses = 0
            if (self.previous_layout is None and layout == self.candidates[0] and layout.scale == 1.15
                    and stage.value is not None and self.candidates[1].name == "Full frame"):
                # Some captures stretch the entire HUD. Try its full-width
                # profile in the same first pass when the round is readable.
                fallback = self.observe(frame)
                for field, attempts in view.attempts.items():
                    for attempt in attempts:
                        position = attempt.get("position")
                        attempt["position"] = f"115% layout probe · {position}" if position else "115% layout probe"
                    fallback.attempts[field][:0] = attempts
                return fallback

        result = {"gold": gold, "hp": hp, "level": level, "stage": stage}
        if not trusted and not use_known:
            # A probe may have found incidental text. It cannot replace a
            # verified crop or move the board and bench to a different layout.
            result = {field: Reading(confidence=result[field].confidence) for field in FIELDS}
        xp_reason = ("Level label not found" if anchor is None
                     else "No accepted XP ratio" if xp.value is None else "XP ratio accepted")
        effective = self.previous_layout or layout
        return Observation(effective, view.attempts, result, missing, stage.value, xp, xp_reason,
                           anchor if effective == layout else None, layout)

    def read_stage(self, view: HudView) -> Reading:
        scales = dict.fromkeys((view.layout.scale, 1.0))
        isolated = [((765, 4, 810, 32), 7, threshold, scale) for scale in scales for threshold in (None, 166)]
        profiles = [*isolated, ((747, 2, 837, 36), 11, 178, None),
                    ((762, 5, 832, 37), 7, None, None), ((710, 0, 875, 57), 11, None, None)]
        preferred = self.stage_profiles.get(view.layout)
        if preferred in profiles:
            profiles.remove(preferred)
            profiles.insert(0, preferred)
        if view.quick and preferred:
            profiles = profiles[:3]
        for box, psm, threshold, centered_scale in profiles:
            words = view.words("stage", box, psm, DIGITS + "-", threshold, centered_scale=centered_scale)
            reading = unique([
                Reading(word.text, word.confidence)
                for word in words if STAGE_LABEL.fullmatch(word.text) and 9 <= word.height <= 32
            ])
            if reading.value is not None:
                self.stage_profiles[view.layout] = box, psm, threshold, centered_scale
                return reading
        return reading

    def read_level(self, view: HudView) -> tuple[Reading, Word | None, bool]:
        reading = Reading()
        profiles = [((240, 863, 538, 916), 7, 172, False, False),
                    ((240, 872, 538, 908), 7, None, False, False),
                    ((206, 830, 575, 945), 11, None, True, False)]
        if centered_115(view.layout):
            # The enlarged level line sits below the usual tight crop.
            # Isolate it above Buy XP and left of the XP ratio at native scale.
            badge = (325, 887, 508, 938)
            profiles[:0] = [(badge, 7, None, False, True), (badge, 11, 155, False, True)]
        preferred = self.level_profiles.get(view.layout)
        if preferred in profiles:
            profiles.remove(preferred)
            profiles.insert(0, preferred)
        for box, psm, threshold, wide, native in profiles:
            labels = []
            for word in view.words("level", box, psm=psm, threshold=threshold, native_pixels=native):
                match = LEVEL_LABEL.fullmatch(word.text.rstrip(".,:"))
                if match is not None and (word.confidence >= 0.50 or native) and 10 <= word.height <= 32:
                    labels.append((word, match[1]))
            if len(labels) != 1:
                continue
            anchor, suffix = labels[0]
            edge = round(anchor.x + anchor.width)
            if suffix:
                # OCR sometimes joins the digits to the label. Use the right end of that word.
                left = round(edge - anchor.height * (0.60 * len(suffix) + 0.18)) - 3
                right = edge + 4
            else:
                left, right = edge, edge + 55
            digits_box = (left, round(anchor.y) - 6, right, round(anchor.y + anchor.height) + 7)
            if anchor.confidence < 0.50:
                # A combined "Lvl. 3" line can have low confidence even when its
                # glyphs are legible. Use it only to locate two independent crops.
                prefix = (round(anchor.x) - 4, digits_box[1], left + 2, digits_box[3])
                words = view.words("level", prefix, psm=11, threshold=threshold, native_pixels=True)
                labels = [word for word in words if word.confidence >= 0.50 and 10 <= word.height <= 32
                          and (match := LEVEL_LABEL.fullmatch(word.text.rstrip(".,:"))) and not match[1]]
                if len(labels) != 1:
                    continue
                anchor = labels[0]
                left = round(anchor.x + anchor.width)
                digits_box = (left, round(anchor.y) - 6, left + 55, round(anchor.y + anchor.height) + 7)
            reading = unique([
                Reading(int(word.text), word.confidence)
                for word in view.words("level", digits_box, psm=7, chars=DIGITS, threshold=threshold,
                                       native_pixels=native)
                if word.text in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11")
                and 9 <= word.height <= 32
            ])
            if reading.value is not None:
                self.level_profiles[view.layout] = box, psm, threshold, wide, native
                return reading, anchor, wide
        return reading, None, True

    def read_gold(self, view: HudView, anchor: Word) -> Reading:
        # Gold and the level label move together with the bottom bar.
        center_y = round(anchor.y + anchor.height / 2)
        x0, y0, x1, y1 = view.layout.viewport
        if (x1 - x0) / (y1 - y0) > 1.9 or (
            view.layout.name == "Centered 16:9 viewport" and view.frame.width / view.frame.height > 1.9
        ):
            return self.read_ultrawide_gold(view, center_y)
        start = round(anchor.x + 656)
        box = (start, center_y - 16, start + 99, center_y + 17)
        tight = (start + 17, center_y - 15, start + 86, center_y + 16)
        for region, threshold in ((box, 175), (tight, 165), (tight, None)):
            words = view.words("gold", region, psm=7, chars=DIGITS, threshold=threshold)
            reading = unique([
                Reading(int(word.text), word.confidence)
                for word in words if word.text.isascii() and word.text.isdigit() and
                len(word.text) <= 3 and 9 <= word.height <= 31 and
                anchor.x + 670 <= word.x and word.x + word.width < box[2]
            ])
            if reading.value is not None:
                return reading
        return reading

    def read_xp(self, view: HudView, anchor: Word) -> Reading:
        x0, y0, x1, y1 = view.layout.viewport
        ratio = (y1 - y0) * REFERENCE_SIZE[0] / ((x1 - x0) * REFERENCE_SIZE[1])
        left, right = (round(anchor.x + delta * ratio / view.layout.scale) for delta in (79, 181))
        tight_left, tight_right = (round(anchor.x + delta * ratio / view.layout.scale) for delta in (94, 164))
        center = round(anchor.y + anchor.height / 2)
        for box, threshold in (((left, center - 12, right, center + 18), None),
                               ((tight_left, center - 10, tight_right, center + 15), 112)):
            words = sorted(view.words("xp", box, psm=7, chars=DIGITS + "/", threshold=threshold,
                                      white_text=threshold is not None, native_pixels=True), key=lambda word: word.x)
            if not words or not all(7 <= word.height <= 29 and word.confidence >= XP_MIN_CONFIDENCE for word in words):
                continue
            if sum(bool(XP_LABEL.fullmatch(word.text)) for word in words) > 1:
                return Reading()
            if any(abs(a.y + a.height / 2 - b.y - b.height / 2) > 5 or b.x - a.x - a.width > 16
                   for a, b in zip(words, words[1:])):
                continue
            text = "".join(word.text for word in words)
            parts = XP_LABEL.fullmatch(text)
            if parts and int(parts[1]) < int(parts[2]):
                return Reading(text, min(word.confidence for word in words))
        return Reading()

    def buy_xp_visible(self, frame: Image.Image, observation: Observation) -> bool:
        anchor = observation.level_anchor
        if anchor is None:
            return False
        view = HudView(frame, observation.layout, self.ocr)
        x0, y0, x1, y1 = observation.layout.viewport
        ratio = (y1 - y0) * REFERENCE_SIZE[0] / ((x1 - x0) * REFERENCE_SIZE[1])
        center = round(anchor.y + anchor.height / 2)
        left, right = (round(anchor.x + delta * ratio / observation.layout.scale) for delta in (-8, 113))
        box = (left, center + 25, right, center + 77)
        words = view.words("level", box, psm=7, threshold=135, white_text=True, native_pixels=True)
        observation.attempts["homeShop"] = view.attempts["level"]
        label = re.sub(r"[^a-z]", "", "".join(word.text for word in words).casefold())
        return label == "buyxp" and min(word.confidence for word in words) >= .70

    def item_scan_shop_visible(self, viewport: Image.Image) -> bool:
        """Identify the local shop controls on a height-normalized arena frame."""
        try:
            words = self.ocr.words(viewport, (212, 904, 510, 1040), psm=11, threshold=145, white_text=True)
        except (OSError, ValueError, subprocess.SubprocessError):
            return False
        nearby = sorted((w for w in words if w.confidence >= .66 and 9 <= w.height <= 30), key=lambda w: w.x)
        for word in nearby:
            label = re.sub(r"[^a-z]", "", word.text.casefold())
            if label in ("buyxp", "reroll", "refresh"):
                return True
            if label == "buy" and any(other.text.casefold() == "xp" and abs(other.y - word.y) <= 6
                                      and 0 <= other.x - word.x - word.width <= 20 for other in nearby):
                return True
        return False

    def read_ultrawide_gold(self, view: HudView, center_y: int) -> Reading:
        # Horizontal HUD gaps do not stretch with an ultrawide viewport. Use the screen
        # center for the gold badge and the level label only for its height.
        x0, y0, x1, y1 = view.layout.viewport
        ref_width, ref_height = REFERENCE_SIZE
        aspect_correction = (y1 - y0) / ref_height * ref_width / (x1 - x0)
        left, right = (round(ref_width / 2 + offset * aspect_correction) for offset in (16, 108))
        box = (left, center_y - 20, right, center_y + 21)

        def read_crop(region: Box, threshold: int | None) -> list[Reading]:
            words = view.words("gold", region, 7, DIGITS, threshold, white_text=True, native_pixels=True)
            return [
                Reading(int(word.text), word.confidence)
                for word in words if word.text.isascii() and word.text.isdigit() and len(word.text) <= 3
                and 9 <= word.height <= 31 and region[0] + 2 <= word.x and word.x + word.width <= region[2] - 2
            ]

        threshold_reads = []
        for threshold in (158, 180):
            candidates = read_crop(box, threshold)
            reading = unique(candidates)
            if reading.value is not None:
                return reading
            if len(candidates) == 1 and candidates[0].confidence >= GOLD_AGREEMENT_FLOOR:
                threshold_reads.append(candidates[0])

        # The same clean digits through both brightness thresholds may still
        # be useful below the single-read bar. Frame confirmation still applies.
        if len(threshold_reads) == 2 and threshold_reads[0].value == threshold_reads[1].value:
            strongest = max(threshold_reads, key=lambda candidate: candidate.confidence)
            if strongest.confidence >= GOLD_AGREEMENT_BEST_MIN:
                return strongest

        if centered_115(view.layout):
            # When both thresholds lose detail, keep the grayscale edges of the
            # digits and retry inside the center badge, away from the streak.
            tight = (left + 17, center_y - 15, right - 14, center_y + 17)
            for region in (box, tight):
                retry = unique(read_crop(region, None))
                if retry.value is not None and all(r.value == retry.value for r in threshold_reads):
                    return retry
        return reading

    def read_hp(self, view: HudView) -> Reading:
        x0, y0, x1, y1 = view.layout.viewport
        for _, _, right_edge, _ in edge_viewports(view.frame, view.layout):
            portrait, ambiguous = highlighted_portrait(view.pixels("hp", PORTRAIT_STRIP, right_edge))
            if portrait is not None:
                break
            _, _, region = view.regions("hp", PORTRAIT_STRIP, right_edge)
            view.attempts["hp"].append({
                "region": [round(pos) for pos in region], "words": [], "preprocessing": "portrait search",
                "error": "Multiple highlighted rows" if ambiguous else "No unique local-player row",
            })
            if ambiguous:
                return Reading()
        badge = None
        if portrait is None and view.layout.name != "Centered 16:9 viewport" and (x1 - x0) / (y1 - y0) < 1.9:
            badge = larger_hp_badge(view.pixels("hp", BADGE_STRIP))
        if portrait is None and badge is None:
            return Reading()
        if portrait is None:
            crops = ((badge, 165, False), (badge, None, False))
        else:
            x, y, radius = portrait
            edge = x - radius
            # The HP badge is immediately to the left of the highlighted portrait.
            tight = (edge - 68, y - 18, edge - 1, y + 21)
            wide = (edge - 79, y - 23, edge + 4, y + 24)
            crops = ((tight, 198, True), (tight, 155, True), (wide, 194, False))
        readings = []
        for box, threshold, white_text in crops:
            if portrait is not None and not white_text and any(r.confidence >= MIN_CONFIDENCE for r in readings):
                break
            for word in view.words("hp", box, psm=7, chars=DIGITS, threshold=threshold,
                                   right_edge=right_edge if portrait is not None else None, white_text=white_text):
                if (word.text.isascii() and word.text.isdigit() and len(word.text) <= 3
                        and int(word.text) <= 150 and 9 <= word.height <= 35):
                    readings.append(Reading(int(word.text), word.confidence))
        return unique(readings)

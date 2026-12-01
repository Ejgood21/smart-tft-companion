"""Read only the ranked TFT HUD's four fields from a user-selected window."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from io import BytesIO, StringIO
import csv
import os
from pathlib import Path
import re
import shutil
import subprocess

from PIL import Image, ImageOps

from .state import FIELDS, Field, Reading

ROOT = Path(__file__).parent.parent
REFERENCE_SIZE = (1920, 1080)
MIN_CONFIDENCE = 0.72
LEVEL_LABEL = re.compile(r"(?:lv[l1i]?|level)\.?\s*(1[01]|[1-9])?", re.IGNORECASE)
STAGE_LABEL = re.compile(r"[1-9][\-–][1-9]")
UPSCALE = 3

type Box = tuple[int, int, int, int]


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
    return candidates + [
        Layout(candidate.name, candidate.viewport, scale)
        for scale in (0.85, 1.15) for candidate in candidates
    ]


@dataclass
class Observation:
    layout: Layout
    attempts: dict[Field, list[dict]]
    readings: dict[Field, Reading]
    missing_anchors: list[Field]


class HudView:
    # These fixed points are where the HUD groups are attached to the viewport.
    anchors = {"stage": (960, 0), "level": (960, 1080), "gold": (960, 1080), "hp": (1920, 0)}

    def __init__(self, frame: Image.Image, layout: Layout, ocr: "Tesseract") -> None:
        x0, y0, x1, y1 = layout.viewport
        resampling = Image.Resampling.BILINEAR
        if (x1 - x0) * 2 < REFERENCE_SIZE[0] or (y1 - y0) * 2 < REFERENCE_SIZE[1]:
            # Keep thin strokes when either axis needs more than 2× enlargement.
            resampling = Image.Resampling.LANCZOS
        self.im = frame.resize(REFERENCE_SIZE, resampling, box=layout.viewport)
        self.layout = layout
        self.ocr = ocr
        self.attempts: dict[Field, list[dict]] = {field: [] for field in FIELDS}

    def words(self, field: Field, box: Box, psm: int = 11, chars: str | None = None,
              threshold: int | None = None) -> list[Word]:
        left, top, right, bottom = box
        ax, ay = self.anchors[field]
        scale = self.layout.scale
        region = (ax + (left - ax) * scale, ay + (top - ay) * scale,
                  ax + (right - ax) * scale, ay + (bottom - ay) * scale)
        x0, y0, x1, y1 = self.layout.viewport
        width, height = REFERENCE_SIZE
        frame_box = [round(x0 + region[0] * (x1 - x0) / width),
                     round(y0 + region[1] * (y1 - y0) / height),
                     round(x0 + region[2] * (x1 - x0) / width),
                     round(y0 + region[3] * (y1 - y0) / height)]
        attempt = {"region": frame_box, "psm": psm, "threshold": threshold, "words": []}
        self.attempts[field].append(attempt)
        if region[0] < 0 or region[1] < 0 or region[2] > width or region[3] > height:
            attempt["error"] = "Region extends outside the viewport"
            return []
        try:
            if scale == 1:
                words = self.ocr.words(self.im, box, psm, chars, threshold)
            else:
                # Restore canonical crop size so glyph and anchor checks still use reference pixels.
                crop = self.im.resize((right - left, bottom - top), Image.Resampling.BILINEAR, box=region)
                words = [Word(word.text, word.confidence, word.x + left, word.y + top, word.width, word.height)
                         for word in self.ocr.words(crop, (0, 0, crop.width, crop.height), psm, chars, threshold)]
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

    def words(self, im: Image.Image, box: Box, psm: int = 11, chars: str | None = None, threshold: int | None = None) -> list[Word]:
        crop = ImageOps.grayscale(im.crop(box))
        if threshold is None:
            crop = ImageOps.invert(ImageOps.autocontrast(crop, cutoff=1))
        else:
            crop = crop.point([0 if intensity >= threshold else 255 for intensity in range(256)])
        crop = crop.resize((crop.width * UPSCALE, crop.height * UPSCALE), Image.Resampling.BICUBIC)
        crop = ImageOps.expand(crop, border=12, fill="white")
        buffer = BytesIO()
        crop.save(buffer, format="PNG")
        command = self.command + ["--psm", str(psm), "-c", "tessedit_create_tsv=1"]
        if chars is not None:
            command += ["-c", f"tessedit_char_whitelist={chars}"]
        output = subprocess.run(
            command, input=buffer.getvalue(), capture_output=True, timeout=1.4, check=True,
            env={**os.environ, "OMP_THREAD_LIMIT": "1"},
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
                box[0] + (int(row["left"]) - 12) / UPSCALE,
                box[1] + (int(row["top"]) - 12) / UPSCALE,
                int(row["width"]) / UPSCALE, int(row["height"]) / UPSCALE,
            ))
        return result


def unique(candidates: list[Reading]) -> Reading:
    valid = {reading.value for reading in candidates if reading.confidence >= MIN_CONFIDENCE}
    if len(valid) == 1:
        return max((r for r in candidates if r.value in valid), key=lambda r: r.confidence)
    return Reading(confidence=max((r.confidence for r in candidates), default=0.0))


class HudReader:
    def __init__(self) -> None:
        self.ocr = Tesseract()
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.frame_size = None
        self.candidates: list[Layout] = []
        self.candidate_index = 0
        self.previous_layout: Layout | None = None
        self.retry_previous = True

    def close(self) -> None:
        self.pool.shutdown(cancel_futures=True)

    def read(self, frame: Image.Image) -> dict[Field, Reading]:
        return self.observe(frame).readings

    def observe(self, frame: Image.Image) -> Observation:
        if self.frame_size != frame.size:
            self.frame_size = frame.size
            self.previous_layout = None
            self.candidates.clear()
        if self.previous_layout is not None and self.retry_previous:
            layout = self.previous_layout
        else:
            if not self.candidates:
                self.candidates = [layout for layout in layouts(frame) if layout != self.previous_layout]
                self.candidate_index = 0
            layout = self.candidates[self.candidate_index]
        view = HudView(frame, layout, self.ocr)
        stage_job = self.pool.submit(self.read_stage, view)
        hp_job = self.pool.submit(self.read_hp, view)
        level, anchor, used_wide_level_crop = self.read_level(view)
        stage = stage_job.result()
        gold = self.read_gold(view, anchor) if anchor is not None else Reading()
        result = {"gold": gold, "hp": hp_job.result(), "level": level, "stage": stage}
        missing = [field for field, reading in (("stage", stage), ("level", level)) if reading.value is None]
        if missing or (used_wide_level_crop and gold.value is None):
            # Recheck working geometry between probes. The HUD can disappear during carousel.
            self.retry_previous = layout != self.previous_layout
            if self.retry_previous:
                self.candidate_index += 1
                if self.candidate_index == len(self.candidates):
                    self.candidates.clear()
        else:
            if self.previous_layout != layout:
                self.previous_layout = layout
                self.candidates.clear()
            self.retry_previous = True
        if missing:
            # Require both anchors before interpreting any result as a match.
            result = {field: Reading(confidence=result[field].confidence) for field in FIELDS}
        return Observation(layout, view.attempts, result, missing)

    def read_stage(self, view: HudView) -> Reading:
        for box, psm, threshold in (
            ((747, 2, 837, 36), 11, 178), ((762, 5, 832, 37), 7, None), ((710, 0, 875, 57), 11, None),
        ):
            words = view.words("stage", box, psm, "0123456789-", threshold)
            reading = unique([
                Reading(word.text.replace("–", "-"), word.confidence)
                for word in words if STAGE_LABEL.fullmatch(word.text) and 9 <= word.height <= 32
            ])
            if reading.value is not None:
                return reading
        return reading

    def read_level(self, view: HudView) -> tuple[Reading, Word | None, bool]:
        for box, threshold in (((240, 863, 538, 916), 172), ((240, 872, 538, 908), None)):
            words = view.words("level", box, psm=7, threshold=threshold)
            reading, anchor = self.level_from_words(words)
            if anchor is not None:
                return reading, anchor, False
        reading, anchor = self.level_from_words(view.words("level", (206, 830, 575, 945)))
        return reading, anchor, True

    @staticmethod
    def level_from_words(words: list[Word]) -> tuple[Reading, Word | None]:
        matches = []
        for word in words:
            label = LEVEL_LABEL.fullmatch(word.text.rstrip(".,:"))
            if label is None or word.confidence < 0.50 or not 10 <= word.height <= 32:
                continue
            if label[1]:
                matches.append((Reading(int(label[1]), word.confidence), word))
                continue
            right = word.x + word.width
            for candidate in words:
                if (candidate.text in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11")
                        and 0 <= candidate.x - right <= 24 and abs(candidate.y - word.y) <= 6):
                    matches.append((Reading(int(candidate.text), candidate.confidence), word))
        reading = unique([entry[0] for entry in matches])
        anchor = next((word for level, word in matches if level == reading), None)
        return reading, anchor

    def read_gold(self, view: HudView, anchor: Word) -> Reading:
        # Gold and the level label move together with the bottom bar.
        center_y = round(anchor.y + anchor.height / 2)
        start = round(anchor.x + 656)
        box = (start, center_y - 16, start + 99, center_y + 17)
        tight = (start + 17, center_y - 15, start + 86, center_y + 16)
        for region, threshold in ((box, 175), (tight, 165), (tight, None)):
            words = view.words("gold", region, psm=7, chars="0123456789", threshold=threshold)
            reading = unique([
                Reading(int(word.text), word.confidence)
                for word in words if word.text.isascii() and word.text.isdigit() and
                len(word.text) <= 3 and 9 <= word.height <= 31 and
                anchor.x + 670 <= word.x and word.x + word.width < box[2]
            ])
            if reading.value is not None:
                return reading
        return reading

    def read_hp(self, view: HudView) -> Reading:
        # The local player's number uses the larger portrait treatment and
        # its text starts left of the other numbers.
        for region, threshold in (((1755, 141, 1859, 866), None), ((1760, 141, 1836, 866), 195)):
            words = view.words("hp", region, threshold=threshold)
            candidates = sorted(
                (word for word in words if word.text.isascii() and word.text.isdigit() and
                 len(word.text) <= 3 and 9 <= word.height <= 42 and int(word.text) <= 150),
                key=lambda word: -word.height,
            )
            if not candidates or candidates[0].height < 17:
                continue
            top = candidates[0]
            if top.x > 1821 or (len(candidates) > 1 and top.height < 1.28 * candidates[1].height):
                return Reading(confidence=top.confidence)
            box = (round(top.x) - 5, round(top.y) - 5,
                   min(region[2], round(top.x + top.width) + 5), round(top.y + top.height) + 5)
            readings = []
            for mode in (None, 165):
                for word in view.words("hp", box, psm=7, chars="0123456789", threshold=mode):
                    if word.text.isascii() and word.text.isdigit() and len(word.text) <= 3 and int(word.text) <= 150:
                        readings.append(Reading(int(word.text), word.confidence))
            if threshold is not None and top.confidence >= MIN_CONFIDENCE:
                # The thresholded roster pass is especially sensitive to a missing stroke.
                # Require a focused read and withhold HP if the two passes disagree.
                if not any(reading.confidence >= MIN_CONFIDENCE for reading in readings):
                    return Reading(confidence=top.confidence)
                readings.append(Reading(int(top.text), top.confidence))
            return unique(readings)
        return Reading()

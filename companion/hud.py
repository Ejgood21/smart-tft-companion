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
        self.pool = ThreadPoolExecutor(max_workers=3)

    def close(self) -> None:
        self.pool.shutdown(cancel_futures=True)

    def read(self, frame: Image.Image) -> dict[Field, Reading]:
        ratio = frame.width / frame.height
        if frame.width < 900 or not 1.73 <= ratio <= 1.82:
            return dict.fromkeys(FIELDS, Reading())
        im = frame.resize(REFERENCE_SIZE, Image.Resampling.BILINEAR)
        stage = self.pool.submit(self.read_stage, im)
        hp = self.pool.submit(self.read_hp, im)
        level, anchor = self.read_level(im)
        gold = self.read_gold(im, anchor) if anchor is not None else Reading()
        result = {"gold": gold, "hp": hp.result(), "level": level, "stage": stage.result()}
        # Never interpret unrelated UI as a ranked match without both HUD anchors.
        if result["stage"].value is None or level.value is None:
            return {field: Reading(confidence=result[field].confidence) for field in FIELDS}
        return result

    def read_stage(self, im: Image.Image) -> Reading:
        for box, psm, threshold in (((747, 2, 837, 36), 11, 178), ((762, 5, 832, 37), 7, None)):
            words = self.ocr.words(im, box, psm, "0123456789-", threshold)
            reading = unique([
                Reading(word.text.replace("–", "-"), word.confidence)
                for word in words if STAGE_LABEL.fullmatch(word.text) and 9 <= word.height <= 32
            ])
            if reading.value is not None:
                return reading
        return reading

    def read_level(self, im: Image.Image) -> tuple[Reading, Word | None]:
        for box, threshold in (((240, 863, 538, 916), 172), ((240, 872, 538, 908), None)):
            words = self.ocr.words(im, box, psm=7, threshold=threshold)
            reading, anchor = self.level_from_words(words)
            if anchor is not None:
                return reading, anchor
        return reading, None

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

    def read_gold(self, im: Image.Image, anchor: Word) -> Reading:
        # Gold and the level label move together with the bottom bar.
        center_y = round(anchor.y + anchor.height / 2)
        start = round(anchor.x + 656)
        box = (start, center_y - 16, start + 99, center_y + 17)
        tight = (start + 17, center_y - 15, start + 86, center_y + 16)
        for region, threshold in ((box, 175), (tight, 165)):
            words = self.ocr.words(im, region, psm=7, chars="0123456789", threshold=threshold)
            reading = unique([
                Reading(int(word.text), word.confidence)
                for word in words if word.text.isascii() and word.text.isdigit() and
                len(word.text) <= 3 and 9 <= word.height <= 31 and
                anchor.x + 670 <= word.x and word.x + word.width < box[2]
            ])
            if reading.value is not None:
                return reading
        return reading

    def read_hp(self, im: Image.Image) -> Reading:
        # The local player's number uses the larger portrait treatment and
        # its text starts left of the other numbers.
        for region, threshold in (((1755, 141, 1859, 866), None), ((1760, 141, 1836, 866), 195)):
            words = self.ocr.words(im, region, threshold=threshold)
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
            if threshold is not None:
                return unique([Reading(int(top.text), top.confidence)])
            readings = []
            for mode in (None, 165):
                for word in self.ocr.words(im, box, psm=7, chars="0123456789", threshold=mode):
                    if word.text.isascii() and word.text.isdigit() and len(word.text) <= 3 and int(word.text) <= 150:
                        readings.append(Reading(int(word.text), word.confidence))
            return unique(readings)
        return Reading()

import json
from pathlib import Path
from time import perf_counter
import unittest

from PIL import Image

from companion.hud import HudReader, MIN_CONFIDENCE

FIXTURE_DIRECTORY = Path(__file__).with_name("fixtures")


class HudTests(unittest.TestCase):
    def test_non_widescreen_capture_and_padded_viewport(self):
        with Image.open(FIXTURE_DIRECTORY / "standard.png") as source:
            padded = Image.new("RGB", (2560, 1080))
            padded.paste(source, (320, 0))
            smaller = source.resize((864, 648), Image.Resampling.BICUBIC)
        cases = [(padded, (320, 0, 2240, 1080)), (smaller, (0, 0, 864, 648))]
        expected = {"gold": 42, "hp": 86, "level": 6, "stage": "3-2"}
        reader = HudReader()
        self.addCleanup(reader.close)
        for frame, viewport in cases:
            with self.subTest(size=frame.size):
                observation = reader.observe(frame)
                self.assertEqual({field: row.value for field, row in observation.readings.items()}, expected,
                                 observation.attempts)
                self.assertEqual(observation.layout.viewport, viewport)
                left, top, right, bottom = observation.attempts["stage"][0]["region"]
                self.assertTrue(viewport[0] < left < right <= viewport[2])
                self.assertTrue(viewport[1] <= top < bottom <= viewport[3])
                self.assertIn("3-2", [word["text"] for crop in observation.attempts["stage"] for word in crop["words"]])

    def test_unreadable_frames_explain_abstention(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        frame = Image.new("RGB", (2560, 1080))
        first = reader.observe(frame)
        next_attempt = reader.observe(frame)
        self.assertEqual(first.missing_anchors, ["stage", "level"])
        self.assertTrue(all(row.value is None for row in first.readings.values()))
        for field in ("stage", "level", "hp"):
            self.assertTrue(first.attempts[field])
            self.assertTrue(all("words" in crop for crop in first.attempts[field]))
        self.assertEqual(first.attempts["gold"], [])
        self.assertNotEqual(first.layout.viewport, next_attempt.layout.viewport)

    def test_scaled_hud_is_reacquired_across_frames(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        scale = 0.85
        bands = [((640, 0, 960, 65), (960, 0)), ((200, 815, 1200, 945), (960, 1080)),
                 ((1740, 100, 1890, 880), (1920, 0))]
        with Image.open(FIXTURE_DIRECTORY / "standard.png") as source:
            frame = Image.new("RGB", source.size, (28, 34, 40))
            for box, (ax, ay) in bands:
                crop = source.crop(box)
                size = tuple(round(length * scale) for length in crop.size)
                resized = crop.resize(size, Image.Resampling.BICUBIC)
                frame.paste(resized, (round(ax + (box[0] - ax) * scale), round(ay + (box[1] - ay) * scale)))
        for _ in range(3):
            observation = reader.observe(frame)
        self.assertEqual(observation.layout.scale, scale)
        self.assertEqual({field: row.value for field, row in observation.readings.items()},
                         {"gold": 42, "hp": 86, "level": 6, "stage": "3-2"})

    def test_labeled_screenshots(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        manifest = json.loads((FIXTURE_DIRECTORY / "hud.json").read_bytes())
        for case in manifest:
            with self.subTest(image=case["image"], ui=case["ui"]):
                with Image.open(FIXTURE_DIRECTORY / case["image"]) as image:
                    self.assertEqual(list(image.size), case["resolution"])
                    started = perf_counter()
                    result = reader.read(image)
                    elapsed = perf_counter() - started
                observed = {field: row.value for field, row in result.items()}
                self.assertEqual(observed, case["expected"])
                for reading in result.values():
                    if reading.value is not None:
                        self.assertGreaterEqual(reading.confidence, MIN_CONFIDENCE)
                print(f"{case['image']}, {case['resolution']}, {case['displayScaleProfile']}: "
                      f"{observed} in {elapsed:.3f}s")

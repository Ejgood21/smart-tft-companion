import json
from pathlib import Path
from time import perf_counter
import unittest

from PIL import Image

from companion.hud import HudReader, MIN_CONFIDENCE

FIXTURE_DIRECTORY = Path(__file__).with_name("fixtures")


class HudTests(unittest.TestCase):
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

from dataclasses import replace
from time import perf_counter
from types import SimpleNamespace
import unittest

from PIL import Image, ImageDraw, ImageFont

from carousel_fixture import carousel_catalog
from companion.academy_overlay import AcademyOverlayReader, NOT_VISIBLE, match_comp
from companion.capture import CaptureWorker
from companion.hud import Layout, Observation, Tesseract
from companion.live_data import LiveCatalog
from companion.service import Feed
from companion.state import FIELDS, ConfirmReadings, Reading

OLAF = "Axe Crescendo Olaf"


def overlay_frame(title, size=(3440, 1440), *, marker=True, offset=(0, 0)):
    frame = Image.new("RGB", size, "#445a68")
    if title is None:
        return frame
    scale = size[1] / 1080

    def point(*coords):
        return tuple(round(coord * scale) + offset[i % 2] for i, coord in enumerate(coords))

    draw = ImageDraw.Draw(frame)
    draw.rounded_rectangle(point(59, 4, 570, 110), radius=round(8 * scale), fill="#101617")
    draw.rounded_rectangle(point(404, 13, 522, 38), radius=round(12 * scale), fill="#0e1012", outline="#555a54")
    draw.text(point(102, 25), title, anchor="lm", font=ImageFont.load_default(size=round(19 * scale)), fill="#fafcfc")
    if marker:
        draw.text(point(416, 25), "All Comps", anchor="lm", font=ImageFont.load_default(size=round(15 * scale)), fill="#fafcfc")
    return frame


class AcademyOverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sample = carousel_catalog()
        cls.olaf = replace(sample.comps[0], name=OLAF, tier="X", gate=("augment", "olaf"))
        cls.other = replace(sample.comps[1], name="Moon Reroll")
        cls.catalog = replace(sample, comps=(cls.olaf, cls.other))

    def test_ocr_full_capture_header_and_absence(self):
        reader = AcademyOverlayReader(Tesseract())
        for size in ((3440, 1440), (1920, 1080)):
            with self.subTest(size=size):
                self.assertEqual(reader.read(overlay_frame(OLAF, size), self.catalog), self.olaf, reader.last_attempt)
        self.assertIsNone(reader.read(overlay_frame(OLAF, marker=False), self.catalog))
        self.assertEqual(reader.last_attempt["reason"], NOT_VISIBLE)
        self.assertIsNone(reader.read(overlay_frame(None), self.catalog))
        self.assertEqual(reader.last_attempt["reason"], NOT_VISIBLE)
        self.assertIsNone(reader.read(overlay_frame("No Current Guide"), self.catalog))
        self.assertTrue(reader.last_attempt["visible"])
        self.assertIsNone(reader.read(overlay_frame(""), self.catalog))
        self.assertTrue(reader.last_attempt["visible"])
        self.assertIsNone(reader.read(overlay_frame(OLAF), None))

    def test_right_shifted_and_lower_overlay_reuses_unchanged_row(self):
        reader = AcademyOverlayReader(Tesseract())
        shifted = overlay_frame(OLAF, offset=(1660, 59))
        self.assertEqual(reader.read(shifted, self.catalog), self.olaf, reader.last_attempt)
        self.assertTrue(reader.last_attempt["ocrRan"])
        self.assertGreater(reader._pinned_region[0], 1000)
        changed = shifted.copy()
        ImageDraw.Draw(changed).text((220, 40), "New pixels outside the overlay", fill="white")
        self.assertEqual(reader.read(changed, self.catalog), self.olaf, reader.last_attempt)
        self.assertFalse(reader.last_attempt["ocrRan"])
        self.assertEqual(reader.read(overlay_frame(self.other.name, offset=(1700, 54)), self.catalog), self.other)
        self.assertTrue(reader.last_attempt["ocrRan"])

    def test_matching_only_accepts_a_unique_exact_or_ocr_glyph_match(self):
        self.assertEqual(match_comp("Axe Crescend0 Olaf", .94, self.catalog), self.olaf)
        self.assertIsNone(match_comp("Axe Crescend0 Olaf", .73, self.catalog))
        self.assertIsNone(match_comp("Axe Crescendx Olaf", .99, self.catalog))
        duplicate = replace(self.olaf, id="other-olaf")
        self.assertIsNone(match_comp(OLAF, .99, replace(self.catalog, comps=(self.olaf, duplicate))))
        competitor = replace(duplicate, name="Axe Crescenx0 Olaf")
        self.assertIsNone(match_comp("Axe Crescend0 Olaf", .99, replace(self.catalog, comps=(self.olaf, competitor))))
        variant = replace(duplicate, name=f"{OLAF} II")
        distinct = replace(self.catalog, comps=(self.olaf, variant))
        self.assertIsNone(match_comp(OLAF, .99, distinct))
        self.assertEqual(match_comp(variant.name, .99, distinct), variant)

    def test_overlay_suggests_matches_without_aiming_and_clears_on_new_game(self):
        live = LiveCatalog(lambda: self.catalog)
        live.refresh()
        feed = Feed(live)
        feed.set_capture("fixture")
        worker = CaptureWorker(feed)
        worker.academy_overlay = AcademyOverlayReader(Tesseract())
        layout = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440))
        observed = Observation(layout, {}, dict.fromkeys(FIELDS, Reading()), [], None)
        hud = SimpleNamespace(observe=lambda _: observed)
        confirm = ConfirmReadings()

        def frame(title):
            worker.analyze(hud, confirm, overlay_frame(title), perf_counter())
            return feed.read()["academyOverlay"]

        self.assertIsNone(frame(None))
        self.assertEqual(feed.diagnostics()["lastAttempt"]["academyOverlay"]["reason"], NOT_VISIBLE)
        self.assertEqual(frame(OLAF), {"id": self.olaf.id, "name": OLAF})
        self.assertEqual(frame("No Current Guide")["id"], self.olaf.id)
        self.assertIsNone(feed.read()["goal"])
        self.assertEqual(frame(None)["id"], self.olaf.id)
        self.assertEqual(frame(self.other.name)["id"], self.olaf.id)
        self.assertEqual(frame(None)["id"], self.olaf.id)
        self.assertEqual(frame(self.other.name), {"id": self.other.id, "name": self.other.name})
        self.assertEqual(feed.read()["pin"], {"id": None, "source": None})

        plan = {"match": 0, "components": {}, "completed": [], "queue": []}
        self.assertFalse(feed.set_plan({**plan, "id": self.olaf.id, "selection": "sync"}))
        self.assertTrue(feed.set_plan({**plan, "id": self.other.id, "selection": "manual"}))
        self.assertEqual(frame(OLAF)["id"], self.other.id)
        self.assertEqual(frame(OLAF)["id"], self.olaf.id)
        self.assertEqual(feed.read()["pin"], {"id": self.other.id, "source": "manual"})
        feed.new_game()
        self.assertIsNone(feed.read()["academyOverlay"])
        self.assertEqual(frame(OLAF), {"id": self.olaf.id, "name": OLAF})
        self.assertIsNone(feed.read()["goal"])

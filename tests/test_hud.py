import json
from pathlib import Path
from time import perf_counter
import unittest
from unittest.mock import Mock

from PIL import Image, ImageDraw, ImageFont

from companion.hud import DIGITS, HudReader, HudView, Layout, MIN_CONFIDENCE, Word
from companion.state import ConfirmReadings

FIXTURE_DIRECTORY = Path(__file__).with_name("fixtures")


class HudTests(unittest.TestCase):
    def test_ultrawide_stage_reads_the_round_beside_ribbon_icons(self):
        frame = Image.new("RGB", (3440, 1440), "#283033")
        with Image.open(FIXTURE_DIRECTORY / "ranked-round-ribbon.png") as ribbon:
            frame.paste(ribbon.resize((220, 56), Image.Resampling.BICUBIC), (1400, 0))
        reader = HudReader()
        self.addCleanup(reader.close)
        for layout in (Layout("Full frame", (0, 0, 3440, 1440)),
                       Layout("Centered 16:9 viewport", (440, 0, 3000, 1440), 1.15)):
            with self.subTest(layout=layout):
                view = HudView(frame, layout, reader.ocr)
                reading = reader.read_stage(view)
                self.assertEqual(reading.value, "2-7", view.attempts["stage"])
                self.assertGreaterEqual(reading.confidence, MIN_CONFIDENCE)
                self.assertEqual(view.attempts["stage"][-1]["position"], "Centered round label (100%)")

    def test_xp_confirms_on_ultrawide_while_stage_is_hidden(self):
        frame = Image.new("RGB", (3440, 1440), "#273031")
        draw = ImageDraw.Draw(frame)
        draw.text((902, 1187), "Lvl. 3", anchor="lm", fill="#f6ede0", font=ImageFont.load_default(size=27))
        draw.text((1090, 1190), "4/6", anchor="mm", fill="#9aaca4", font=ImageFont.load_default(size=20))
        reader = HudReader()
        self.addCleanup(reader.close)
        confirm = ConfirmReadings()
        viewport = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440), 1.0)
        for n in range(2):
            reader.frame_size, reader.previous_layout = frame.size, viewport
            result = reader.observe(frame)
            self.assertIsNone(result.visible_stage)
            self.assertEqual(result.xp.value, "4/6", result.attempts["xp"])
            self.assertEqual(confirm.update({"xp": result.xp}, 1 + .5 * n)["xp"].value, "4/6" if n else None)

    def test_xp_joins_split_text_but_rejects_competing_ratios(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        frame = Image.new("RGB", (3440, 1440))
        view = HudView(frame, Layout("Centered 16:9 viewport", (440, 0, 3000, 1440)), Mock())
        anchor = Word("Lvl.3", .95, 349, 883, 44, 15)
        view.words = Mock(return_value=[Word(ch, .95, 460 + i * 10, 886, 7, 12) for i, ch in enumerate("4/6")])
        self.assertEqual(reader.read_xp(view, anchor).value, "4/6")
        view.words.return_value = [Word(text, .95, 460 + i * 23, 886, 21, 12) for i, text in enumerate(("4/6", "6/10"))]
        self.assertIsNone(reader.read_xp(view, anchor).value)

    def test_numeric_hud_words_are_checked_before_confirmation(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        ocr = Mock()
        view = HudView(Image.new("RGB", (1920, 1080)), Layout("Full frame", (0, 0, 1920, 1080)), ocr)
        label = Word("Lvl.4?", 0.95, 277, 883, 63, 17)

        def level_words(im, box, psm, chars, threshold, white_text):
            if chars is None:
                return [label]
            return [Word("4?", 0.98, 326, 883, 12, 17)]

        ocr.words.side_effect = level_words
        self.assertIsNone(reader.read_level(view)[0].value)
        digit_attempts = [attempt for attempt in view.attempts["level"] if "charWhitelist" in attempt]
        self.assertTrue(digit_attempts)
        self.assertTrue(all(attempt["charWhitelist"] == DIGITS for attempt in digit_attempts))

        ocr.words.side_effect = lambda *args: [label] if args[3] is None else [Word("4", 0.98, 326, 883, 12, 17)]
        self.assertEqual(reader.read_level(view)[0].value, 4)

        ocr.words.side_effect = None
        ocr.words.return_value = [Word("4?", 0.98, 975, 883, 16, 17)]
        self.assertIsNone(reader.read_gold(view, label).value)
        self.assertTrue(all(attempt["charWhitelist"] == DIGITS for attempt in view.attempts["gold"]))

        ocr.words.return_value = [Word("2-?", 0.98, 773, 12, 24, 16)]
        self.assertIsNone(reader.read_stage(view).value)
        self.assertTrue(all(attempt["charWhitelist"] == DIGITS + "-" for attempt in view.attempts["stage"]))

    def test_ultrawide_gold_uses_center_badge_and_ignores_streak(self):
        frame = Image.new("RGB", (3440, 1440), (37, 47, 61))
        draw = ImageDraw.Draw(frame)
        font = ImageFont.load_default(size=27)
        draw.rounded_rectangle((880, 1161, 1170, 1212), radius=5, fill=(24, 29, 33))
        draw.text((902, 1187), "Lvl. 3", anchor="lm", fill=(242, 237, 229), font=font)
        draw.text((1090, 1190), "4/6", anchor="mm", fill=(183, 202, 200), font=ImageFont.load_default(size=21))
        draw.rounded_rectangle((1690, 1165, 1895, 1212), radius=8, fill=(26, 30, 32), outline=(114, 81, 43), width=3)
        draw.ellipse((1768, 1181, 1790, 1196), fill=(216, 173, 93))
        draw.rounded_rectangle((1908, 1166, 1984, 1212), radius=6, fill=(26, 30, 32))
        draw.text((1950, 1188), "2", anchor="mm", fill=(231, 221, 190), font=font)

        reader = HudReader()
        self.addCleanup(reader.close)
        for layout in (Layout("Full frame", (0, 0, 3440, 1440)),
                       Layout("Centered 16:9 viewport", (440, 0, 3000, 1440), 1.15)):
            with self.subTest(layout=layout):
                confirmed = ConfirmReadings()
                for offset in (0, 2, -2):
                    sample = frame.copy()
                    ImageDraw.Draw(sample).text((1816 + offset, 1188), "47", anchor="mm", fill=(239, 234, 210),
                                                font=ImageFont.load_default(size=29))
                    view = HudView(sample, layout, reader.ocr)
                    _, anchor, _ = reader.read_level(view)
                    self.assertIsNotNone(anchor, view.attempts["level"])
                    self.assertEqual(reader.read_xp(view, anchor).value, "4/6", view.attempts["xp"])
                    gold = reader.read_gold(view, anchor)
                    self.assertEqual(gold.value, 47, view.attempts["gold"])
                    self.assertEqual(confirmed.update({"gold": gold})["gold"].value, None if offset == 0 else 47)
                    self.assertTrue(all(crop["region"][2] < 1950 for crop in view.attempts["gold"]))
                without_gold = HudView(frame, layout, reader.ocr)
                self.assertIsNone(reader.read_gold(without_gold, anchor).value, without_gold.attempts["gold"])

    def test_ultrawide_gold_requires_two_clear_matching_threshold_reads_below_gate(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        frame = Image.new("RGB", (3440, 1440))
        layouts = (Layout("Full frame", (0, 0, 3440, 1440)),
                   Layout("Centered 16:9 viewport", (440, 0, 3000, 1440), 1.15))
        anchor = Word("Lvl. 3", .95, 350, 883, 44, 15)
        first = Word("47", .642, 1000, 883, 16, 17)
        second = Word("47", .434, 1001, 883, 16, 16)
        cases = (
            ("Windows confidence pair", [first], [second], 47),
            ("one threshold only", [first], [], None),
            ("different digits", [first], [Word("17", .66, 1001, 883, 16, 16)], None),
            ("competing words", [first], [second, Word("2", .50, 982, 883, 9, 16)], None),
            ("low confidence", [first], [Word("47", .39, 1001, 883, 16, 16)], None),
            ("neither threshold has a strong enough read", [Word("47", .50, 1000, 883, 16, 17)], [second], None),
            ("outside the gold badge", [first], [Word("47", .65, 1110, 883, 16, 17)], None),
            ("unreadable", [], [], None),
        )
        for layout in layouts:
            view = HudView(frame, layout, Mock())
            for name, darker, brighter, expected in cases:
                with self.subTest(layout=layout.name, attempt=name):
                    view.words = Mock(side_effect=[darker, brighter, [], []])
                    gold = reader.read_gold(view, anchor)
                    self.assertEqual(gold.value, expected)
                    if expected == 47:
                        self.assertEqual(gold.confidence, first.confidence)
                    self.assertEqual([call.args[4] for call in view.words.call_args_list[:2]], [158, 180])

    def test_centered_gold_rechecks_weak_threshold_reads_with_automatic_contrast(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        layout = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440), 1.15)
        view = HudView(Image.new("RGB", (3440, 1440)), layout, Mock())
        anchor = Word("Lvl.", .90, 428, 907, 25, 14)
        darker = Word("47", .574, 1004, 910, 22, 13)
        brighter = Word("47", .156, 1004, 910, 22, 13)
        for retry, expected in (("47", 47), ("7", None)):
            with self.subTest(retry=retry):
                view.words = Mock(side_effect=[[darker], [brighter], [Word(retry, .95, 1004, 910, 22, 13)], []])
                self.assertEqual(reader.read_gold(view, anchor).value, expected)
                self.assertIsNone(view.words.call_args_list[2].args[4])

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

from io import BytesIO
from pathlib import Path
from time import perf_counter
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from companion.capture import CaptureWorker, read_packet
from companion.hud import DIGITS, HudReader, HudView, Layout, Word
from companion.service import Feed
from companion.state import ConfirmReadings, Reading


def ultrawide_ranked_frame(highlighted: tuple[int, ...]) -> Image.Image:
    fixture = Path(__file__).with_name("fixtures") / "standard.png"
    with Image.open(fixture) as source:
        frame = source.resize((3440, 1440), Image.Resampling.BICUBIC).convert("RGB")
    draw = ImageDraw.Draw(frame)
    draw.rectangle((3110, 180, 3439, 1100), fill=(55, 58, 75))
    for y, hp in [(265, 100), (371, 97), (480, 96), (585, 95), (692, 94), (807, 94), (916, 86), (1023, 91)]:
        local = y in highlighted
        radius = 50 if local else 36
        outline = (245, 194, 55) if local else (190, 60, 54)
        center = 3373 if local else 3388
        badge = (3242, y - 21, 3342, y + 21) if local else (3302, y - 14, 3360, y + 14)
        draw.rounded_rectangle(badge, radius=5, fill=(29, 32, 43), outline=(151, 111, 58), width=2)
        draw.ellipse((center - radius, y - radius, center + radius, y + radius), fill=(62, 78, 104),
                     outline=outline, width=8 if local else 5)
        draw.text((3279 if local else 3321, y), str(hp), anchor="mm", fill=(248, 246, 235),
                  font=ImageFont.load_default(size=34 if local else 19))
    return frame


def centered_hud_115() -> Image.Image:
    frame = Image.new("RGB", (3440, 1440), "#273031")
    draw = ImageDraw.Draw(frame)
    for x, y, text, size, anchor in ((1452, 27, "2-6", 26, "mm"), (902, 1187, "Lvl. 3", 27, "lm"),
                                      (1089, 1190, "4/6", 20, "mm"), (1804, 1190, "47", 27, "mm")):
        draw.text((x, y), text, anchor=anchor, fill="#f6ede0", font=ImageFont.load_default(size=size))
    return frame


class CaptureTests(unittest.TestCase):
    def test_decline_and_clean_close(self):
        stream = BytesIO(b"PICKING\nDECLINED\n")
        self.assertEqual(read_packet(stream), "picking")
        self.assertEqual(read_packet(stream), "declined")
        self.assertIsNone(read_packet(stream))

    def test_protocol_retains_pixel_color_and_capture_time(self):
        image, when = read_packet(BytesIO(b"FRAME 2 1 87000000\n" + bytes([1, 2, 3, 0, 9, 8, 7, 0])))
        self.assertEqual(image.size, (2, 1))
        self.assertEqual((image.getpixel((0, 0)), image.getpixel((1, 0))), ((3, 2, 1), (7, 8, 9)))
        self.assertEqual(when, 8.7)

    def test_bad_packets_are_rejected(self):
        for packet in (b"FRAME 30000 30000 0\n", b"FRAME 1 1 8\n\x00", b"UNRELATED\n"):
            with self.subTest(packet=packet), self.assertRaises(ValueError):
                read_packet(BytesIO(packet))

    def test_new_value_needs_second_frame_and_disagreement_hides_it(self):
        confidence = 0.85
        gate = ConfirmReadings()
        self.assertIsNone(gate.update({"gold": Reading(0, confidence)})["gold"].value)
        self.assertEqual(gate.update({"gold": Reading(0, 0.99)})["gold"], Reading(0, confidence))
        self.assertIsNone(gate.update({"gold": Reading(10, 0.97)})["gold"].value)
        self.assertIsNone(gate.update({})["gold"].value)
        self.assertIsNone(gate.update({"gold": Reading(10, 0.97)})["gold"].value)

    def test_confirmed_values_recover_after_one_short_miss_only(self):
        gate = ConfirmReadings()
        data = {"gold": Reading(19, 0.95), "level": Reading(4, 0.92), "stage": Reading("2-3", 0.96)}
        self.assertIsNone(gate.update(data, 0.0)["gold"].value)
        self.assertEqual(gate.update(data, 0.65)["gold"].value, 19)
        missed = gate.update({"stage": data["stage"]}, 1.3)
        self.assertIsNone(missed["gold"].value)
        self.assertEqual(missed["stage"].value, "2-3")
        self.assertEqual(gate.update(data, 1.95)["gold"].value, 19)
        self.assertIsNone(gate.update({}, 2.6)["gold"].value)
        self.assertIsNone(gate.update(data, 4.55)["gold"].value)

        changed = {**data, "gold": Reading(28, 0.97)}
        self.assertEqual(gate.update(data, 5.2)["gold"].value, 19)
        gate.update({}, 5.85)
        self.assertIsNone(gate.update(changed, 6.5)["gold"].value)
        self.assertEqual(gate.update(changed, 7.15)["gold"].value, 28)

    def test_hp_ocr_reads_only_the_highlighted_row_and_rejects_ambiguity(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        for rows, expected in [((916,), 86), ((480,), 96), ((), None), ((480, 916), None)]:
            with self.subTest(rows=rows):
                observation = reader.observe(ultrawide_ranked_frame(rows))
                attempts = observation.attempts["hp"]
                self.assertEqual(observation.readings["hp"].value, expected, attempts)
                if expected is None:
                    self.assertTrue(all("psm" not in crop for crop in attempts))
                else:
                    for crop in attempts:
                        self.assertEqual(crop["charWhitelist"], DIGITS)
                        left, top, right, bottom = crop["region"]
                        self.assertTrue(left < 3279 < right < 3345, crop)
                        self.assertTrue(rows[0] - 37 <= top < rows[0] < bottom <= rows[0] + 41, crop)

    def test_ultrawide_feed_keeps_last_values_while_hud_is_hidden_and_recovers(self):
        feed = Feed()
        feed.set_capture("capturing")
        worker = CaptureWorker(feed)
        reader = HudReader()
        self.addCleanup(reader.close)
        gate = ConfirmReadings()
        frame_size = (3440, 1440)
        in_match = ultrawide_ranked_frame((916,))
        hidden_hud = Image.new("RGB", frame_size, (45, 55, 65))

        def analyze(frame):
            feed.frame_received(frame.size)
            worker.analyze(reader, gate, frame, perf_counter())
            return feed.read()

        self.assertEqual(analyze(in_match)["status"], "idle")
        live = analyze(in_match)
        expected = {"gold": 42, "hp": 86, "level": 6, "stage": "3-2"}
        self.assertEqual({field: live["game"][field] for field in expected}, expected)
        isolated_miss = analyze(hidden_hud)
        self.assertEqual(isolated_miss["status"], "stale")
        live = analyze(in_match)
        self.assertEqual(live["status"], "live")
        for _ in range(3):
            stale = analyze(hidden_hud)
            self.assertEqual((stale["status"], stale["capture"]), ("stale", "capturing"))
            for field, value in expected.items():
                self.assertFalse(stale["fields"][field]["fresh"])
                self.assertIsNone(stale["fields"][field]["observedAt"])
                self.assertEqual(stale["fields"][field]["lastKnown"], {
                    "value": value, "observedAt": live["updatedAt"],
                })
        self.assertEqual(analyze(in_match)["status"], "stale")
        for _ in range(2):
            recovered = analyze(in_match)
            if recovered["status"] == "live":
                break
        self.assertEqual(recovered["status"], "live")
        self.assertTrue(all(recovered["fields"][field]["fresh"] for field in expected))

    def test_centered_115_layout_stays_locked_when_one_anchor_is_hidden(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        frame = centered_hud_115()
        expected = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440), 1.15)
        warm = reader.observe(frame)
        self.assertEqual(warm.layout, expected, warm.attempts)
        self.assertEqual({key: warm.readings[key].value for key in ("stage", "level", "gold")},
                         {"stage": "2-6", "level": 3, "gold": 47}, warm.attempts)
        for hidden_box, absent, retained, value in (
                ((1410, 0, 1500, 80), "stage", "gold", 47),
                ((875, 1155, 996, 1212), "level", "stage", "2-6")):
            hidden = frame.copy()
            ImageDraw.Draw(hidden).rectangle(hidden_box, fill="#273031")
            observation = reader.observe(hidden)
            self.assertEqual(observation.layout, expected)
            self.assertEqual(observation.text_layout, expected)
            self.assertEqual(observation.missing_anchors, [absent])
            self.assertEqual(observation.readings[retained].value, value, observation.attempts)
            self.assertEqual(reader.observe(frame).layout, expected)

        with patch.object(reader, "read_gold", return_value=Reading()):
            for _ in range(3):
                observation = reader.observe(frame)
                self.assertEqual((observation.layout, observation.text_layout), (expected, expected))
                self.assertEqual(observation.readings["level"].value, 3)

    def test_cold_centered_layout_does_not_require_gold_when_both_anchors_read(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        frame = centered_hud_115()
        ImageDraw.Draw(frame).rectangle((1760, 1160, 1850, 1220), fill="#273031")
        result = reader.observe(frame)
        self.assertEqual(result.layout, Layout("Centered 16:9 viewport", (440, 0, 3000, 1440), 1.15),
                         result.attempts)
        self.assertEqual((result.readings["stage"].value, result.readings["level"].value), ("2-6", 3),
                         result.attempts)
        self.assertIsNone(result.readings["gold"].value)

    def test_centered_level_rechecks_a_low_confidence_combined_label(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        words = HudView.words

        def combined_label(view, field, box, *args, **kwargs):
            if field == "level" and box == (325, 887, 508, 938):
                return [Word("LvL.3", 0.469, 429, 907, 38, 15)]
            return words(view, field, box, *args, **kwargs)

        with patch.object(HudView, "words", combined_label):
            result = reader.observe(centered_hud_115())

        self.assertEqual(result.layout, Layout("Centered 16:9 viewport", (440, 0, 3000, 1440), 1.15),
                         result.attempts)
        self.assertEqual(result.readings["level"].value, 3, result.attempts)
        self.assertTrue(any(attempt["psm"] == 11 for attempt in result.attempts["level"]))

    def test_centered_text_view_does_not_clip_ultrawide_hp_badge(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        text_layout = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440))
        for rows, expected in [((916,), 86), ((480, 916), None)]:
            with self.subTest(rows=rows):
                view = HudView(ultrawide_ranked_frame(rows), text_layout, reader.ocr)
                self.assertEqual(reader.read_hp(view).value, expected, view.attempts["hp"])
                self.assertTrue(all(box["region"][0] > 3000 for box in view.attempts["hp"]))

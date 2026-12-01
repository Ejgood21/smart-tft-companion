from io import BytesIO
from pathlib import Path
from time import perf_counter
import unittest

from PIL import Image

from companion.capture import CaptureWorker, read_packet
from companion.hud import HudReader
from companion.service import Feed
from companion.state import ConfirmReadings, Reading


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

    def test_ultrawide_feed_keeps_last_values_while_hud_is_hidden_and_recovers(self):
        feed = Feed()
        feed.set_capture("capturing")
        worker = CaptureWorker(feed)
        reader = HudReader()
        self.addCleanup(reader.close)
        gate = ConfirmReadings()
        fixture_dir = Path(__file__).with_name("fixtures")
        frame_size = (3440, 1440)
        with Image.open(fixture_dir / "standard.png") as source:
            in_match = source.resize(frame_size, Image.Resampling.BICUBIC)
        hidden_hud = Image.new("RGB", frame_size, (45, 55, 65))

        def analyze(frame):
            feed.frame_received(frame.size)
            worker.analyze(reader, gate, frame, perf_counter())
            return feed.read()

        self.assertEqual(analyze(in_match)["status"], "idle")
        live = analyze(in_match)
        expected = {"gold": 42, "hp": 86, "level": 6, "stage": "3-2"}
        self.assertEqual({field: live["game"][field] for field in expected}, expected)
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

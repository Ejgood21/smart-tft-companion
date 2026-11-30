from io import BytesIO
import unittest

from companion.capture import read_packet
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

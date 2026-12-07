from collections import Counter
from io import BytesIO
from time import perf_counter
import unittest

from PIL import Image, ImageDraw

from carousel_fixture import carousel_catalog
from companion.board_items import BoardItemReader, BoardReading
from companion.carousel_capture import artwork
from companion.equipped_inventory import craft_count
from companion.hud import Layout
from companion.item_bench import BenchReading
from companion.live_data import LiveCatalog
from companion.service import Feed
from companion.state import Reading

ROD = "DA_Component_NeedlesslyLargeRod"
CAP = "DA_RabadonsDeathcap"
GAUNTLET = "DA_JeweledGauntlet"
STANDARD = Layout("16:9 frame", (0, 0, 1920, 1080))
WIDE = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440))


def planning_frame(width, *, enemy=False, scout=False, far_ally=False, hidden=False, shift=0, unread=False):
    """A labeled capture-style fixture with framed, actual bundled item art."""
    image = Image.new("RGB", (1920, 1080), "#414a54")
    draw = ImageDraw.Draw(image)
    if width:
        draw.rectangle((730, 44, 1175, 52), fill="#131a20")
        draw.rectangle((1175 - width, 45, 1174, 51), fill=(88, 207, 221))

    def health(x, y, color, items=()):
        draw.rectangle((x - 2, y - 2, x + 65, y + 8), fill="#101317")
        draw.rectangle((x, y, x + 63, y + 3), fill=color)
        for i, ident in enumerate(items):
            left, top = x - 6 + i * 25, y + 10
            draw.rectangle((left, top, left + 24, top + 24), fill="#101317")
            if ident == "unknown":
                draw.rectangle((left + 1, top + 1, left + 23, top + 23), fill="#ff44ee")
            else:
                with Image.open(BytesIO(artwork()["items"][ident])) as art:
                    image.paste(art.convert("RGB").resize((23, 23), Image.Resampling.LANCZOS), (left + 1, top + 1))

    ally = (22, 212, 64)
    health(693 + shift, 420, ally, (ROD, "unknown" if unread else GAUNTLET) if not hidden else ())
    health(889, 528, ally, (ROD,) if not hidden else ())
    if enemy:
        health(785, 471, (210, 32, 37), (CAP,))
    if far_ally:
        health(735, 220, ally, (CAP,))
    if scout:
        draw.rectangle((830, 940, 1090, 994), fill="#1c3647", outline="#4884a1", width=2)
    return image


class BoardItemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = carousel_catalog()

    def read(self, reader, time, timer, *, stage="2-6", wide=False, hud_scale=1.0,
             home_shop=True, overlay=False, **scene):
        frame = planning_frame(timer, **scene)
        if hud_scale != 1.0:
            # Scale the countdown and unit overlays independently of the game viewport.
            scaled = Image.new("RGB", frame.size, "#414a54")
            for box, position in (((710, 36, 1189, 61), (674, 39)),
                                  ((681, 412, 764, 462), (681, 413)),
                                  ((877, 520, 959, 572), (877, 521))):
                crop = frame.crop(box)
                size = tuple(round(length * hud_scale) for length in crop.size)
                scaled.paste(crop.resize(size, Image.Resampling.BICUBIC), position)
            frame = scaled
        if wide:
            visual = Image.new("RGB", (3440, 1440), "#283033")
            visual.paste(frame.resize((2560, 1440), Image.Resampling.BICUBIC), (440, 0))
            frame = visual
        return reader.read(frame, WIDE if wide else STANDARD, self.catalog, stage, time,
                           home_shop=home_shop, overlay=overlay)

    def test_two_agreeing_frames_on_standard_and_ultrawide(self):
        for wide, hud_scale in ((False, 1.0), (True, 1.0), (True, 1.15)):
            with self.subTest(wide=wide, hud_scale=hud_scale):
                reader = BoardItemReader()
                layout = {"wide": wide, "hud_scale": hud_scale}
                self.assertIsNone(self.read(reader, 1, 170, stage="2-5", **layout))
                self.assertIsNone(self.read(reader, 2, 345, **layout))
                self.assertIsNone(self.read(reader, 3, 330, **layout))
                result = self.read(reader, 4, 315, **layout)
                self.assertIsNotNone(result, reader.last_attempt)
                self.assertEqual(dict(result.counts), {ROD: 2, GAUNTLET: 1})

    def test_vetoes_scouting_visitors_foreign_bars_and_overlays(self):
        for scene, expected in (({"scout": True}, "Return Home control visible"),
                                ({"enemy": True}, "foreign or ambiguous health bars"),
                                ({"far_ally": True}, "foreign or ambiguous health bars"),
                                ({"home_shop": False}, "home shop unconfirmed or overlay visible"),
                                ({"overlay": True}, "home shop unconfirmed or overlay visible")):
            with self.subTest(scene=scene):
                reader = BoardItemReader()
                self.read(reader, 1, 170, stage="2-5")
                self.read(reader, 2, 345)
                self.read(reader, 3, 330)
                self.assertIsNone(self.read(reader, 4, 315, **scene))
                self.assertEqual(reader.last_attempt["reason"], expected)
                self.assertIsNone(self.read(reader, 5, 300))
                self.assertIsNotNone(self.read(reader, 6, 285))

    def test_combat_countdown_cannot_reopen_round(self):
        for transition in (None, 40, 345):
            with self.subTest(transition=transition):
                reader = BoardItemReader()
                self.read(reader, 1, 170, stage="2-5")
                self.read(reader, 2, 345)
                self.read(reader, 3, 330)
                self.assertIsNotNone(self.read(reader, 4, 315))
                for time, timer in enumerate((transition, 360, 340, 320), start=5):
                    self.assertIsNone(self.read(reader, time, timer))
                    self.assertEqual(reader.last_attempt["reason"], "planning countdown unconfirmed")

    def test_moving_or_unread_row_requires_new_agreement(self):
        reader = BoardItemReader()
        self.read(reader, 1, 170, stage="2-5")
        self.read(reader, 2, 345)
        self.read(reader, 3, 330)
        self.assertIsNone(self.read(reader, 4, 315, shift=12))
        self.assertEqual(reader.last_attempt["reason"], "board changed between frames")
        self.assertIsNone(self.read(reader, 5, 300, shift=12, unread=True))
        self.assertEqual(reader.last_attempt["reason"], "equipped item row incomplete")
        self.assertIsNone(self.read(reader, 6, 285, shift=12, hidden=True))
        result = self.read(reader, 7, 270, shift=12, hidden=True)
        self.assertIsNotNone(result, reader.last_attempt)
        self.assertEqual(result.counts, ())

    def test_mid_round_attachment_and_stage_jump_stay_unconfirmed(self):
        reader = BoardItemReader()
        self.assertIsNone(self.read(reader, 1, 345))
        self.assertIsNone(self.read(reader, 2, 330))
        self.assertIsNone(self.read(reader, 3, 345, stage="3-2"))
        self.assertIsNone(self.read(reader, 4, 330, stage="3-2"))

    def test_equipped_inventory_uses_match_plan_and_stale_hold(self):
        source = LiveCatalog(lambda: self.catalog)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        plan = {"id": "fast", "match": 0, "components": {}, "queue": [[CAP, ""], [GAUNTLET, ""]], "completed": []}
        self.assertTrue(feed.set_plan(plan))
        hud = {"gold": Reading(40, .95), "hp": Reading(72, .95), "level": Reading(6, .95), "stage": Reading("2-6", .95)}
        bench = BenchReading(self.catalog.patch, ((ROD, 1),), .98, 0)
        board = BoardReading(self.catalog.patch, ((ROD, 1), (GAUNTLET, 1)), .98)
        feed.update(hud, perf_counter(), bench=bench)
        before = feed.read()
        feed.update(hud, perf_counter(), bench=bench, board=board)
        state = feed.read()
        self.assertTrue(state["boardItems"]["fresh"])
        self.assertEqual(state["inventory"]["completed"], [GAUNTLET])
        self.assertEqual(state["inventory"]["equippedComponents"], {ROD: 1})
        self.assertEqual([(i["id"], i["onBoard"]) for i in state["inventory"]["suggestions"]], [(CAP, 1)])
        self.assertEqual(before["carousel"]["priority"][0]["id"], ROD)
        self.assertTrue(all(row["needed"] == 0 for row in state["carousel"]["priority"]))
        self.assertNotEqual(state["compRecommendation"]["top"], before["compRecommendation"]["top"])
        self.assertTrue(feed.set_plan({**plan, "components": {ROD: 0}, "completedOverrides": [GAUNTLET]}))
        manual = feed.read()
        self.assertEqual(manual["inventory"]["completed"], [])
        self.assertEqual(manual["inventory"]["equippedComponents"], {})
        self.assertEqual(manual["inventory"]["suggestions"], [])
        self.assertTrue(feed.set_plan(plan))
        feed.update(hud, perf_counter(), bench=bench)
        stale = feed.read()
        self.assertFalse(stale["boardItems"]["fresh"])
        self.assertEqual(stale["boardItems"]["lastKnown"], state["boardItems"]["lastKnown"])
        self.assertEqual(stale["inventory"]["completed"], [])
        self.assertEqual(stale["inventory"]["suggestions"], [])

    def test_two_equipped_components_do_not_create_a_craft(self):
        self.assertEqual(craft_count((ROD, ROD), Counter(), Counter({ROD: 2})), (0, 0))
        self.assertEqual(craft_count((ROD, ROD), Counter({ROD: 1}), Counter({ROD: 2})), (1, 0))

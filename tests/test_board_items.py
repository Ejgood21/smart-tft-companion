from collections import Counter
from io import BytesIO
from time import perf_counter
from types import SimpleNamespace
import unittest

from PIL import Image, ImageDraw, ImageFont

from carousel_fixture import carousel_catalog
from test_item_bench import bench_frame
from companion.board_items import BoardItemReader, BoardReading
from companion.carousel_capture import artwork
from companion.equipped_inventory import craft_count
from companion.capture import CaptureWorker
from companion.hud import HudReader, Layout, Observation, Word
from companion.item_bench import BenchReading, ItemBenchReader
from companion.live_data import LiveCatalog
from companion.service import Feed
from companion.shop import ShopReading, ShopSlot
from companion.state import ConfirmReadings, Reading

ROD = "DA_Component_NeedlesslyLargeRod"
CAP = "DA_RabadonsDeathcap"
GAUNTLET = "DA_JeweledGauntlet"
STANDARD = Layout("16:9 frame", (0, 0, 1920, 1080))
WIDE = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440))


def planning_frame(width, *, enemy=False, scout=False, far_ally=False, hidden=False, shift=0, unread=False, all_unread=False):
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
    first = ("unknown",) if all_unread else (ROD, "unknown" if unread else GAUNTLET)
    health(693 + shift, 420, ally, first if not hidden else ())
    health(889, 528, ally, (ROD,) if not (hidden or all_unread) else ())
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
        result = self.read(reader, 6, 285, shift=12, unread=True)
        self.assertIsNotNone(result, reader.last_attempt)
        self.assertEqual(dict(result.counts), {ROD: 2})
        self.assertEqual(result.unread, 1)
        self.assertIsNone(self.read(reader, 7, 270, shift=12, all_unread=True))
        self.assertIsNone(self.read(reader, 8, 255, shift=12, all_unread=True))
        self.assertEqual(reader.last_attempt["reason"], "equipped items unread")
        self.assertIsNone(self.read(reader, 9, 240, shift=12, hidden=True))
        result = self.read(reader, 10, 225, shift=12, hidden=True)
        self.assertIsNotNone(result, reader.last_attempt)
        self.assertEqual(result.counts, ())
        self.assertEqual(result.unread, 0)

    def test_worker_reads_tray_in_home_planning_and_vetoes_scouter_with_visible_tray(self):
        source = LiveCatalog(lambda: self.catalog)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        worker = CaptureWorker(feed)
        worker.board_reader = BoardItemReader()
        worker.item_reader = ItemBenchReader()
        shop = ShopReading(self.catalog.patch, (ShopSlot(self.catalog.champions[0], .99),))
        worker.shop_reader = SimpleNamespace(read=lambda *_: shop)
        confirm = ConfirmReadings()
        stage = "2-5"

        def observe(_):
            hud = {key: Reading(value, .99) for key, value in {"gold": 42, "hp": 86, "level": 6, "stage": stage}.items()}
            return Observation(STANDARD, {}, hud, [], stage)

        tray = bench_frame([ROD, "other:JeweledGauntlet"]).crop((0, 0, 140, 1080))
        scout_tray = bench_frame([CAP.replace("DA_", "other:")]).crop((0, 0, 140, 1080))
        for position, timer in enumerate((170, 345, 330, 315, 300)):
            stage = "2-5" if position == 0 else "2-6"
            frame = planning_frame(timer, scout=position == 4)
            frame.paste(scout_tray if position == 4 else tray, (0, 0))
            worker.analyze(SimpleNamespace(observe=observe), confirm, frame, perf_counter())
            if position == 3:
                state = feed.read()
                self.assertTrue(state["boardItems"]["fresh"])
                self.assertEqual(state["itemBench"]["completed"][0]["id"], GAUNTLET)
                self.assertEqual(state["inventory"]["observedCompleted"], {GAUNTLET: 2})
        state = feed.read()
        self.assertFalse(state["itemBench"]["fresh"])
        self.assertFalse(state["boardItems"]["fresh"])
        self.assertEqual(state["inventory"]["displayBenchItems"], {GAUNTLET: 1})
        self.assertEqual(state["inventory"]["observedCompleted"], {})

    def test_mid_round_attachment_and_stage_jump_stay_unconfirmed(self):
        reader = BoardItemReader()
        self.assertIsNone(self.read(reader, 1, 345))
        self.assertIsNone(self.read(reader, 2, 330))
        self.assertIsNone(self.read(reader, 3, 345, stage="3-2"))
        self.assertIsNone(self.read(reader, 4, 330, stage="3-2"))

    def test_ultrawide_115_tray_and_partial_board_without_shop_name_ocr(self):
        live = LiveCatalog(lambda: self.catalog)
        live.refresh()
        feed = Feed(live)
        feed.set_capture("fixture")
        worker = CaptureWorker(feed)
        worker.board_reader, worker.item_reader = BoardItemReader(), ItemBenchReader()
        hud = HudReader()
        self.addCleanup(hud.close)
        stage = None
        values = {field: Reading(value, .99) for field, value in {"gold": 13, "hp": 94, "level": 3, "stage": "2-6"}.items()}
        anchor = Word("Lvl.3", .95, 349, 883, 44, 15)
        observe = lambda _: Observation(WIDE, {}, {**values, "stage": Reading(stage, .99)}, [], stage, level_anchor=anchor)
        reader = SimpleNamespace(observe=observe, buy_xp_visible=hud.buy_xp_visible)
        confirm = ConfirmReadings()
        tray = bench_frame([ROD, "other:JeweledGauntlet"], size=(3440, 1440), scale=1.15).crop((0, 0, 187, 1440))
        sequence = (("2-5", 170), ("2-6", 345), ("2-6", 330), (None, 325), ("2-6", 315), ("2-6", 300), ("2-6", 290))
        for index, (stage, timer) in enumerate(sequence):
            frame = Image.new("RGB", (3440, 1440), "#273031")
            scene = planning_frame(timer, unread=True, scout=index == 6)
            frame.paste(scene.resize((2560, 1440), Image.Resampling.BICUBIC), (440, 0))
            frame.paste(tray, (0, 0))
            ImageDraw.Draw(frame).text((923, 1259), "Buy XP", anchor="lm", fill="#f6ede0", font=ImageFont.load_default(size=27))
            worker.analyze(reader, confirm, frame, perf_counter())
            if index == 3:
                self.assertFalse(feed.read()["boardItems"]["fresh"])
            if index == 5:
                state = feed.read()
                self.assertEqual(state["boardItems"]["unreadSlots"], 1)
                self.assertTrue(state["boardItems"]["fresh"])
                self.assertEqual(state["itemBench"]["completed"][0]["id"], GAUNTLET)
                attempt = feed.diagnostics()["lastAttempt"]
                self.assertEqual(attempt["itemBench"]["scans"][0]["scale"], 1.15)
                self.assertIn("Buy XP", attempt["boardItems"]["shopEvidence"])
        self.assertFalse(feed.read()["boardItems"]["fresh"])
        last = feed.diagnostics()["lastAttempt"]
        self.assertEqual(last["boardItems"]["reason"], "Return Home control visible")
        self.assertFalse(last["itemBench"]["attempted"])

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

    def test_completed_bench_item_covers_target_and_manual_override_wins(self):
        source = LiveCatalog(lambda: self.catalog)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        plan = {"id": "fast", "match": 0, "components": {}, "queue": [[CAP, ""], [GAUNTLET, ""]], "completed": []}
        self.assertTrue(feed.set_plan(plan))
        hud = {key: Reading(value, .99) for key, value in {"gold": 42, "hp": 85, "level": 6, "stage": "2-6"}.items()}
        feed.update(hud, perf_counter(), bench=BenchReading(self.catalog.patch, ((ROD, 2), (CAP, 1)), .99, 0))
        state = feed.read()
        self.assertEqual(state["inventory"]["observedCompleted"], {CAP: 1})
        self.assertEqual(state["inventory"]["components"][0]["count"], 2)
        self.assertEqual(state["inventory"]["suggestions"], [])
        self.assertEqual(state["carousel"]["priority"][0]["id"], "DA_Component_SparringGloves")
        self.assertTrue(feed.set_plan({**plan, "completedOverrides": [CAP]}))
        manually = feed.read()
        self.assertEqual(manually["inventory"]["observedCompleted"], {})
        self.assertEqual(manually["inventory"]["displayBenchItems"], {})
        self.assertEqual(manually["inventory"]["suggestions"][0]["id"], CAP)

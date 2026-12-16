from collections import Counter
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from carousel_fixture import carousel_catalog
from test_item_bench import bench_frame
from companion.board_items import BoardItemReader, BoardReading, PlanningWindow
from companion.carousel_capture import artwork
from companion.equipped_inventory import ITEM_EXPIRY_SECONDS, craft_count, remaining_targets
from companion.capture import CaptureWorker, RingMode
from companion.hud import HudReader, Layout, Observation, Word
from companion.item_bench import BenchReading, ItemBenchReader
from companion.live_data import Item, LiveCatalog
from companion.service import Feed
from companion.shop import ShopReading, ShopSlot
from companion.state import ConfirmReadings, Reading

ROD = "DA_Component_NeedlesslyLargeRod"
CAP = "DA_RabadonsDeathcap"
GAUNTLET = "DA_JeweledGauntlet"
VOW = "DA_ProtectorsVow"
KRAKEN = "DA_KrakensFury"
VEST = "DA_Component_ChainVest"
BOW = "DA_Component_RecurveBow"
CLOAK = "DA_Component_NegatronCloak"
MORELLO = "DA_Morellonomicon"
ARCHANGEL = "DA_ArchangelsStaff"
BODYGUARD = "DA_Bodyguard19_Emblem"
FIXTURES = Path(__file__).with_name("fixtures")
STANDARD = Layout("16:9 frame", (0, 0, 1920, 1080))
WIDE = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440))


def planning_frame(width, *, enemy=False, opponents=False, scout=False, far_ally=False, hidden=False, shift=0, unread=False,
                   all_unread=False, stocked=False, item_row=None, deployment=False, hud_scale=1.0, faint=False):
    """A labeled capture-style fixture with framed, actual bundled item art."""
    image = Image.new("RGB", (1920, 1080), "#414a54")
    draw = ImageDraw.Draw(image)
    if width:
        draw.rectangle((730, 44, 1175, 52), fill="#131a20")
        draw.rectangle((1175 - width, 45, 1174, 51), fill=(88, 207, 221))
    if deployment:
        slash = ((1033, 231), (1060, 231), (991, 319), (960, 319))
        draw.polygon([(round(960 + (x - 960) * hud_scale), round(275 + (y - 275) * hud_scale))
                      for x, y in slash], fill="#373f49" if faint else "#242b34")

    def health(x, y, color, items=(), rail=64, side=25):
        rail, side = round(rail * hud_scale), round(side * hud_scale)
        draw.rectangle((x - 2, y - 2, x + rail + 1, y + 8), fill="#101317")
        draw.rectangle((x, y, x + rail - 1, y + 3), fill=color)
        for i, ident in enumerate(items):
            left, top = x - round(6 * hud_scale) + i * side, y + round(10 * hud_scale)
            draw.rectangle((left, top, left + side - 1, top + side - 1), fill="#101317")
            if ident == "unknown":
                draw.rectangle((left + 1, top + 1, left + side - 2, top + side - 2), fill="#ff44ee")
            else:
                with Image.open(BytesIO(artwork()["items"][ident])) as art:
                    image.paste(art.convert("RGB").resize((side - 2, side - 2), Image.Resampling.LANCZOS), (left + 1, top + 1))

    ally = (22, 212, 64)
    first = ("unknown",) if all_unread else (ROD, "unknown" if unread else GAUNTLET)
    health(693 + shift, 420, ally, item_row if item_row is not None else first if not hidden else ())
    health(889, 528, ally, (ROD,) if item_row is None and not (hidden or all_unread) else ())
    if stocked:
        health(1118, 315, ally, (CAP, GAUNTLET, GAUNTLET), rail=76, side=26)
        health(995, 355, ally)
        health(765, 335, ally)
        health(738, 537, ally)
    if enemy or opponents:
        health(785, 471, (210, 32, 37), (CAP,))
    if opponents:
        health(1145, 432, (210, 32, 37), (CAP,))
    if far_ally:
        health(735, 220, ally, (CAP,))
    if scout:
        draw.rectangle((830, 940, 1090, 994), fill="#1c3647", outline="#4884a1", width=2)
    return image


def level_four_frame(timer, *, deployment=False, shift=0, chooser=False, rail_limit=4, shifted_timer=False):
    """Synthesize the reported rails and two extra 115%-scale HUD rails."""
    scene = planning_frame(timer, hidden=True, deployment=deployment)
    draw = ImageDraw.Draw(scene)
    if shifted_timer and timer:
        draw.rectangle((720, 42, 1260, 75), fill="#414a54")
        draw.rectangle((730, 65, 1248, 75), fill="#131a20")
        draw.rectangle((1248 - timer, 67, 1247, 73), fill=(88, 207, 221))
    draw.rectangle((400, 339, 1300, 615), fill="#414a54")
    rails = ((630, 354, 63), (873, 365, 63), (1115, 410, 74), (1013, 518, 74))
    for i, (x, y, width) in enumerate(rails[:rail_limit]):
        x += shift
        y += shift if i % 2 else 0
        draw.rectangle((x - 2, y - 2, x + width + 2, y + 11), fill="#101317")
        draw.rectangle((x, y, x + width - 1, y + 3), fill="#16d440")
        if i >= 2:
            # Full mana fills the rows that the old border test expected to
            # be dark. A divider interrupts the green fill on one unit.
            draw.rectangle((x, y + 5, x + width - 1, y + 9), fill="#258bd4")
            if i == 3:
                draw.rectangle((x + 28, y, x + 29, y + 3), fill="#16221b")
        if i == 3:
            continue
        item, side, rim, inset, dx, dy = (
            (MORELLO, 28, "#53565a", 2, -6, 12),
            (BODYGUARD, 25, "#101317", 1, -10, 10),
            (ARCHANGEL, 29, "#101317", 2, -7, 13),
        )[i]
        left, top = x + dx, y + dy
        draw.rectangle((left, top, left + side - 1, top + side - 1), fill=rim)
        with Image.open(BytesIO(artwork()["items"][item])) as art:
            size = side - 2 * inset
            scene.paste(art.convert("RGB").resize((size, size), Image.Resampling.LANCZOS),
                        (left + inset, top + inset))
    if chooser:
        for x in (550, 960, 1370):
            draw.rectangle((x - 50, 834, x + 50, 884), outline="#b6a58a", width=3, fill="#222730")
    frame = Image.new("RGB", (3440, 1440), "#394142")
    frame.paste(scene.resize((2560, 1440), Image.Resampling.BICUBIC), (440, 0))
    return frame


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

    def level_four_catalog(self):
        items = (Item(MORELLO, "Morellonomicon", "craftables"),
                 Item(ARCHANGEL, "Archangel's Staff", "craftables"),
                 Item(BODYGUARD, "Bodyguard Emblem", "emblems"),
                 Item(CLOAK, "Negatron Cloak", "components"))
        return replace(self.catalog, items=(*self.catalog.items, *items))

    def test_analyze_reads_equipped_completed_items_from_one_ultrawide_frame(self):
        catalog = self.level_four_catalog()
        live = LiveCatalog(lambda: catalog)
        live.refresh()
        feed = Feed(live)
        feed.set_capture("fixture")
        worker = CaptureWorker(feed)
        worker.board_reader, worker.item_reader = BoardItemReader(), ItemBenchReader()
        hud = HudReader()
        self.addCleanup(hud.close)
        votes = ConfirmReadings()
        tray = bench_frame([CLOAK], (3440, 1440), 1.15).crop((0, 0, 187, 1440))

        def frame_for_scan(timer, *, chooser=False):
            frame = level_four_frame(timer, deployment=True, chooser=chooser)
            frame.paste(tray, (0, 0))
            ImageDraw.Draw(frame).text((923, 1259), "Buy XP", anchor="lm", fill="#f6ede0",
                                       font=ImageFont.load_default(size=27))
            return frame

        def analyze(chooser):
            frame = frame_for_scan(317, chooser=chooser)
            token = feed.request_item_scan()
            with patch.object(hud, "observe", side_effect=AssertionError("Analyze must use the requested frame")):
                worker.analyze(hud, votes, frame, perf_counter())
            self.assertEqual(feed.read()["itemScan"]["id"], token)
            return feed.diagnostics()["lastItemScan"]["boardItems"]

        trace = analyze(False)
        equipped = {MORELLO: 1, ARCHANGEL: 1, BODYGUARD: 1}
        self.assertEqual(trace["bars"], 4, trace)
        self.assertEqual(trace["counts"], equipped, trace)
        self.assertEqual(feed.read()["inventory"]["ownedStrip"], {"equipped": equipped, "loose": {CLOAK: 1}})
        self.assertIsNone(worker.board_reader.window.stage)
        self.assertNotIn("counts", analyze(True))
        self.assertEqual(feed.read()["itemScan"]["status"], "empty")
        self.assertEqual(feed.read()["inventory"]["ownedStrip"], {"equipped": equipped, "loose": {CLOAK: 1}})

        readings = {"level": Reading(4, .96), "stage": Reading("2-6", .97)}
        observation = Observation(WIDE, {}, readings, [], "2-6")
        with patch.object(hud, "observe", return_value=observation):
            for timer in (317, 303):
                worker.analyze(hud, votes, frame_for_scan(timer), perf_counter())
        last = feed.diagnostics()["lastAttempt"]
        self.assertEqual(last["boardItems"]["shopEvidence"], "Shop controls visible in the arena frame")
        self.assertEqual(last["boardItems"]["reason"], "confirmed")
        self.assertEqual(last["boardItems"]["counts"], equipped)
        self.assertTrue(last["itemBench"]["attempted"])

    def test_equipped_reads_stay_confirmed_through_jitter_and_stop_at_guarded_transitions(self):
        reader = BoardItemReader()
        catalog = self.level_four_catalog()
        full = Layout("Full frame", (0, 0, 3440, 1440), 1.0)
        wide = replace(WIDE, scale=1.15)

        def read(stage, timer, captured, *, layout=full, deployment=False, shift=0, overlay=False):
            frame = level_four_frame(timer, deployment=deployment, shift=shift)
            return reader.read(frame, layout, catalog, stage, captured, home_shop=True, overlay=overlay)

        equipped = {MORELLO: 1, ARCHANGEL: 1, BODYGUARD: 1}
        # Attaching after the full timer is safe with the deployment marker.
        self.assertIsNone(read("2-6", 208, 1, deployment=True))
        self.assertEqual(reader.window.reason, "Deployment marker confirmed planning")
        for n, width in enumerate((186, 156, 104, 62), 2):
            with self.subTest(width=width):
                result = read("2-6", width, n, layout=wide if n % 2 else full, shift=5 if n % 2 else 0)
                self.assertIsNotNone(result, reader.last_attempt)
                self.assertEqual(dict(result.counts), equipped)
        self.assertIsNone(read("2-6", 38, 6))
        self.assertIsNone(read("2-6", 400, 7))
        self.assertTrue(reader.last_attempt["planningEnded"])
        self.assertFalse(reader.home_view)
        for stage, overlay in (("3-2", True), ("3-4", False)):
            with self.subTest(stage=stage):
                self.assertIsNone(read(stage, 345, 8, deployment=True, overlay=overlay))
                self.assertFalse(reader.home_view)

    def test_ultrawide_round_ribbon_arms_item_capture_and_one_shot_matches_real_icons(self):
        catalog = replace(self.catalog, items=(*self.catalog.items,
            Item(VOW, "Protector's Vow", "craftables"), Item(KRAKEN, "Kraken's Fury", "craftables"),
            Item(VEST, "Chain Vest", "components"), Item(BOW, "Recurve Bow", "components")))
        live = LiveCatalog(lambda: catalog)
        live.refresh()
        feed = Feed(live)
        feed.set_capture("fixture")
        worker = CaptureWorker(feed)
        worker.board_reader, worker.item_reader = BoardItemReader(), ItemBenchReader()
        hud = HudReader()
        self.addCleanup(hud.close)
        votes = ConfirmReadings()
        with Image.open(FIXTURES / "ranked-round-ribbon.png") as source:
            ribbon = source.convert("RGB")
        with Image.open(FIXTURES / "ranked-equipped-icons.png") as source:
            vow = source.crop((0, 0, 25, 25))
            kraken = source.crop((0, 25, 25, 50))
        size = (3440, 1440)
        tray = bench_frame([VEST, BOW], size, scale=1.15).crop((0, 0, 187, 1440))
        equipped = {VOW: 1, KRAKEN: 1}

        def capture(stage, timer, item_side=25, dx=0, dy=0):
            scene = planning_frame(timer, deployment=True, item_row=(), faint=True)
            scene.paste(ribbon, (720, 0))
            draw = ImageDraw.Draw(scene)
            if stage != "2-7":
                draw.rectangle((766, 7, 813, 31), fill="#233335")
                draw.text((784, 20), stage, anchor="mm", fill="#e2d2a6", font=ImageFont.load_default(size=22))
            # Both tiles share an ally rail. The second has its in-game stack counter.
            for index, art in enumerate((vow, kraken)):
                tile = art.resize((item_side, item_side), Image.Resampling.BICUBIC)
                scene.paste(tile, (687 + index * item_side + dx, 430 + dy))
            frame = Image.new("RGB", size, "#394142")
            frame.paste(scene.resize((2560, 1440), Image.Resampling.BICUBIC), (440, 0))
            frame.paste(tray, (0, 0))
            draw = ImageDraw.Draw(frame)
            draw.text((902, 1187), "Lvl. 4", anchor="lm", fill="#f6ede0", font=ImageFont.load_default(size=27))
            draw.text((923, 1259), "Buy XP", anchor="lm", fill="#f6ede0", font=ImageFont.load_default(size=27))
            return frame

        for item_side, dx, dy in ((25, 0, 0), (29, -4, 4)):
            with self.subTest(item_side=item_side, dx=dx, dy=dy):
                clicked = feed.request_item_scan()
                worker.analyze(hud, votes, capture("2-3", 315, item_side, dx, dy), perf_counter())
                scan = feed.diagnostics()["lastItemScan"]["boardItems"]
                self.assertEqual(feed.read()["itemScan"], {"id": clicked, "status": "read"}, scan)
                self.assertEqual(scan["counts"], equipped, scan)
                self.assertEqual(feed.read()["inventory"]["ownedStrip"],
                                 {"equipped": equipped, "loose": {VEST: 1, BOW: 1}})
                self.assertIsNone(worker.board_reader.window.stage)

        for stage, widths in (("2-7", (170,)), ("3-1", (345, 330, 315)), ("3-2", (345, 330, 315))):
            for timer in widths:
                worker.analyze(hud, votes, capture(stage, timer), perf_counter())
                attempt = feed.diagnostics()["lastAttempt"]
                self.assertEqual(attempt["boardItems"]["stage"], stage, attempt["attempts"]["stage"])
                self.assertNotIn("stage", attempt["missingAnchors"])
            if stage != "2-7":
                self.assertEqual(attempt["boardItems"]["window"], "Falling planning timer")
                self.assertTrue(attempt["boardItems"]["homeView"], attempt["boardItems"])
                self.assertEqual(attempt["boardItems"]["counts"], equipped)
                self.assertTrue(attempt["itemBench"]["attempted"])

    def test_automatic_ultrawide_deployment_recovers_before_any_observed_round_transition(self):
        size = (3440, 1440)
        layout = Layout("Full frame", (0, 0, *size), 1.15)
        for scene in ({"deployment": True}, {"deployment": True, "scout": True},
                      {"deployment": True, "enemy": True}, {"deployment": False}):
            with self.subTest(scene=scene):
                reader = BoardItemReader()
                for captured in (1, 2):
                    standard = planning_frame(None, hud_scale=1.15, faint=True, **scene)
                    frame = Image.new("RGB", size, "#394142")
                    frame.paste(standard.resize((2560, 1440), Image.Resampling.BICUBIC), (440, 0))
                    result = reader.read(frame, layout, self.catalog, "4-6", captured,
                                         home_shop=True, overlay=False)
                self.assertEqual(reader.window.reason, "No consecutive planning round observed")
                self.assertIsNone(reader.last_attempt["timerPx"])
                if scene.get("deployment") and not scene.get("scout"):
                    self.assertIsNotNone(result, reader.last_attempt)
                    self.assertIn((GAUNTLET, 1), result.counts)
                else:
                    self.assertIsNone(result)
                    self.assertFalse(reader.home_view)

    def test_clicked_scan_reads_both_locations_clears_empty_and_respects_return_home(self):
        source = LiveCatalog(lambda: self.catalog)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        worker = CaptureWorker(feed)
        worker.board_reader, worker.item_reader = BoardItemReader(), ItemBenchReader()
        votes = ConfirmReadings()
        size = (3440, 1440)
        hud = SimpleNamespace(observe=lambda _: self.fail("Analyze must precede regular HUD OCR"))

        def replay(scene, tray):
            frame = Image.new("RGB", size, "#394142")
            frame.paste(scene.resize((2560, 1440), Image.Resampling.BICUBIC), (440, 0))
            frame.paste(bench_frame(tray, size, 1.15).crop((0, 0, 187, 1440)), (0, 0))
            token = feed.request_item_scan()
            worker.analyze(hud, votes, frame, perf_counter())
            self.assertEqual(feed.read()["itemScan"]["id"], token)
            return feed.read()

        # Neither deployment nor shop OCR is available. Red rails are never
        # counted as the player's equipped items, even on a requested scan.
        state = replay(planning_frame(None, opponents=True, item_row=(GAUNTLET,), hud_scale=1.15), [ROD])
        strip = {"loose": {ROD: 1}, "equipped": {GAUNTLET: 1}}
        self.assertEqual(state["itemScan"]["status"], "read")
        self.assertEqual(state["inventory"]["ownedStrip"], strip)
        self.assertIsNone(worker.board_reader.window.stage)

        state = replay(planning_frame(None, scout=True, hidden=True), [])
        self.assertEqual(state["itemScan"]["message"], "Return to your board to scan items.")
        self.assertEqual(state["inventory"]["ownedStrip"], strip)

        state = replay(planning_frame(None, hidden=True, hud_scale=1.15), [])
        self.assertEqual(state["itemScan"]["status"], "read")
        self.assertEqual(state["itemScan"]["message"], "No items on your units or tray.")
        self.assertEqual(state["inventory"]["itemTotals"], [])
        self.assertEqual(state["inventory"]["ownedStrip"], {"loose": {}, "equipped": {}})

    def test_analyze_explains_missing_catalog_even_with_visible_tray(self):
        feed = Feed()
        feed.set_capture("fixture")
        frame = planning_frame(None, item_row=(GAUNTLET,))
        frame.paste(bench_frame([ROD]).crop((0, 0, 140, 1080)), (0, 0))
        token = feed.request_item_scan()
        CaptureWorker(feed).scan_items_now(frame, perf_counter(), token)
        state = feed.read()
        self.assertEqual(state["itemScan"], {"id": token, "status": "read", "message": "Item data is unavailable right now."})
        self.assertEqual(state["inventory"]["ownedStrip"]["loose"], {ROD: 1})

    def test_automatic_board_scopes_vetoes_and_tolerates_shop_ocr_miss(self):
        for scene, expected in (({"scout": True}, "Return Home control visible"),
                                ({"opponents": True}, "foreign health bars on the board"),
                                ({"overlay": True}, "Chooser or carousel visible")):
            with self.subTest(scene=scene):
                reader = BoardItemReader()
                self.read(reader, 1, 170, stage="2-5")
                self.read(reader, 2, 345)
                self.read(reader, 3, 330)
                self.assertIsNone(self.read(reader, 4, 315, **scene))
                self.assertEqual(reader.last_attempt["reason"], expected)
                self.assertIsNone(self.read(reader, 5, 300))
                self.assertIsNotNone(self.read(reader, 6, 285))

        reader = BoardItemReader()
        self.read(reader, 1, 170, stage="2-5")
        self.read(reader, 2, 345)
        self.read(reader, 3, 330)
        result = self.read(reader, 4, 315, enemy=True, far_ally=True, home_shop=False)
        self.assertEqual(dict(result.counts), {ROD: 2, GAUNTLET: 1})
        self.assertEqual(reader.last_attempt["foreignBars"], 1)
        self.assertTrue(reader.last_attempt["shopHeld"])

    def test_ultrawide_marker_and_partial_rail_reads_survive_gate_flicker(self):
        reader = BoardItemReader()
        layout = replace(WIDE, scale=1.15)
        catalog = self.level_four_catalog()
        result = None
        timeline = ((319, 2, True), (None, 4, False), (310, 2, True), (None, 4, False))
        for captured, (timer, count, shop) in enumerate(timeline, 1):
            frame = level_four_frame(timer, deployment=True, rail_limit=count, shifted_timer=True)
            result = reader.read(frame, layout, catalog, "2-6", captured, home_shop=shop, overlay=False)
            self.assertEqual(reader.last_attempt["bars"], count, reader.last_attempt)
            if timer:
                self.assertAlmostEqual(reader.last_attempt["timerPx"], timer, delta=2)
            self.assertTrue(reader.home_view)
            if captured in (2, 3):
                self.assertEqual(dict(result.counts), {MORELLO: 1, BODYGUARD: 1})
                self.assertGreater(result.unread, 0)
        self.assertEqual(dict(result.counts), {MORELLO: 1, ARCHANGEL: 1, BODYGUARD: 1})
        self.assertEqual(reader.last_attempt["matchingBars"], 4)

    def test_short_green_fill_keeps_equipped_rail_readable(self):
        frame = planning_frame(None, item_row=(GAUNTLET,))
        draw = ImageDraw.Draw(frame)
        draw.rectangle((693 + 31, 420, 693 + 63, 423), fill="#101317")
        result = BoardItemReader().scan_now(frame, STANDARD, self.catalog)
        self.assertEqual(dict(result.counts), {GAUNTLET: 1})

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

    def test_interrupted_planning_rejects_refill_near_combat_and_long_gaps(self):
        for pause, resume, elapsed in ((315, 360, 1), (260, 235, 1), (212, 200, 1),
                                       (330, 300, 2.6), (330, None, 1)):
            with self.subTest(pause=pause, resume=resume, elapsed=elapsed):
                window = PlanningWindow()
                window.observe("4-5", 130, 1)
                window.observe("4-6", 357, 1.5)
                self.assertTrue(window.observe("4-6", pause, 2))
                self.assertFalse(window.observe("4-6", None, 2.5))
                self.assertFalse(window.observe("4-6", resume, 2 + elapsed))
                self.assertFalse(window.observe("4-6", 280, 3 + elapsed))

    def test_inventory_recovers_and_replaces_counts_after_a_missing_midgame_timer(self):
        live = LiveCatalog(lambda: self.catalog)
        live.refresh()
        feed = Feed(live)
        feed.set_capture("fixture")
        worker = CaptureWorker(feed)
        worker.board_reader, worker.item_reader = BoardItemReader(), ItemBenchReader()
        shop = ShopReading(self.catalog.patch, (ShopSlot(self.catalog.champions[0], .99),))
        worker.shop_reader = SimpleNamespace(read=lambda *_: shop)
        confirm = ConfirmReadings()

        def observe(_):
            hud = {field: Reading(value, .99) for field, value in
                   {"gold": 61, "hp": 59, "level": 6, "stage": stage}.items()}
            return Observation(WIDE, {}, hud, [], stage)

        size = (3440, 1440)
        early = bench_frame([ROD, ROD], size, 1.15).crop((0, 0, 187, 1440))
        mid = bench_frame([ROD, "other:JeweledGauntlet", "unknown"], size, 1.15).crop((0, 0, 187, 1440))
        sequence = (("2-5", 170), ("2-6", 355), ("2-6", 330), ("2-6", 317),
                    ("4-5", 155), ("4-6", 353), ("4-6", 335), ("4-6", None),
                    ("4-6", 310), ("4-6", 297), ("4-6", 280))
        for index, (stage, timer) in enumerate(sequence):
            frame = Image.new("RGB", size, "#273031")
            scene = planning_frame(timer, stocked=index >= 5, scout=index == 10)
            frame.paste(scene.resize((2560, 1440), Image.Resampling.BICUBIC), (440, 0))
            frame.paste(early if index < 5 else mid, (0, 0))
            worker.analyze(SimpleNamespace(observe=observe), confirm, frame, perf_counter())
            state = feed.read()
            if index == 3:
                self.assertEqual(state["itemBench"]["components"][0]["count"], 2)
                self.assertEqual(state["inventory"]["observedCompleted"], {GAUNTLET: 1})
            if index in (7, 8):
                self.assertTrue(state["itemBench"]["fresh"])
                self.assertEqual(state["itemBench"]["components"][0]["count"], 1)
                self.assertEqual(state["boardItems"]["fresh"], index == 8)
            if index == 9:
                self.assertEqual(state["itemBench"]["status"], "partial")
                self.assertEqual(state["itemBench"]["components"][0]["count"], 1)
                self.assertEqual(state["inventory"]["displayBenchItems"], {GAUNTLET: 1})
                self.assertEqual(state["inventory"]["observedCompleted"], {GAUNTLET: 4, CAP: 1})
        self.assertFalse(state["boardItems"]["fresh"])
        self.assertFalse(state["itemBench"]["fresh"])
        history = feed.diagnostics()["itemHistory"]
        self.assertTrue(any("awaiting continued planning" in event["planning"] for event in history))
        self.assertEqual(history[-2]["boardCounts"], {GAUNTLET: 3, CAP: 1, ROD: 2})
        self.assertEqual(history[-1]["board"], "Return Home control visible")

    def test_moving_or_unread_row_keeps_matching_evidence_from_other_rows(self):
        reader = BoardItemReader()
        self.read(reader, 1, 170, stage="2-5")
        self.read(reader, 2, 345)
        self.read(reader, 3, 330)
        moved = self.read(reader, 4, 315, shift=12)
        self.assertEqual(dict(moved.counts), {ROD: 1})
        self.assertGreater(moved.unread, 0)
        self.read(reader, 5, 300, shift=12, unread=True)
        result = self.read(reader, 6, 285, shift=12, unread=True)
        self.assertEqual(dict(result.counts), {ROD: 2})
        self.assertGreaterEqual(result.unread, 1)
        self.read(reader, 7, 270, shift=12, all_unread=True)
        result = self.read(reader, 8, 255, shift=12, all_unread=True)
        self.assertEqual(result.counts, ())
        self.assertGreaterEqual(result.unread, 1)
        self.read(reader, 9, 240, shift=12, hidden=True)
        result = self.read(reader, 10, 225, shift=12, hidden=True)
        self.assertEqual((result.counts, result.unread), ((), 0))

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

    def test_combat_tray_updates_and_only_unseen_copies_expire(self):
        source = LiveCatalog(lambda: self.catalog)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        worker = CaptureWorker(feed)
        worker.board_reader, worker.item_reader = BoardItemReader(), ItemBenchReader()
        votes = ConfirmReadings()
        old = "DA_Component_SparringGloves"
        reading = {"gold": Reading(20, .99), "level": Reading(4, .99), "stage": Reading("2-6", .99)}
        hud = SimpleNamespace(observe=lambda _: Observation(STANDARD, {}, reading, [], "2-6"))

        def combat(at, tray):
            frame = planning_frame(None, opponents=True)
            frame.paste(bench_frame(tray).crop((0, 0, 140, 1080)), (0, 0))
            with (patch("companion.capture.perf_counter", return_value=at),
                  patch("companion.service.perf_counter", return_value=at)):
                worker.analyze(hud, votes, frame, at)
                return feed.read()

        combat(100, [ROD, ROD, old])
        state = combat(103, [ROD, ROD, old])
        self.assertFalse(state["boardItems"]["fresh"])
        self.assertEqual(state["inventory"]["ownedStrip"]["loose"], {ROD: 2, old: 1})
        combat(106, [ROD, "unknown", BOW])
        state = combat(109, [ROD, "unknown", BOW])
        self.assertEqual(state["inventory"]["ownedStrip"]["loose"], {ROD: 2, BOW: 1})
        for at in (112, 115, 118, 121):
            state = combat(at, [ROD, "unknown", BOW])
        self.assertEqual(state["inventory"]["ownedStrip"]["loose"], {ROD: 2, BOW: 1})
        state = combat(103 + ITEM_EXPIRY_SECONDS, [ROD, "unknown", BOW])
        self.assertEqual(state["inventory"]["ownedStrip"]["loose"], {ROD: 1, BOW: 1})
        self.assertEqual({row["id"]: row["count"] for row in state["inventory"]["itemTotals"]}, {ROD: 1, BOW: 1})

    def test_carousel_fast_path_samples_an_already_located_tray(self):
        source = LiveCatalog(lambda: self.catalog)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        worker = CaptureWorker(feed)
        worker.item_reader = ItemBenchReader()
        frame = bench_frame([ROD])
        worker.item_reader.read(frame, STANDARD, self.catalog, 100)
        worker.ring_mode = RingMode("2-4", STANDARD, frame.size, 100, 100)
        worker.carousel_reader = SimpleNamespace(read=lambda *a, **kw: None, identified=True)
        with patch("companion.service.perf_counter", return_value=101):
            self.assertTrue(worker.analyze_ring(None, frame, 101))
            self.assertEqual(feed.read()["inventory"]["ownedStrip"]["loose"], {ROD: 1})
        self.assertEqual(worker.ring_mode.stage, "2-4")

    def test_unseen_equipped_copy_expires_while_other_rail_still_reports(self):
        live = LiveCatalog(lambda: self.catalog)
        live.refresh()
        feed = Feed(live)
        feed.set_capture("fixture")

        def record(at, counts, unread):
            with patch("companion.service.perf_counter", return_value=at):
                feed.update({}, at, board=BoardReading(self.catalog.patch, tuple(counts.items()), .99, unread))
                return feed.read()["inventory"]["displayBoardItems"]

        self.assertEqual(record(100, {CAP: 1, GAUNTLET: 1}, 0), {CAP: 1, GAUNTLET: 1})
        self.assertEqual(record(119.9, {GAUNTLET: 1}, 1), {CAP: 1, GAUNTLET: 1})
        self.assertEqual(record(120, {GAUNTLET: 1}, 1), {GAUNTLET: 1})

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

    def test_inventory_updates_through_a_simulated_match_without_manual_entries(self):
        live = LiveCatalog(lambda: self.catalog)
        live.refresh()
        feed = Feed(live)
        feed.set_capture("fixture")
        worker = CaptureWorker(feed)
        worker.board_reader, worker.item_reader = BoardItemReader(), ItemBenchReader()
        shop = ShopReading(self.catalog.patch, (ShopSlot(self.catalog.champions[0], .99),))
        worker.shop_reader = SimpleNamespace(read=lambda *_: shop)
        votes = ConfirmReadings()

        def observe(_):
            hud = {field: Reading(value, .99) for field, value in
                   {"gold": 20, "hp": 98, "level": 6, "stage": stage}.items()}
            return Observation(STANDARD, {}, hud, [], stage)

        def replay(stage_name, width, tray, equipped, *, hide_rim=False, gap=False, scout=False):
            nonlocal stage
            stage = stage_name
            frame = planning_frame(width, item_row=equipped, scout=scout)
            stripe = bench_frame(tray).crop((0, 0, 140, 1080))
            if hide_rim:
                art = stripe.crop((14, 265, 51, 302))
                ImageDraw.Draw(stripe).rectangle((9, 260, 55, 306), fill="#162021")
                stripe.paste(art, (14, 265))
            if gap:
                ImageDraw.Draw(frame).rectangle((686, 430, 711, 455), fill="#414a54")
            frame.paste(stripe, (0, 0))
            worker.analyze(SimpleNamespace(observe=observe), votes, frame, perf_counter())
            return feed.read()["inventory"]

        stage = "1-3"
        replay(stage, 170, [], ())
        for width in (350, 331, 310):
            opener = replay("1-4", width, [ROD, ROD], (), hide_rim=True)
        self.assertEqual(opener["itemTotals"], [{"id": ROD, "count": 2, "loose": 2, "equipped": 0}])
        for width in (350, 331, 310):
            middle = replay("2-1", width, [ROD], (ROD,))
        self.assertEqual(middle["itemTotals"][0]["equipped"], 1)
        self.assertEqual(middle["itemTotals"][0]["count"], 2)
        for width in (350, 331, 310):
            crafted = replay("3-1", width, [], (CAP,))
        self.assertEqual(crafted["itemTotals"], [{"id": CAP, "count": 1, "loose": 0, "equipped": 1}])
        for width in (350, 331, 310):
            end = replay("4-1", width, [], (CAP, GAUNTLET), gap=True)
        self.assertEqual(end["displayBoardItems"], {CAP: 1, GAUNTLET: 1})
        self.assertEqual(end["observedCompleted"], {GAUNTLET: 1})
        self.assertEqual({row["id"] for row in end["itemTotals"]}, {CAP, GAUNTLET})
        guarded = replay("4-1", 286, [ROD], (ROD,), scout=True)
        self.assertEqual(guarded["itemTotals"], end["itemTotals"])
        self.assertEqual(guarded["entered"], {})

    def test_capture_tracks_opener_loot_without_bypassing_home_planning(self):
        live = LiveCatalog(lambda: self.catalog)
        live.refresh()
        for scout in (False, True):
            with self.subTest(scout=scout):
                feed = Feed(live)
                feed.set_capture("fixture")
                worker = CaptureWorker(feed)
                worker.board_reader, worker.item_reader = BoardItemReader(), ItemBenchReader()
                shop = ShopReading(self.catalog.patch, (ShopSlot(self.catalog.champions[0], .99),))
                worker.shop_reader = SimpleNamespace(read=lambda *_: shop)
                votes = ConfirmReadings()
                sequence = (("1-1", []), ("1-2", []), ("1-2", [ROD]), ("1-3", [ROD]),
                            ("1-4", [ROD]), ("2-1", [ROD]))
                for stage, tray in sequence:
                    readings = {field: Reading(value, .99) for field, value in
                                {"gold": 0, "hp": 100, "level": 1, "stage": stage}.items()}
                    observation = Observation(STANDARD, {}, readings, [], stage)
                    frame = planning_frame(None, scout=scout, item_row=())
                    frame.paste(bench_frame(tray).crop((0, 0, 140, 1080)), (0, 0))
                    for _ in range(2):
                        worker.analyze(SimpleNamespace(observe=lambda _: observation), votes, frame, perf_counter())
                    state = feed.read()
                    self.assertFalse(worker.board_reader.home_view)
                    self.assertFalse(state["boardItems"]["fresh"])
                    self.assertEqual(state["itemBench"]["fresh"], not scout)
                    if stage != "2-1":
                        self.assertIsNone(state["carousel"]["bagSource"])
                self.assertEqual(state["carousel"]["bagSource"], None if scout else "observed opener PvE")

    def test_infinity_edge_combined_during_combat_is_counted_next_home_planning(self):
        edge = "DA_InfinityEdge"
        catalog = replace(self.catalog, items=(*self.catalog.items, Item(edge, "Infinity Edge", "craftables")))
        source = LiveCatalog(lambda: catalog)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        reader = BoardItemReader()
        for index, (stage, timer, equipped) in enumerate([
            ("4-5", 90, ()), ("4-6", 350, (ROD,)), ("4-6", 320, (ROD,)),
            ("4-6", 300, (ROD,)), ("4-6", None, (edge,)), ("4-6", 180, (edge,)),
            ("4-7", 350, (edge,)), ("4-7", 325, (edge,)), ("4-7", 300, (edge,)),
        ]):
            frame = planning_frame(timer, item_row=equipped)
            if stage == "4-7":
                tile = frame.crop((687, 430, 712, 455))
                ImageDraw.Draw(frame).rectangle((687, 430, 711, 454), fill="#414a54")
                frame.paste(tile, (682, 430))
            captured = perf_counter()
            board = reader.read(frame, STANDARD, catalog, stage, captured, home_shop=True, overlay=False)
            hud = {field: Reading(value, .98) for field, value in
                   {"gold": 61, "hp": 59, "level": 6, "stage": stage}.items()}
            attempt = {"boardItems": {**reader.last_attempt, "window": reader.window.reason}}
            bench = BenchReading(catalog.patch, (), .99, 0) if reader.home_view else None
            feed.update(hud, captured, attempt, bench=bench, board=board)
            if index in (4, 5, 6, 7):
                self.assertNotIn(edge, feed.read()["inventory"]["observedCompleted"])
        inventory = feed.read()["inventory"]
        self.assertEqual(inventory["itemTotals"], [
            {"id": edge, "count": 1, "loose": 0, "equipped": 1},
        ])
        comp = replace(catalog.comps[0], item_targets=(edge, edge, CAP))
        self.assertEqual(remaining_targets(comp, Counter(inventory["observedCompleted"])).item_targets, (edge, CAP))
        trace = feed.diagnostics()["lastAttempt"]["boardItems"]
        self.assertEqual((trace["reason"], trace["rows"][0]["itemOffsetPx"]), ("confirmed", -5))

    def test_transfer_drops_unseen_items_until_confirmed_in_their_new_location(self):
        live = LiveCatalog(lambda: self.catalog)
        live.refresh()
        feed = Feed(live)
        feed.set_capture("fixture")
        hud = {"gold": Reading(42), "hp": Reading(86), "level": Reading(6), "stage": Reading("4-6")}
        empty_tray = BenchReading(self.catalog.patch, (), .99, 0)
        feed.update(hud, perf_counter(), bench=BenchReading(self.catalog.patch, ((ROD, 1),), .99, 0),
                    board=BoardReading(self.catalog.patch, ((CAP, 1),), .99))
        feed.update(hud, perf_counter(), bench=empty_tray,
                    board=BoardReading(self.catalog.patch, ((CAP, 1),), .99, unread=1))
        self.assertNotIn(ROD, {row["id"] for row in feed.read()["inventory"]["itemTotals"]})
        feed.update(hud, perf_counter(), bench=empty_tray,
                    board=BoardReading(self.catalog.patch, ((ROD, 1), (CAP, 1)), .99, unread=1))
        feed.update(hud, perf_counter())
        inventory = feed.read()["inventory"]
        self.assertEqual(inventory["displayBoardItems"], {ROD: 1, CAP: 1})
        self.assertEqual(next(row for row in inventory["itemTotals"] if row["id"] == ROD),
                         {"id": ROD, "count": 1, "equipped": 1, "loose": 0})
        self.assertEqual(inventory["equippedComponents"], {})
        plan = {"id": "fast", "match": 0, "components": {ROD: 2}, "queue": [], "completed": []}
        self.assertTrue(feed.set_plan(plan))
        row = next(row for row in feed.read()["inventory"]["itemTotals"] if row["id"] == ROD)
        self.assertEqual((row["count"], row["equipped"]), (2, 0))

    def test_owned_strip_reconciles_stoneplate_and_reforged_components(self):
        vest, cloak, stoneplate = "DA_Component_ChainVest", "DA_Component_NegatronCloak", "DA_GargoyleStoneplate"
        catalog = replace(self.catalog, items=(*self.catalog.items, Item(vest, "Chain Vest", "components"),
                          Item(cloak, "Negatron Cloak", "components"), Item(stoneplate, "Gargoyle Stoneplate", "craftables", (vest, cloak))))
        source = LiveCatalog(lambda: catalog)
        source.refresh()
        hud = {"gold": Reading(42), "hp": Reading(86), "level": Reading(6), "stage": Reading("4-6")}
        built = BoardReading(catalog.patch, ((stoneplate, 1),), .99, unread=1)
        for earlier_tray in (False, True):
            with self.subTest(earlier_tray=earlier_tray):
                feed = Feed(source)
                feed.set_capture("fixture")
                feed.update(hud, perf_counter(), bench=BenchReading(catalog.patch, ((vest, 2), (cloak, 1)), .99, 0),
                            board=BoardReading(catalog.patch, (), .99))
                if earlier_tray:
                    feed.update(hud, perf_counter(), bench=BenchReading(catalog.patch, ((vest, 1),), .99, 0))
                feed.update(hud, perf_counter(), board=built)
                expected = {"loose": {vest: 1}, "equipped": {stoneplate: 1}}
                self.assertEqual(feed.read()["inventory"]["ownedStrip"], expected)
                feed.update({}, perf_counter())
                self.assertEqual(feed.read()["inventory"]["ownedStrip"], expected)
                feed.update(hud, perf_counter(), bench=BenchReading(catalog.patch, ((ROD, 1),), .99, 0), board=built)
                self.assertEqual(feed.read()["inventory"]["ownedStrip"], {"loose": {ROD: 1}, "equipped": {stoneplate: 1}})
                feed.update(hud, perf_counter(), board=BoardReading(catalog.patch, (), .99))
                self.assertEqual(feed.read()["inventory"]["ownedStrip"], {"loose": {ROD: 1}, "equipped": {}})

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

from dataclasses import replace
from io import BytesIO
from time import perf_counter
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from carousel_fixture import carousel_catalog
from companion.augment_capture import OfferReading
from companion.augment_advice import recommend
from companion.board_items import BoardReading
from companion.carousel_capture import HeldAugmentReader, artwork
from companion.capture import CaptureWorker
from companion.hud import Layout, Observation
from companion.live_data import Augment, LiveCatalog
from companion.service import Feed
from companion.state import ConfirmReadings, FIELDS, Reading

HERO = "DA_Renekton19_HeroAugment"
RIVAL = "Vayne Graves"
CAP = "DA_RabadonsDeathcap"
RIVAL_ITEMS = (CAP, "DA_JeweledGauntlet", "DA_SpearOfShojin")


class HeroGoalTests(unittest.TestCase):
    def setUp(self):
        original = carousel_catalog()
        rival, reroll = original.comps
        self.rival = replace(rival, name=RIVAL, tier="S", item_targets=RIVAL_ITEMS)
        self.hero = replace(reroll, name="Lifeguard on Duty Renekton", tier="X", style="2-Cost Reroll",
                            featured=HERO, gate=("augment", HERO))
        augment = Augment(HERO, "Lifeguard on Duty", "Gain a Renekton. Your strongest Renekton becomes an Attack Fighter.",
                          ("2-1",), 2)
        self.catalog = replace(original, game_set=19, patch="19.1b", comps=(self.rival, self.hero),
                               augments=(*original.augments, augment))
        self.source = LiveCatalog(lambda: self.catalog)
        self.source.refresh()
        self.feed = Feed(self.source)
        self.feed.set_capture("fixture")
        self.hud = {"gold": Reading(30), "hp": Reading(85), "level": Reading(6), "stage": Reading("2-2")}

    def assert_locked(self):
        state = self.feed.read()
        self.assertEqual(state["goal"]["id"], self.hero.id)
        comp = state["compRecommendation"]
        self.assertEqual(comp["top"][0]["name"], RIVAL)
        self.assertGreater(comp["top"][0]["fit"], comp["pinned"]["fit"])
        self.assertEqual(comp["lock"], {"comp": self.hero.id, "augment": "Lifeguard on Duty"})
        self.assertIsNone(comp["alternative"])
        self.assertFalse(self.feed.set_comp(self.rival.id))

    def test_captured_hero_locks_only_after_taken_and_survives_unread_frames(self):
        self.assertTrue(self.feed.set_comp(self.rival.id))
        reader = HeldAugmentReader()
        frame = Image.new("RGB", (1920, 1080), "#384253")
        layout = Layout("Full frame", (0, 0, *frame.size))
        offer = OfferReading("2-1", self.catalog.patch, (HERO, None, None))
        self.assertEqual(reader.observe(frame, layout, self.catalog, "2-1", offer, 0, True), ())
        self.feed.update(self.hud, perf_counter(), offer=offer)
        self.assertNotIn("lock", self.feed.read()["compRecommendation"])
        with Image.open(BytesIO(artwork()["augments"][HERO])) as icon:
            frame.paste(icon.convert("RGB").resize((36, 36)), (493, 229))
        self.assertEqual(reader.observe(frame, layout, self.catalog, "2-2", None, .7, True), ())
        held = reader.observe(frame, layout, self.catalog, "2-2", None, 1.4, True)
        self.assertEqual(held, (("2-1", HERO),))
        self.feed.update(self.hud, perf_counter(), held=(self.catalog.patch, held),
                         board=BoardReading(self.catalog.patch, tuple((item, 1) for item in RIVAL_ITEMS), .99))
        self.assert_locked()
        self.feed.update({}, perf_counter(), academy_pin=(self.catalog, self.rival))
        self.feed.update({}, perf_counter(), academy_pin=(self.catalog, self.rival))
        self.assertEqual(self.feed.read()["pin"], {"id": self.hero.id, "source": "hero"})
        self.feed.new_game()
        self.assertNotIn("lock", self.feed.read()["compRecommendation"])
        self.assertTrue(self.feed.set_comp(self.rival.id))

    def test_manually_entered_hero_locks_the_goal_before_rival_can_replace_it(self):
        plan = {"id": self.rival.id, "match": 0, "components": {}, "queue": [], "completed": list(RIVAL_ITEMS),
                "enteredAugments": [HERO]}
        self.assertTrue(self.feed.set_plan(plan))
        self.feed.update(self.hud, perf_counter())
        self.assert_locked()
        self.assertFalse(self.feed.set_plan(plan))

    def test_held_icon_without_a_chooser_read_at_115_percent_ultrawide(self):
        frame = Image.new("RGB", (3440, 1440), "#384253")
        layout = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440), 1.15)
        with Image.open(BytesIO(artwork()["augments"][HERO])) as icon:
            frame.paste(icon.convert("RGB").resize((51, 51), Image.Resampling.LANCZOS), (1089, 305))
        worker = CaptureWorker(self.feed)
        worker.held_reader = HeldAugmentReader()
        # The HUD digits drop out on this frame. The observed round still
        # identifies normal play well after the augment was chosen.
        hud = SimpleNamespace(observe=lambda _: Observation(layout, {}, dict.fromkeys(FIELDS, Reading()), [], "3-7"))
        gate = ConfirmReadings()
        for now in (100., 101.):
            with patch("companion.service.perf_counter", return_value=now + .2):
                worker.analyze(hud, gate, frame, now)
                taken = self.feed.read()["augment"]["taken"]
                self.assertEqual(taken, [] if now == 100 else [{"round": "2-1", "id": HERO, "name": "Lifeguard on Duty"}])
                self.assertIn("heldAugments", self.feed.diagnostics()["lastAttempt"]["timingsMs"])
        self.assertTrue(self.feed.set_plan({"id": None, "match": 0, "components": {}, "queue": [],
                                           "completed": [], "enteredAugments": ["level"]}))
        self.assertEqual(self.feed.read()["augment"]["taken"][0]["id"], "level")
        self.feed.new_game()
        self.assertEqual(self.feed.read()["augment"]["taken"], [])
        self.assertEqual(self.feed.read()["inputs"]["held"], [])

    def test_other_featured_augment_leaves_the_plan_unlocked(self):
        self.catalog = replace(self.catalog, comps=(replace(self.rival, featured="level"), self.hero))
        self.source.refresh()
        self.assertTrue(self.feed.set_plan({"id": self.rival.id, "match": 0, "components": {}, "queue": [],
                                            "completed": [], "enteredAugments": ["level"]}))
        self.assertNotIn("lock", self.feed.read()["compRecommendation"])

    def test_explicit_click_toggles_replaces_icon_and_can_undo_the_anchor(self):
        self.assertTrue(self.feed.set_comp(self.rival.id))
        offer = OfferReading("2-1", self.catalog.patch, (HERO, "trade", "gold"))
        self.feed.update(self.hud, perf_counter(), offer=offer,
                         held=(self.catalog.patch, (("2-1", "gold"),)),
                         board=BoardReading(self.catalog.patch, tuple((item, 1) for item in RIVAL_ITEMS), .99))
        self.assertTrue(self.feed.mark_augment(0, "2-1", HERO))
        self.assert_locked()
        marked = self.feed.read()["augment"]
        self.assertEqual(marked["taken"][0]["id"], HERO)
        self.assertEqual(marked["popup"]["verdict"], {"action": "taken", "name": "Lifeguard on Duty"})
        self.assertEqual(marked["popup"]["offers"][0]["id"], HERO)
        self.assertTrue(self.feed.mark_augment(0, "2-1", "trade"))
        state = self.feed.read()
        self.assertEqual(state["augment"]["taken"][0]["id"], "trade")
        self.assertEqual(state["goal"]["id"], self.rival.id)
        self.assertNotIn("lock", state["compRecommendation"])
        self.assertFalse(self.feed.mark_augment(0, "3-2", "trade"))
        self.assertFalse(self.feed.mark_augment(0, "2-1", "level"))
        self.assertTrue(self.feed.mark_augment(0, "2-1", "trade"))
        self.assertEqual(self.feed.read()["augment"]["taken"][0]["id"], "gold")

        self.assertTrue(self.feed.mark_augment(0, "2-1", HERO))
        self.feed.update({**self.hud, "stage": Reading("3-2")}, perf_counter(),
                         offer=OfferReading("3-2", self.catalog.patch, ("level", "trade", "gold")))
        with patch("companion.service.recommend", wraps=recommend) as advise:
            self.feed.read()
            self.assertIn(HERO, advise.call_args.args[4].held)
        self.feed.new_game()
        self.assertEqual(self.feed.read()["augment"]["marks"], {})
        self.assertFalse(self.feed.mark_augment(0, "2-1", HERO))

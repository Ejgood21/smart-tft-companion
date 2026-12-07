from dataclasses import replace
from io import BytesIO
from time import perf_counter
import unittest

from PIL import Image

from carousel_fixture import carousel_catalog
from companion.augment_capture import OfferReading
from companion.board_items import BoardReading
from companion.carousel_capture import HeldAugmentReader, artwork
from companion.hud import Layout
from companion.live_data import Augment, LiveCatalog
from companion.service import Feed
from companion.state import Reading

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

    def test_other_featured_augment_leaves_the_plan_unlocked(self):
        self.catalog = replace(self.catalog, comps=(replace(self.rival, featured="level"), self.hero))
        self.source.refresh()
        self.assertTrue(self.feed.set_plan({"id": self.rival.id, "match": 0, "components": {}, "queue": [],
                                            "completed": [], "enteredAugments": ["level"]}))
        self.assertNotIn("lock", self.feed.read()["compRecommendation"])

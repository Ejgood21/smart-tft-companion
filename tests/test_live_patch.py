import json
from time import perf_counter
import unittest

from carousel_fixture import b_patch_source
from companion.augment_capture import OfferReading
from companion.carousel_advice import Candidate, CarouselReading
from companion.item_bench import BenchReading
from companion.live_data import LiveCatalog, load_catalog
from companion.service import Feed
from companion.shop import ShopReading, ShopSlot
from companion.state import Reading

OVERALL = "/tft-stat-api/unit_detail_overall"
ITEMS = "/tft-stat-api/unit_detail_items"
GUIDES = "/api/tierlist/comps"
ROD = "DA_Component_NeedlesslyLargeRod"
GLOVES = "DA_Component_SparringGloves"


class LivePatchTests(unittest.TestCase):
    def setUp(self):
        self.source = b_patch_source()

    def load(self):
        return load_catalog(lambda host, path, **query: self.source[path])

    def test_mixed_revision_loads_catalog_and_supplies_live_actions(self):
        source = LiveCatalog(self.load)
        source.refresh()
        catalog, status = source.read()
        self.assertEqual(status, "live")
        self.assertEqual((catalog.game_set, catalog.patch), (19, "19.1b"))
        self.assertEqual(json.loads(catalog.carousel_snapshot)["patch"], "19.1b")
        feed = Feed(source)
        feed.set_capture("fixture")
        self.assertTrue(feed.set_comp("fast"))
        hud = {key: Reading(value, .99) for key, value in
               {"gold": 20, "hp": 92, "level": 4, "stage": "2-1"}.items()}
        shop = ShopReading(catalog.patch, (ShopSlot(catalog.champions[0], .99),))
        bench = BenchReading(catalog.patch, ((ROD, 2),), .99, 0)
        offer = OfferReading("2-1", catalog.patch, ("level", "trade", "gold"))
        feed.update(hud, perf_counter(), offer=offer, shop=shop, bench=bench)
        state = feed.read()
        self.assertTrue(state["compRecommendation"]["top"])
        self.assertEqual(state["shop"]["slots"][0]["action"], "buy")
        self.assertTrue(any(row["action"] == "take" for row in state["augment"]["offers"]))
        self.assertTrue(state["carousel"]["priority"])
        carousel = CarouselReading(catalog.patch, "2-4", (Candidate(GLOVES, None, .58, .43),))
        feed.update({**hud, "stage": Reading("2-4", .99)}, perf_counter(), bench=bench, carousel=carousel)
        self.assertEqual(feed.read()["carousel"]["pick"]["itemId"], GLOVES)

    def test_numeric_patch_mix_and_wrong_set_are_rejected(self):
        newest = self.source[OVERALL]["games"][1]
        newest["patch"] = ["19.2", ""]
        with self.assertRaisesRegex(ValueError, "patches differ"):
            self.load()
        newest["patch"] = ["19.1", "b"]
        self.source[ITEMS]["tft_set"] = "TFTSet18"
        with self.assertRaisesRegex(ValueError, "sets differ"):
            self.load()

    def test_board_trait_metadata_is_scoped_to_the_verified_set_and_optional(self):
        base = self.load()
        self.assertEqual(json.loads(base.carousel_snapshot)["traits"], [])
        arcanist = {"id": "arcanist-trait", "apiName": "DA_Arcanist19", "name": "Arcanist"}
        self.source["/api/assets/traits"] = {"traits": [
            {**arcanist, "set": 19, "breakpoints": [2, 4, 6]},
            {"id": "old", "apiName": "DA_Trait18", "name": "Old trait", "set": 18},
            {"id": "missing-name", "apiName": "DA_Incomplete19", "set": 19},
        ]}
        with_traits = self.load()
        self.assertEqual(json.loads(with_traits.carousel_snapshot)["traits"], [arcanist])
        self.assertEqual(with_traits.comps, base.comps)

    def test_builds_must_include_the_current_revision_and_no_other_numeric_patch(self):
        builds = self.source[ITEMS]["build_games"]
        builds.insert(0, {"patch": "19.1"})
        self.assertEqual(self.load().patch, "19.1b")
        builds[0]["patch"] = "19.2"
        with self.assertRaisesRegex(ValueError, "patches differ"):
            self.load()
        builds[:] = [{"patch": "19.1"}]
        with self.assertRaisesRegex(ValueError, "patches differ"):
            self.load()

    def test_academy_label_can_omit_revision_but_must_match_numeric_patch(self):
        self.source[GUIDES]["lastUpdated"] = "2026-11-30T15:00:00Z"
        with self.assertRaisesRegex(ValueError, "patches could not be matched"):
            self.load()
        self.source[GUIDES]["patch"] = "19.1"
        self.assertEqual(self.load().patch, "19.1b")
        self.source[GUIDES]["patch"] = "19.2"
        with self.assertRaisesRegex(ValueError, "patches differ"):
            self.load()

    def test_first_full_day_uses_numeric_patch_and_still_excludes_a_mixed_older_day(self):
        games = self.source[OVERALL]["games"]
        games[-1]["day"] = 2
        with self.assertRaisesRegex(ValueError, "patches could not be matched"):
            self.load()
        self.source[GUIDES]["lastUpdated"] = "2026-12-03T15:00:00Z"
        self.assertEqual(self.load().patch, "19.1b")

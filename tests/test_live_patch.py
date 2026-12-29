import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import unittest
from unittest.mock import patch

from carousel_fixture import b_patch_source, patch_day_source
from companion.augment_capture import OfferReading
from companion.carousel_advice import Candidate, CarouselReading
from companion.item_bench import BenchReading
from companion.live_data import CACHE_SCHEMA, LiveCatalog, catalog_from_snapshot, load_catalog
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

    def test_item_grades_use_the_newest_list_per_category_and_set(self):
        assets = self.source["/api/assets/items"]["items"]
        radiant = "DA_JeweledGauntletRadiant"
        removed = "DA_GargoyleStoneplate_Radiant"
        artifact = "DA_Artifact_LichBane"
        assets.extend({"apiName": ident, "name": ident, "type": kind, "set": 19} for ident, kind in (
            (radiant, "radiants"), (removed, "radiants"), (artifact, "ornns")))
        self.source["/api/tierlist/items"] = {"items_tierlists": [
            {"set": 19, "type": "radiants", "updated": "2026-12-02T15:01:00Z", "tier": {"A": [radiant]}},
            {"set": 19, "type": "ornns", "updated": "2026-12-02T15:00:00Z", "tier": {"S": [artifact], "D": [removed]}},
            {"set": 19, "type": "radiants", "updated": "2026-12-01T15:00:00Z", "tier": {"B": [radiant, removed]}},
            {"set": 18, "type": "radiants", "updated": "2026-12-03T15:00:00Z", "tier": {"D": [radiant]}},
        ]}
        items = json.loads(self.load().carousel_snapshot)["items"]
        grades = {item["apiName"]: item.get("academyTier") for item in items}
        self.assertEqual([grades[ident] for ident in (radiant, removed, artifact)], ["A", None, "S"])

        del self.source["/api/tierlist/items"]
        items = json.loads(self.load().carousel_snapshot)["items"]
        self.assertTrue(all("academyTier" not in item for item in items))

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
        self.assertEqual(json.loads(with_traits.carousel_snapshot)["traits"], [{**arcanist, "breakpoints": [2, 4, 6]}])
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


    def test_patch_day_uses_explicit_meta_resolution_and_keeps_both_labels(self):
        self.source = patch_day_source()
        catalog = self.load()
        snapshot = json.loads(catalog.carousel_snapshot)
        self.assertEqual((snapshot["set"], snapshot["patch"], snapshot["academyPatch"]), (19, "19.2", "19.1c"))
        self.source[ITEMS].update(build_games=[], builds=[])
        self.assertEqual(self.load().patch, "19.2")
        # First minutes of a patch can have only old games in the overall window.
        games = self.source[OVERALL]["games"]
        games[:] = [row for row in games if row["patch"][0] != "19.2"]
        self.assertEqual(self.load().patch, "19.2")
        self.source[ITEMS]["resolved_patch"] = {"patch": "19.1", "b_patch_version": "c"}
        with self.assertRaisesRegex(ValueError, "patches differ"):
            self.load()

    def test_patch_day_rejects_an_older_patch_gap_and_provably_stale_guides(self):
        self.source = patch_day_source()
        page = self.source["/tierlist/comps/__data.json"]["nodes"][0]["data"]
        page[1] = "19.0"
        with self.assertRaisesRegex(ValueError, "patches differ"):
            self.load()
        page[1] = "19.1c"
        self.source[GUIDES]["lastUpdated"] = "2026-12-01T15:00:00Z"
        with self.assertRaisesRegex(ValueError, "guides are stale"):
            self.load()

    def test_saved_catalog_survives_restart_and_updates_only_when_data_changes(self):
        self.source = patch_day_source()
        tier = ("2-1", 2, "level", "S")
        self.source["/api/tierlist/augments"] = {"augments_tierlists": [
            {"set": 19, "stage": tier[0], "augmenttier": tier[1], "tier": {tier[-1]: [tier[2]]}}
        ]}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "cache/catalog.json"
            cache = LiveCatalog(self.load, cache_path=path)
            cache.refresh()
            original, status = cache.read()
            self.assertEqual(status, "live")
            stored = json.loads(path.read_bytes())
            self.assertEqual(stored["schemaVersion"], CACHE_SCHEMA)
            self.assertEqual(stored["augmentTiers"], [list(tier)])
            with patch("companion.live_data.save_catalog") as save:
                cache.refresh()
                save.assert_not_called()

            restarted = LiveCatalog(self.load, cache_path=path)
            catalog, status = restarted.read()
            self.assertEqual(status, "saved")
            self.assertEqual(catalog.fetched_at, stored["fetchedAt"])
            self.assertEqual(catalog.carousel_snapshot, original.carousel_snapshot)
            self.assertEqual(catalog.augment_tiers, original.augment_tiers)
            self.assertEqual(catalog.comps, original.comps)

            self.source[GUIDES]["guides"][0]["title"] = "Updated guide"
            with patch.object(Path, "replace", side_effect=OSError("Permission denied")):
                restarted.refresh()
            self.assertEqual(restarted.read()[1], "live")
            self.assertEqual(json.loads(path.read_bytes()), stored)
            self.assertEqual(list(path.parent.iterdir()), [path])

            restarted.refresh()
            self.assertNotEqual(json.loads(path.read_bytes()), stored)
            self.source[ITEMS]["tft_set"] = "TFTSet18"
            restarted.refresh()
            catalog, status = restarted.read()
            self.assertEqual(status, "saved")
            self.assertEqual(catalog.comps[0].name, "Updated guide")

    def test_no_corrupt_old_schema_or_older_set_cache_is_served(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "catalog.json"

            def offline():
                raise OSError("Offline")

            def check():
                loader = LiveCatalog(offline, cache_path=path)
                loader.refresh()
                self.assertEqual(loader.read(), (None, "unavailable"))

            check()
            loader = LiveCatalog(self.load, cache_path=path)
            loader.refresh()
            stored = json.loads(path.read_bytes())
            older = {**stored["snapshot"], "set": 17, "patch": "17.1"}
            for key in ("guides", "augments", "items", "champions"):
                older[key] = [{**row, "set": 17} for row in older[key]]
            self.assertEqual(catalog_from_snapshot(older, ()).game_set, 17)
            for invalid in (b"{", json.dumps({**stored, "schemaVersion": 0}).encode(),
                            json.dumps({**stored, "snapshot": older}).encode()):
                path.write_bytes(invalid)
                check()

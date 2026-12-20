import json
from pathlib import Path
import unittest

from carousel_fixture import b_patch_source
from companion.augment_advice import AugmentPlan, MatchContext, recommend
from companion.live_data import load_catalog


class AugmentParityTests(unittest.TestCase):
    def test_pinned_guide_verdicts_match_v1_with_the_same_inventory(self):
        fixture = json.loads(Path(__file__).with_name("fixtures").joinpath("v1_augments.json").read_text())
        source = b_patch_source()
        source["/api/assets/augments"]["augments"] = [
            dict(apiName=row["id"], name=row["name"], description=row["text"], tier=row["rarity"], stages=["2-1"], set=19)
            for row in fixture["augments"]
        ]
        guides = source["/api/tierlist/comps"]["guides"]
        for guide, other in zip(guides, ("implants", "workshop")):
            guide["augments"] = [{"apiName": other}]
        catalog = load_catalog(lambda host, path, **query: source[path])
        for row in fixture["cases"]:
            with self.subTest(case=row["label"]):
                selected = next(comp for comp in catalog.comps if comp.id == row["comp"])
                plan = AugmentPlan(tuple(row.get("owned", {}).items()), tuple(row.get("targets", selected.item_targets)),
                                   tuple(row.get("completed", ())), tuple(row.get("held", ())), row.get("urgent", False))
                result = recommend(tuple(row["offers"]), catalog, MatchContext("2-1"), selected, plan,
                                   rerollable=tuple(row.get("rerollable", (False, False, False))))
                self.assertEqual([offer["action"] for offer in result], row.get("liveActions", row["actions"]))

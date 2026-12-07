from dataclasses import replace
from time import perf_counter
import unittest

from carousel_fixture import CYBERNETIC_IMPLANTS, b_patch_source
from companion.augment_advice import MatchContext, recommend
from companion.augment_capture import OfferReading
from companion.live_data import LiveCatalog, load_catalog
from companion.service import Feed
from companion.state import Reading

IMPLANTS = CYBERNETIC_IMPLANTS["apiName"]
CAPS = "DA_DeadlierCaps"
MISMATCH = "Attack Damage is a poor fit for Dancin N Prancin Lillia (AP)."


def damage_fit_source():
    source = b_patch_source()
    source["/api/assets/champions"]["champions"].extend([
        {"apiName": "DA_Lillia19", "name": "Lillia", "cost": 1, "role": "Magic Tank", "set": 19},
        {"apiName": "DA_Neeko19", "name": "Neeko", "cost": 1, "role": "Magic Caster", "set": 19},
        {"apiName": "fixture-tank", "name": "Tank", "cost": 2, "role": "Attack Tank", "set": 19},
    ])
    source["/api/assets/augments"]["augments"].extend([
        CYBERNETIC_IMPLANTS,
        {"apiName": CAPS, "name": "Deadlier Caps", "set": 19, "tier": 2, "stages": ["2-1"],
         "description": "Gain a Rabadon's Deathcap. Rabadon's Deathcaps grant 1 Mana Regen and permanently gain 1% Ability Power whenever their holders score a takedown."},
    ])
    source["/api/tierlist/comps"]["guides"].extend([
        {"id": "lillia", "title": "Dancin N Prancin Lillia", "set": 19, "tier": "X", "style": "1-Cost Reroll",
         "isPublic": True, "mainChampion": {"apiName": "DA_Lillia19", "cost": 1},
         "mainAugment": {"apiName": IMPLANTS}, "augments": [{"apiName": "trade"}],
         "finalComp": [
             {"apiName": "DA_Lillia19", "items": ["DA_RabadonsDeathcap"]},
             {"apiName": "DA_Neeko19", "items": ["DA_SpearOfShojin", "DA_JeweledGauntlet"]},
             {"apiName": "fixture-tank", "items": ["DA_SunfireCape", "DA_SpiritVisage"]},
         ]},
        {"id": "zeri", "title": "Zeri Attack Carry", "set": 19, "tier": "A", "isPublic": True,
         "mainChampion": {"apiName": "DA_Zeri19", "cost": 5}, "mainAugment": {"apiName": CAPS},
         "augments": [{"apiName": IMPLANTS}], "finalComp": [{"apiName": "DA_Zeri19"}]},
    ])
    return source


class AugmentDamageFitTests(unittest.TestCase):
    def setUp(self):
        self.data = damage_fit_source()
        self.catalog = self.load()
        self.lillia = next(comp for comp in self.catalog.comps if comp.id == "lillia")
        self.zeri = next(comp for comp in self.catalog.comps if comp.id == "zeri")
        self.context = MatchContext("2-1", gold=10, hp=78, level=4)

    def load(self):
        return load_catalog(lambda host, path, **query: self.data[path])

    def test_ap_lillia_replay_skips_implants_and_names_only_other_fits(self):
        self.assertEqual(self.lillia.damage_type, "AP")
        live = LiveCatalog(lambda: self.catalog)
        live.refresh()
        feed = Feed(live)
        feed.set_capture("fixture")
        self.assertTrue(feed.set_comp("lillia"))
        offer = OfferReading("2-1", self.catalog.patch, (IMPLANTS, "trade", "gold"))
        hud = {"gold": Reading(10, .99), "hp": Reading(78, .99), "level": Reading(4, .99), "stage": Reading("2-1", .99)}
        feed.update(hud, perf_counter(), offer=offer)
        implants, compatible, _ = feed.read()["augment"]["offers"]
        self.assertEqual(implants["action"], "skip")
        self.assertEqual(implants["reason"], MISMATCH)
        self.assertEqual(implants["comps"], [{"name": "Zeri Attack Carry", "tier": "A"}])
        self.assertEqual(compatible["action"], "take")
        popup = feed.read()["augment"]["popup"]
        self.assertFalse(popup["offers"][0]["fitsSelected"])
        self.assertEqual(popup["verdict"], {"action": "take", "name": "Trade Sector"})

    def test_ad_carry_skips_ap_item_augment_even_if_academy_features_it(self):
        self.assertEqual(self.zeri.damage_type, "AD")
        caps, implants, _ = recommend((CAPS, IMPLANTS, "gold"), self.catalog, self.context, self.zeri)
        self.assertEqual(caps["action"], "skip")
        self.assertEqual(caps["reason"], "Ability Power is a poor fit for Zeri Attack Carry (AD).")
        self.assertEqual(implants["action"], "take")

    def test_only_compatible_same_rarity_reroll_targets_are_named(self):
        selected = replace(self.lillia, listed=(CAPS,))
        offers = (IMPLANTS, "epoch", "trade")
        row = recommend(offers, self.catalog, self.context, selected)[0]
        self.assertEqual(row["action"], "reroll")
        self.assertEqual(row["reason"], MISMATCH + " Reroll for a chance at Deadlier Caps.")
        selected = replace(self.zeri, featured=CAPS, listed=())
        row = recommend(("epoch", "epochplus", "trade"), self.catalog, self.context, selected)[0]
        self.assertEqual(row["action"], "skip")

    def test_mixed_grants_secondary_gains_and_ap_requirements_are_not_vetoed(self):
        original = next(a for a in self.catalog.augments if a.id == CAPS)
        for text in ("Your champions gain 10% Attack Damage and Ability Power.",
                     "Your team gains 5 Ability Power. Gain 20 gold.",
                     "Gain Mana Regen if the holder has 110% Ability Power."):
            with self.subTest(text=text):
                catalog = replace(self.catalog, augments=(replace(original, description=text),))
                row = recommend((CAPS, None, None), catalog, self.context, self.zeri)[0]
                self.assertEqual(row["action"], "take")

    def test_hybrid_comp_and_any_comp_do_not_get_the_selected_comp_veto(self):
        lillia = next(g for g in self.data["/api/tierlist/comps"]["guides"] if g["id"] == "lillia")
        lillia["finalComp"].append({"apiName": "DA_Zeri19", "items": ["DA_Deathblade", "DA_LastWhisper"]})
        catalog = self.load()
        hybrid = next(comp for comp in catalog.comps if comp.id == "lillia")
        self.assertIsNone(hybrid.damage_type)
        for selected in (None, hybrid):
            row = recommend((IMPLANTS, None, None), catalog, self.context, selected)[0]
            self.assertEqual(row["action"], "take")

from dataclasses import replace
import unittest

from companion.augment_advice import AugmentPlan, MatchContext, evaluate, offer_verdict, recommend
from companion.live_data import Augment, Catalog, Champion, Comp, Item


class BoardTransformTests(unittest.TestCase):
    def setUp(self):
        self.recomb = Augment("DA_Recombobulator", "Recombobulator",
                              "Champions on your board permanently transform into random champions 1 cost tier higher (max 5). "
                              "Gain 2 Magnetic Removers and 3 free rerolls.", ("3-2",), 1)
        fighter = Augment("DA_FighterApprentice", "Fighter Apprentice",
                          "Gain Sparring Gloves. After 3 player combats, gain a Chain Vest.", ("3-2",), 1)
        bag = Augment("DA_SmallGrabBag", "Small Grab Bag", "Gain 2 random item components.", ("3-2",), 1)
        alternative = Augment("DA_MarksmanApprentice", "Marksman Apprentice", "Gain a Recurve Bow.", ("3-2",), 1)
        glove = Item("glove", "Sparring Gloves", "components")
        sword = Item("sword", "B.F. Sword", "components")
        edge = Item("edge", "Infinity Edge", "completed", (glove.id, sword.id))
        carry = Champion("DA_Renekton19", "Renekton", 2)
        self.guide = Comp("lifeguard", "lifeguard", "Lifeguard on Duty Renekton", "X", "2-Cost Reroll",
                          "DA_Renekton19_HeroAugment", (alternative.id,), item_targets=(edge.id,), carry=carry.id)
        self.catalog = Catalog("19.1b", 19, (self.recomb, fighter, bag, alternative), (self.guide,), (carry,), (glove, sword, edge),
                               augment_tiers=tuple(("3-2", 1, row.id, tier)
                                                   for row, tier in zip((self.recomb, fighter, bag), "BAS")))
        self.context = MatchContext("3-2", gold=25, hp=78, level=6)

    def test_reported_triple_takes_the_gloves_and_explains_the_board_loss(self):
        ids = tuple(row.id for row in self.catalog.augments[:3])
        rows = recommend(ids, self.catalog, self.context, self.guide)
        self.assertEqual([(row["action"], row["tier"]) for row in rows], [("skip", "B"), ("take", "A"), ("skip", "S")])
        self.assertTrue(rows[0]["boardTransform"])
        self.assertFalse(rows[0]["fallbackPick"])
        self.assertEqual(rows[0]["comps"], [])
        self.assertEqual(rows[0]["reason"], "Replaces your board — you’d lose the Renekton you’ve built.")
        self.assertIn("Sparring Gloves helps finish", rows[1]["reason"])
        self.assertEqual(offer_verdict(rows), {"action": "take", "name": "Fighter Apprentice"})
        reroll = recommend(ids, self.catalog, self.context, self.guide, rerollable=(True, True, True))
        self.assertEqual(offer_verdict(reroll), {"action": "reroll", "name": "Recombobulator"})
        self.assertNotEqual(reroll[0]["action"], "take")

    def test_replacement_clause_vetoes_before_all_rewards_and_academy_fit(self):
        grants = "Gain Sparring Gloves, 30 gold, 4 XP, 40% Attack Speed and 10 free rerolls."
        clone = replace(self.recomb, id="other-board-effect", name="New Recruits",
                        description=f"{grants} Replace every champion on your board with a higher-cost champion.")
        guide = replace(self.guide, featured=clone.id)
        catalog = replace(self.catalog, augments=(clone, *self.catalog.augments), comps=(guide,))
        urgent = replace(self.context, hp=40, gold=1, level=4)
        self.assertGreater(evaluate(replace(clone, description=grants), {clone.id}, guide, urgent, catalog, AugmentPlan()).points, 4)
        for selected in (guide, None):
            fit = evaluate(clone, {clone.id}, selected, urgent, catalog, AugmentPlan())
            self.assertTrue(fit.board_transform)
            self.assertEqual((fit.points, fit.academy, fit.live_bonus), (0, 0, 0))
            self.assertEqual(len(fit.reasons), 1)

    def test_no_fit_and_all_vetoes_pass_and_vetoes_are_never_reroll_targets(self):
        other = tuple(replace(self.recomb, id=key, name=key) for key in ("replace", "swap"))
        with_target = replace(self.catalog, augments=(self.recomb, *other, self.catalog.augments[-1]))
        rows = recommend((self.recomb.id, "replace", "swap"), with_target, self.context, self.guide,
                         rerollable=(True, False, False))
        self.assertTrue(all(row["boardTransform"] and not row["fallbackPick"] for row in rows))
        self.assertEqual(offer_verdict(rows), {"action": "reroll", "name": "Recombobulator"})
        for offers in (other, tuple(replace(row, description="Gain a Training Dummy.") for row in other)):
            catalog = replace(self.catalog, augments=(self.recomb, *offers))
            rows = recommend(tuple(row.id for row in catalog.augments), catalog, self.context, self.guide)
            self.assertTrue(all(row["action"] == "skip" and not row["fallbackPick"] for row in rows))
            self.assertEqual(offer_verdict(rows), {"action": "pass"})
            false_pick = {**rows[0], "action": "take", "fallbackPick": True}
            self.assertEqual(offer_verdict([false_pick, *rows[1:]]), {"action": "pass"})
        guide = replace(self.guide, listed=(self.recomb.id,))
        catalog = replace(self.catalog, augments=(self.recomb, *offers, replace(offers[0], id="extra", name="Extra")), comps=(guide,))
        rows = recommend(("replace", "swap", "extra"), catalog, self.context, guide)
        self.assertEqual(offer_verdict(rows), {"action": "pass"})

    def test_single_unit_items_and_temporary_transforms_keep_their_rules(self):
        for clause in ("Your strongest champion permanently transforms into a dragon.",
                       "Replace the items on your board with random items.",
                       "Your champions transform into dragons for this combat."):
            with self.subTest(clause=clause):
                augment = replace(self.recomb, description=f"{clause} Gain 3 free rerolls.")
                fit = evaluate(augment, set(), self.guide, self.context, self.catalog)
                self.assertFalse(fit.board_transform)
                self.assertEqual(fit.points, 5)

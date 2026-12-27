"""Labeled fixtures for recommendation inputs, carousel artwork, and live feed expiry."""

from collections import Counter
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
from time import perf_counter
import unittest
from unittest.mock import patch

from PIL import Image, ImageEnhance

from companion.augment_capture import OfferReading
from companion.carousel_advice import Candidate, CarouselReading, OpenerLoot, carousel_state, component_priority, odds_reach
from companion.carousel_capture import ArtMatcher, CarouselReader, HeldAugmentReader, artwork
from companion.capture import CaptureWorker
from companion.comp_recommendation import MatchEvidence, comp_state, component_fit, emblem_fit, level_roll, rank_comps
from companion.hud import Layout, Observation
from companion.item_bench import BenchReading
from companion.live_data import Augment, Catalog, Champion, Comp, Item, LiveCatalog
from companion.plan_view import pinned_plan
from companion.service import Feed
from companion.shop import ShopReading, ShopSlot
from companion.state import FIELDS, ConfirmReadings, Reading

FIXTURES = Path(__file__).with_name("fixtures")
SWORD = "DA_Component_BFSword"
TEAR = "DA_Component_TearOfTheGoddess"
BOW = "DA_Component_RecurveBow"
ROD = "DA_Component_NeedlesslyLargeRod"
GLOVE = "DA_Component_SparringGloves"
KEY = "DA_18_FOURcing"


def fixture():
    return json.loads((FIXTURES / "decision_catalog.json").read_text())


def catalog():
    source = json.loads((FIXTURES / "item_bench_catalog.json").read_text())
    items = tuple(Item(row["apiName"], row["name"], row["type"], tuple(row.get("composition", ())))
                  for row in source["items"])
    comps = tuple(Comp(row["id"], "", row["name"], row["tier"], row["style"],
                       KEY if row["id"] in ("rock", "hero") else None, (),
                       frozenset((row["carry"],)), tuple(row["items"]),
                       frozenset((row["carry"],)), gate=("augment", row["gate"]) if "gate" in row else None)
                  for row in fixture()["rows"])
    augments = (Augment(KEY, "FOURcing", "Gain a random 4-cost champion.", (), 3),)
    champs = (Champion("DA_19_Ahri", "Ahri", 4), Champion("DA_Annie19", "Annie", 2),
              Champion("DA_Zeri19", "Zeri", 5))
    return Catalog("19.1", 19, augments, comps, champs, items)


def evidence(**updates):
    state = MatchEvidence("4-2", 25, 80, 7)
    return replace(state, **updates)


def draw_art(frame, group, ident, left, top, size):
    with Image.open(BytesIO(artwork()[group][ident])) as source:
        image = source.convert("RGB").resize((size, size), Image.Resampling.BICUBIC)
    frame.paste(image, (left, top))


def carousel_frame(size, scale=1.0, move=0, removed=()):
    width, height = size
    unit = height / 1080
    origin = (width - 1920 * unit) / 2
    image = Image.new("RGB", size, "#302444")
    side = round(32 * unit * scale)
    for item, champion, left, top in fixture()["carousel"]:
        if item in removed:
            continue
        x, y = round(origin + (left + move) * unit), round(top * unit)
        draw_art(image, "items", item, x, y, side)
        if champion:
            draw_art(image, "portraits", champion, x + side + round(4 * unit), y, side)
    return image


class DecisionTests(unittest.TestCase):
    def test_manually_selected_lower_tiers_keep_default_recommendation_order(self):
        live = catalog()
        inputs = evidence(components=((ROD, 2),))
        defaults, _ = comp_state(live, inputs, None)
        for tier in ("C", "D"):
            with self.subTest(tier=tier):
                chosen = replace(live.comps[0], id=f"manual-{tier}", tier=tier)
                with_choice = replace(live, comps=(*live.comps, chosen))
                result, goal = comp_state(with_choice, inputs, chosen)
                self.assertEqual(goal, chosen)
                self.assertEqual(result["pinned"]["tier"], tier)
                self.assertIsNone(result["pinned"]["rank"])
                self.assertEqual(result["top"], defaults["top"])

    def test_pinned_queue_reserves_components_and_offers_similar_pivots(self):
        live = catalog()
        comp = replace(live.comps[0], item_targets=("shojin", "shojin"),
                       target_holders=("DA_19_Ahri", "DA_19_Ahri"))
        items = (*live.items,
                 Item("shojin", "Shojin", "craftables", (SWORD, TEAR), ("AD", "mana")),
                 Item("helm", "Helm", "craftables", (ROD, TEAR), ("mana",)),
                 Item("other", "Other", "craftables", (ROD, ROD), ("armor",)))
        plan = pinned_plan(replace(live, comps=(comp,), items=items), comp, ((SWORD, 1), (TEAR, 1), (ROD, 1)), True)
        self.assertEqual([row["ready"] for row in plan["queue"]], [True, False])
        self.assertEqual([[row["id"] for row in item["pivots"]] for item in plan["queue"]], [["helm"], ["helm"]])
        self.assertEqual([item["pivots"][0]["craftable"] for item in plan["queue"]], [True, False])

    def test_v1_ranking_reference_on_shared_inputs(self):
        live = catalog()
        cases = json.loads((FIXTURES / "v1_rankings.json").read_text())
        for case in cases:
            with self.subTest(owned=case["owned"], held=case["held"]):
                shared = MatchEvidence(components=tuple(case["owned"].items()),
                                       held=tuple(("4-2", ident) for ident in case["held"]))
                ranked = [[row.comp.id, row.fit, row.bonus, row.score] for row in rank_comps(live, shared) if not row.blocked]
                self.assertEqual(ranked, case["ranked"])

    def test_effective_score_moves_with_components_shop_augments_and_tie_break(self):
        live = catalog()
        self.assertEqual(rank_comps(live, evidence())[0].comp.id, "fast")
        base = evidence(components=((ROD, 2),))
        rows = rank_comps(live, base)
        self.assertEqual(rows[0].comp.id, "fast")
        ranked = rank_comps(live, replace(base, shop=("DA_Annie19",)))
        top = ranked[0]
        self.assertEqual(top.comp.id, "rock")
        self.assertEqual((top.fit, top.bonus, top.score), (13, 12, 25))
        self.assertIn("Annie in shop", top.driver)
        self.assertIn("Rabadon's Deathcap", top.driver)
        # An exact effective-score tie yields to the higher fit.
        tie_catalog = replace(live, comps=(live.comps[0], replace(live.comps[1], core_units=frozenset())))
        self.assertEqual(rank_comps(tie_catalog, replace(base, shop=("DA_Annie19",)))[0].comp.id, "rock")
        self.assertEqual(rank_comps(tie_catalog, replace(base, shop=("DA_Annie19",)))[0].score, 24)
        offered = evidence(offered=("4-2", (KEY,)))
        offer_ranking = rank_comps(live, offered)
        self.assertEqual(offer_ranking[0].comp.id, "rock")
        self.assertIn("FOURcing", offer_ranking[0].driver)
        self.assertTrue(next(row for row in offer_ranking if row.comp.id == "hero").blocked)
        held = rank_comps(live, replace(offered, offered=None, held=(("4-2", KEY),)))
        unlocked = next(row for row in held if row.comp.id == "hero")
        self.assertEqual((unlocked.blocked, unlocked.bonus, unlocked.fit), (False, 12, 28))

    def test_v1_component_beam_and_emblem_caps_allocate_physical_copies(self):
        live = catalog()
        index = {item.id: item for item in live.items}
        score, used, ready = component_fit(index, live.comps[1].item_targets, Counter({ROD: 2}))
        self.assertEqual((score, used, ready), (10, (ROD, ROD), ("DA_RabadonsDeathcap",)))
        self.assertEqual(emblem_fit(80, 25), (40, 8))
        emblem1 = Item("academy", "Academy Emblem", "emblems", (ROD, GLOVE))
        emblem2 = Item("flex", "Flex Emblem", "emblems", (SWORD, TEAR))
        comp = replace(live.comps[1], item_targets=("academy", "academy"), primary_emblems=frozenset(("academy",)),
                       flex_emblems=frozenset(("flex",)))
        spec = replace(live, items=(*live.items, emblem1, emblem2), comps=(comp,))
        parts = evidence(components=((ROD, 2), (GLOVE, 2), (SWORD, 1), (TEAR, 1)))
        row = rank_comps(spec, parts)[0]
        self.assertEqual((row.primary_emblem, row.flex_emblem), (40, 8))
        self.assertIn("Can craft Academy Emblem", row.driver)

    def test_economy_health_stage_and_no_action_on_stale_inputs(self):
        live = catalog()
        parts = ((ROD, 2),)
        rich = evidence(components=parts, gold=55, level=8)
        poor = replace(rich, gold=10)
        self.assertGreater(rank_comps(live, rich)[0].score, rank_comps(live, poor)[0].score)
        bleed = replace(poor, hp=35)
        self.assertEqual(rank_comps(live, bleed)[0].comp.id, "rock")
        self.assertEqual(rank_comps(live, replace(bleed, stage="2-2", hp=70))[0].comp.id, "rock")
        self.assertEqual(rank_comps(live, replace(bleed, stage="4-2", hp=70))[0].comp.id, "fast")
        self.assertEqual(level_roll(evidence(gold=14), live.comps[0])["action"], "level")
        self.assertEqual(level_roll(evidence(gold=3), live.comps[0])["action"], "save")
        self.assertEqual(level_roll(evidence(hp=35, gold=2), live.comps[1])["action"], "roll")
        self.assertEqual(level_roll(evidence(hp=35, gold=1), live.comps[1])["action"], "save")
        self.assertEqual(level_roll(evidence(gold=52), live.comps[1])["action"], "roll")
        for missing in ("gold", "hp", "level", "stage"):
            with self.subTest(missing=missing):
                partial = evidence(**{missing: None})
                self.assertNotEqual(level_roll(partial, live.comps[0])["action"], "unavailable")
                self.assertEqual(comp_state(live, partial, None)[0]["status"], "ready")

    def test_pinned_standing_and_best_alternative_have_an_explicit_gap(self):
        live = catalog()
        result, chosen = comp_state(live, evidence(components=((ROD, 2),)), live.comps[0])
        self.assertEqual(chosen.id, "fast")
        self.assertEqual(result["pinned"]["rank"], 1)
        self.assertEqual(result["alternative"]["id"], "rock")
        self.assertIn("2 more fit points", result["alternative"]["change"])
        unpinned, chosen = comp_state(live, MatchEvidence(), None)
        self.assertEqual((unpinned["top"], chosen), ([], None))

    def test_bag_is_last_tie_break_and_source_history_needs_opener(self):
        live = catalog()
        fast = live.comps[0]
        untracked = component_priority(live, fast, (), (), "2-4")
        self.assertEqual([r["id"] for r in untracked[:2]], [SWORD, TEAR])
        tracked = component_priority(live, fast, (), ((TEAR, 2),), "2-4")
        self.assertEqual([r["id"] for r in tracked[:2]], [TEAR, SWORD])
        ready = component_priority(live, fast, ((TEAR, 1),), ((TEAR, 2),), "2-4")
        self.assertEqual((ready[0]["id"], ready[0]["finishes"]), (SWORD, ["Spear of Shojin"]))
        history = OpenerLoot()
        opener = [(0, "1-1", ()), (1, "1-2", ()), (2, "1-2", ((TEAR, 1),)),
                  (3, "1-3", ((TEAR, 1),)), (4, "1-4", ((TEAR, 1),)), (5, "1-4", ((TEAR, 2),))]
        for time, stage, owned in opener:
            history.record(stage, time, owned)
        self.assertEqual(history.snapshot(), ())
        history.record("2-1", 6, None)
        history.record("2-4", 15, ((TEAR, 3),))
        self.assertEqual(history.snapshot(), ((TEAR, 2),))
        interrupted = OpenerLoot()
        for time, stage, owned in opener:
            interrupted.record(stage, time, owned)
        interrupted.record("2-1", 11, None)
        self.assertEqual(interrupted.snapshot(), ())
        missing = OpenerLoot()
        missing.record("1-3", 1, ((TEAR, 3),))
        self.assertEqual(missing.snapshot(), ())


class CarouselTests(unittest.TestCase):
    def hyperpop_replay(self):
        fixture = json.loads((FIXTURES / "hyperpop_carousel.json").read_text())
        g = fixture["goal"]
        comp = Comp(g["id"], "", g["name"], g["tier"], g["style"], None, (),
                    item_targets=tuple(g["targets"]), target_holders=tuple(g["holders"]),
                    component_priorities=tuple(g["preference"]))
        items = tuple(Item(row["id"], row["name"], row["kind"], tuple(row["recipe"])) for row in fixture["items"])
        return fixture, replace(catalog(), comps=(comp,), items=items), comp

    def test_hyperpop_matches_deployed_v1_with_neutral_odds(self):
        fixture, live, comp = self.hyperpop_replay()
        cloak = "DA_Component_NegatronCloak"
        read = CarouselReading(live.patch, "2-4", (Candidate(cloak, None, .4, .5), Candidate(TEAR, None, .6, .5)))
        current = MatchEvidence(stage="2-4", components=tuple(fixture["owned"].items()))
        result = carousel_state(live, comp, read, current, True, (), (TEAR,))
        self.assertEqual([row["id"] for row in result["priority"]], fixture["v1Order"])
        self.assertEqual([row["needed"] for row in result["priority"]], fixture["v1Needs"])
        self.assertEqual((comp.item_targets[0], result["pick"]["itemId"]), ("DA_GargoyleStoneplate", cloak))
        self.assertNotIn("pickReason", result)

    def test_hyperpop_odds_are_bounded_by_queue_bag_and_remaining_rounds(self):
        fixture, live, comp = self.hyperpop_replay()
        cloak = "DA_Component_NegatronCloak"
        comp = replace(comp, item_targets=("DA_GargoyleStoneplate", "DA_GuinsoosRageblade", "DA_SpiritVisage"))
        reading = CarouselReading(live.patch, "2-4", (Candidate(cloak, None, .4, .5), Candidate(TEAR, None, .6, .5)))
        current = MatchEvidence(stage="2-4", components=tuple(fixture["owned"].items()))
        undisputed = carousel_state(live, comp, reading, current, True, ())
        self.assertEqual(undisputed["priority"][0]["id"], cloak)
        favored = carousel_state(live, comp, reading, current, True, ((TEAR, 1),))
        self.assertEqual(favored["priority"][0]["id"], TEAR)
        self.assertEqual(favored["pick"]["itemId"], TEAR)
        self.assertIn("Negatron Cloak hasn’t dropped yet", favored["pickReason"])
        no_tear = replace(reading, candidates=reading.candidates[:1])
        fallback = carousel_state(live, comp, no_tear, current, True, ((TEAR, 1),))
        self.assertEqual(fallback["pick"]["itemId"], cloak)
        self.assertNotIn("pickReason", fallback)
        for stage, bag, bench in ((None, ((TEAR, 1),), True), ("?", ((TEAR, 1),), True),
                                  ("2-4", ((cloak, 1), (TEAR, 1)), True),
                                  ("2-4", ((cloak, 1),), True), ("3-4", ((TEAR, 1),), True),
                                  ("5-4", ((TEAR, 1),), True), ("2-4", ((TEAR, 1),), False)):
            with self.subTest(stage=stage, bag=bag, bench=bench):
                # With no inventory evidence, Vest and Cloak share the first recipe.
                snap = carousel_state(live, comp, reading, replace(current, stage=stage), bench, bag)
                self.assertEqual(snap["pick"]["itemId"], cloak)
                if bench:
                    self.assertEqual(snap["priority"][0]["id"], cloak)
                self.assertNotIn("pickReason", snap)
        self.assertGreater(odds_reach("2-3"), odds_reach("2-4"))
        self.assertGreater(odds_reach("2-4"), odds_reach("2-7"))
        self.assertEqual(odds_reach("5-4"), 0)

    def test_ultrawide_matches_moving_art_without_guessing_missing_portraits(self):
        live = catalog()
        for size, scale in (((1920, 1080), 1.0), ((3440, 1440), 1.15)):
            with self.subTest(size=size, scale=scale):
                reader = CarouselReader()
                layout = Layout("Full frame", (0, 0, *size), scale)
                before = carousel_frame(size, scale)
                initial = reader.read(before, layout, live, "2-4", False, 1.0)
                self.assertTrue(initial.candidates)
                self.assertFalse(any(row.item for row in initial.candidates))
                after = carousel_frame(size, scale, move=16)
                chosen = reader.read(after, layout, live, "2-4", False, 1.6)
                found = {row.item: row.champion for row in chosen.candidates if row.item}
                self.assertEqual(found, {BOW: "DA_19_Ahri", SWORD: "DA_Annie19", TEAR: None}, chosen)
                self.assertIsNone(reader.read(after, layout, live, "2-5", True, 2.2))

    def test_ambiguous_art_is_unread_and_offered_augment_requires_visible_held_icon(self):
        templ = artwork()["items"][BOW]
        with Image.open(BytesIO(templ)) as original:
            self.assertIsNone(ArtMatcher({BOW: templ, SWORD: templ}).identify(original)[0])
        live = catalog()
        frame = Image.new("RGB", (1920, 1080), "#384253")
        layout = Layout("Full frame", (0, 0, *frame.size))
        reader = HeldAugmentReader()
        offer = OfferReading("2-1", live.patch, (KEY, None, None))
        self.assertEqual(reader.observe(frame, layout, live, "2-1", offer, 0, True), ())
        self.assertEqual(reader.observe(frame, layout, live, "2-2", None, .7, True), ())
        draw_art(frame, "augments", KEY, 493, 229, 36)
        self.assertEqual(reader.observe(frame, layout, live, "2-2", None, 1.4, True), ())
        held = reader.observe(frame, layout, live, "2-2", None, 2.1, True)
        self.assertEqual(held, (("2-1", KEY),))

    def test_carousel_preparation_and_pick_use_guide_order_without_a_tray(self):
        live = catalog()
        comp = live.comps[0]
        current = evidence(components=((TEAR, 1),))
        reading = CarouselReading(live.patch, "4-4", (Candidate(BOW, None, .4, .3),
                                                      Candidate(SWORD, None, .5, .4)))
        prep = carousel_state(live, comp, None, current, True, ())
        self.assertEqual((prep["status"], prep["pick"], prep["priority"][0]["id"]), ("prep", None, SWORD))
        active = carousel_state(live, comp, reading, current, True, ())
        self.assertEqual((active["status"], active["pick"]["itemId"], active["pick"]["champion"]),
                         ("active", SWORD, None))
        unknown_bench = carousel_state(live, comp, reading, current, False, ())
        self.assertEqual(unknown_bench["pick"]["itemId"], SWORD)
        self.assertEqual(unknown_bench["priorityBasis"], "guide-order")
        self.assertTrue(all(row["needed"] is None for row in unknown_bench["priority"]))

    def test_ring_fast_path_removes_taken_item_and_updates_position_without_full_hud(self):
        live = catalog()
        source = LiveCatalog(lambda: live)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        plan = {"id": "fast", "match": 0, "components": {}, "queue": None, "completed": [], "componentPins": [TEAR]}
        self.assertTrue(feed.set_plan({**plan, "queue": [["DA_SpearOfShojin", ""]]}))
        reader = CaptureWorker(feed)
        reader.carousel_reader = CarouselReader()
        size = (3440, 1440)
        layout = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440), 1.15)
        full_ocr = []

        def observe(_):
            full_ocr.append(True)
            return Observation(layout, {}, dict.fromkeys(FIELDS, Reading()), [], "2-4")

        hud = SimpleNamespace(observe=observe, read_stage=lambda _: Reading("2-4"), ocr=None)
        votes = ConfirmReadings()
        for offset in (0, 10):
            reader.analyze(hud, votes, carousel_frame(size, 1.15, offset, (BOW,)), perf_counter())
        first = feed.read()["carousel"]
        self.assertEqual(first["pick"]["itemId"], TEAR)
        self.assertEqual([row["itemId"] for row in first["alternatives"]], [SWORD])
        reader.analyze(hud, votes, carousel_frame(size, 1.15, 24, (BOW, TEAR)), perf_counter())
        next_pick = feed.read()["carousel"]
        self.assertEqual(next_pick["pick"]["itemId"], SWORD)
        self.assertEqual(next_pick["missingFirst"], "Tear of the Goddess")
        self.assertEqual([row["itemId"] for row in next_pick["candidates"]], [SWORD])
        self.assertGreater(next_pick["pick"]["x"], first["alternatives"][0]["x"])
        self.assertEqual(len(full_ocr), 1)
        self.assertTrue(feed.diagnostics()["ringOnly"])
        reader.analyze(hud, votes, carousel_frame(size, 1.15, removed=(BOW, TEAR, SWORD)), perf_counter())
        self.assertTrue(feed.read()["carousel"]["fresh"])
        self.assertEqual(feed.read()["carousel"]["candidates"], [])

    def test_feed_expiration_and_live_source_failure_clear_decisions_and_picks(self):
        live = catalog()
        source = LiveCatalog(lambda: live)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        self.assertTrue(feed.set_comp("fast"))
        hud = {field: Reading() for field in FIELDS}
        hud.update(gold=Reading(25, 1), hp=Reading(72, 1), level=Reading(7, 1), stage=Reading("4-4", 1))
        bench = BenchReading(live.patch, ((TEAR, 1),), .97, 0)
        reading = CarouselReading(live.patch, "4-4", (Candidate(SWORD, "DA_Annie19", .5, .4),))
        shop = ShopReading(live.patch, (ShopSlot(live.champions[1], .95),) + (ShopSlot(),) * 4)
        now = perf_counter()
        feed.update(hud, now, bench=bench, carousel=reading, shop=shop)
        snap = feed.read()
        self.assertEqual(snap["carousel"]["pick"]["itemId"], SWORD)
        self.assertEqual(snap["compRecommendation"]["pinned"]["id"], "fast")
        with patch("companion.service.perf_counter", return_value=now + 3):
            stale = feed.read()
        self.assertIsNone(stale["carousel"]["pick"])
        self.assertEqual(stale["compRecommendation"]["tempo"]["action"], "unavailable")
        with patch.object(source, "_load", side_effect=OSError("offline")):
            source.refresh()
        failed = feed.read()
        self.assertEqual(failed["carousel"]["status"], "unavailable")
        self.assertEqual(failed["compRecommendation"]["top"], [])

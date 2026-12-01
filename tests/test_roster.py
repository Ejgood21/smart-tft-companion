"""Roster tests use controlled labels and unlabeled stock-style badges."""

from dataclasses import replace
import json
from pathlib import Path
from time import perf_counter
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from companion.augment_advice import MatchContext, evaluate
from companion.augment_capture import OfferReading
from companion.board_capture import BoardReader, CELLS, match_unit
from companion.capture import CaptureWorker
from companion.hud import HudReader, Layout
from companion.live_data import Augment, Catalog, Champion, Comp, LiveCatalog, Trait, load_catalog
from companion.roster import BENCH_SLOTS, BOARD_SLOTS, RosterReading, UnitSlot, native_traits, owned_units
from companion.service import Feed
from companion.shop import ShopReading, ShopSlot, shop_state
from companion.state import ConfirmReadings, FIELDS, Reading

FIXTURES = Path(__file__).with_name("fixtures")
STAR_COLORS = ("#dfa063", "#b5e7f7", "#ffe747")


def fixture():
    return json.loads((FIXTURES / "roster_catalog.json").read_text())


def catalog():
    data = fixture()
    champions = tuple(Champion(**{**c, "traits": tuple(map(tuple, c["traits"]))}) for c in data["champions"])
    traits = tuple(Trait(row["id"], row["name"], tuple(row["breakpoints"])) for row in data["traits"])
    line = Comp("line", "", "Fixture Line", "S", "", None, (), frozenset(c.id for c in champions[:3]))
    augment = Augment("armored", "Armored Allies", "Your team gains 20 Armor.", ("2-1",), 2)
    return Catalog("19.1", 19, (augment,), (line,), champions, traits)


def arena(size, roster, labels=True, scale=1.0):
    champions = {c.id: c for c in catalog().champions}
    with Image.open(FIXTURES / "standard.png") as hud:
        full = hud.resize(size, Image.Resampling.BICUBIC).convert("RGB")
    unit = size[1] / 1080
    h = size[1]
    left = round((size[0] - 1920 * unit) / 2)
    draw = ImageDraw.Draw(full)
    font = ImageFont.load_default(size=round(19 * unit))
    draw.rectangle((left + round(340 * unit), round(260 * unit),
                    left + round(1470 * unit), min(h - 1, round(756 * unit))), fill="#3c3a34")
    factor = unit * scale
    for index, ident, stars in roster:
        cx, cy = CELLS[index]
        x = left + round(cx * unit - 32 * factor)
        y = round(cy * unit)
        def rect(offsets, color):
            a, b, c, d = offsets
            draw.rectangle((x + round(a * factor), y + round(b * factor),
                            x + round(c * factor), y + round(d * factor)), fill=color)
        rect((-16, -4, 65, 8), "#031323")
        rect((-10, -1, -5, 5), STAR_COLORS[stars - 1])
        rect((0, 0, 63, 2), "#10fd10")
        rect((0, 3, 63, 4), "#015601")
        if labels:
            draw.text((left + round(cx * unit), y - round(18 * unit)), champions[ident].name,
                      font=font, anchor="mm", fill="#f9f3e9")
    return full


def reading(rows, live_catalog):
    slots = [UnitSlot() for _ in range(BOARD_SLOTS + BENCH_SLOTS)]
    champions = {champion.id: champion for champion in live_catalog.champions}
    for index, ident, stars in rows:
        slots[index] = UnitSlot(champions[ident], stars, .95, True)
    return RosterReading(live_catalog.patch, tuple(slots))


class RosterTests(unittest.TestCase):
    def test_ambiguous_labels_and_unknown_glyph_edits_abstain(self):
        champs = catalog().champions
        for name, confidence, expected in (
            ("Ann1e", .94, "Annie"), ("  ANNIE ", .93, "Annie"), ("Ann1e", .81, None),
            ("Anne", .99, None), ("AKALl", .99, None), ("Akali", .99, None), ("Jinx", .61, None),
        ):
            with self.subTest(name=name):
                unit = match_unit(name, confidence, champs)
                self.assertEqual(unit.name if unit else None, expected)

    def test_live_academy_roles_native_contributions_and_breakpoints(self):
        source = json.loads((FIXTURES / "augment_sources.json").read_text())
        source["/api/assets/champions"]["champions"][0].update(
            role="Magic Tank", traitContributions={"DA_FixtureTrait": 2, "inactive": 0})
        live = load_catalog(lambda host, path, **query: source[path])
        self.assertEqual(live.champions[0].role, "Magic Tank")
        self.assertEqual(live.champions[0].traits, (("DA_FixtureTrait", 2),))
        self.assertEqual(live.traits[0].breakpoints, (2, 4))

    def test_board_ocr_two_frame_gate_and_locations(self):
        live = catalog()
        hud = HudReader()
        self.addCleanup(hud.close)
        for size, scale in (((1920, 1080), 1.0), ((3440, 1440), 1.15)):
            with self.subTest(size=size, scale=scale):
                layout = Layout("Full frame", (0, 0, *size), scale)
                scanner = BoardReader(hud.ocr)
                sample = arena(size, fixture()["initial"], scale=scale)
                self.assertFalse(owned_units(scanner.read(sample, layout, live, 0.0, True), live))
                confirmed = scanner.read(sample, layout, live, .6, True)
                actual = [(i, slot.champion.id, slot.stars) for i, slot in enumerate(confirmed.slots) if slot.champion]
                self.assertEqual(actual, [tuple(row) for row in fixture()["initial"]], scanner.last_attempt)
                unlabeled = arena(size, fixture()["initial"], labels=False, scale=scale)
                reading_without_labels = scanner.read(unlabeled, layout, live, 1.2, True)
                self.assertFalse(owned_units(reading_without_labels, live))
                self.assertEqual(sum(row.occupied for row in reading_without_labels.slots), 4)
                self.assertIsNone(scanner.read(unlabeled, layout, live, 1.8, False))

    def test_base_copy_progress_and_native_active_traits(self):
        live = catalog()
        rows = [
            *fixture()["initial"], [5, "DA_Elise19", 2], [8, "DA_Annie19", 1], [29, "DA_Elise19", 1],
        ]
        owned = owned_units(reading(rows, live), live)
        elise = owned["DA_Elise19"]
        self.assertEqual((elise.copies, elise.next_upgrade), (7, (3, 2)))
        self.assertEqual(owned["DA_Jinx19"].next_upgrade, None)
        pair = owned_units(reading(fixture()["initial"], live), live)["DA_Annie19"]
        self.assertEqual((pair.copies, pair.next_upgrade), (2, (2, 1)))
        traits = native_traits(owned, live)["counts"]
        self.assertEqual(traits, [
            {"name": "Arcanist", "count": 2, "active": True, "nextBreakpoint": 4},
            {"name": "Juggernaut", "count": 1, "active": False, "nextBreakpoint": 2},
        ])

    def test_affordable_priority_and_augment_fit_use_only_observed_units(self):
        live = catalog()
        comp = live.comps[0]
        initial = owned_units(reading(fixture()["initial"], live), live)
        after = owned_units(reading(fixture()["afterSale"], live), live)
        shop = ShopReading(live.patch, tuple(ShopSlot(c, 1.0) for c in live.champions))
        self.assertEqual(shop_state(shop, live, comp, 2, "live", initial)["slots"][0]["priority"], "upgrade")
        poor = shop_state(shop, live, comp, 1, "live", initial)["slots"][0]
        self.assertEqual((poor["action"], poor["upgradeStars"]), ("unaffordable", 2))
        second = shop_state(shop, live, comp, 2, "live", after)["slots"][0]
        self.assertEqual((second["action"], second["priority"]), ("buy", "board-copy"))
        self.assertIsNone(shop_state(shop, live, None, 9, "live", initial)["slots"][0]["priority"])

        augment = live.augments[0]
        fit = evaluate(augment, {augment.id}, comp, MatchContext("2-1", units=tuple(initial.values())), live)
        self.assertIn("Defensive stats help Annie", " ".join(fit.reasons))
        only_bench = owned_units(reading([[31, "DA_Annie19", 2]], live), live)
        self.assertEqual(evaluate(augment, {augment.id}, comp,
                                  MatchContext("2-1", units=tuple(only_bench.values())), live).points, 0)
        limited = replace(augment, description="Your 3-cost champions gain Armor.")
        self.assertEqual(evaluate(limited, {augment.id}, comp,
                                  MatchContext("2-1", units=tuple(initial.values())), live).points, 0)

    def test_capture_feed_tracks_sale_holds_hidden_and_clears_on_metadata_failure(self):
        live = catalog()
        source = LiveCatalog(lambda: live)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        self.assertTrue(feed.set_comp("line"))
        hud = HudReader()
        self.addCleanup(hud.close)
        worker = CaptureWorker(feed)
        worker.board_reader = BoardReader(hud.ocr)
        gate = ConfirmReadings()
        frame = arena((1920, 1080), fixture()["initial"])
        worker.analyze(hud, gate, frame, perf_counter())
        worker.analyze(hud, gate, frame, perf_counter())
        self.assertEqual(feed.read()["roster"]["units"][0]["copies"], 2)
        sold = arena((1920, 1080), fixture()["afterSale"])
        worker.analyze(hud, gate, sold, perf_counter())
        self.assertEqual(feed.read()["roster"]["units"][0]["copies"], 1)
        blank = Image.new("RGB", sold.size, "#18232f")
        worker.analyze(hud, gate, blank, perf_counter())
        stale = feed.read()["roster"]
        self.assertEqual((stale["status"], stale["units"][0]["copies"]), ("stale", 1))
        self.assertTrue(all(not unit["fresh"] for unit in stale["units"]))
        with patch.object(source, "_load", side_effect=OSError("offline")):
            source.refresh()
        unavailable = feed.read()["roster"]
        self.assertEqual((unavailable["status"], unavailable["traits"]["status"], unavailable["units"]),
                         ("unavailable", "unavailable", []))

    def test_stale_roster_cannot_influence_augment_or_shop(self):
        live = catalog()
        source = LiveCatalog(lambda: live)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        self.assertTrue(feed.set_comp("line"))
        hud = {key: Reading() for key in FIELDS}
        hud.update(gold=Reading(2, 1), stage=Reading("2-1", 1))
        offer = OfferReading("2-1", live.patch, (live.augments[0].id, None, None))
        shop = ShopReading(live.patch, tuple(ShopSlot(c, 1) for c in live.champions))
        feed.update(hud, perf_counter(), offer=offer, shop=shop, roster=reading(fixture()["initial"], live))
        self.assertIn("Annie", feed.read()["augment"]["offers"][0]["reason"])
        self.assertEqual(feed.read()["shop"]["slots"][0]["priority"], "upgrade")
        feed.update(hud, perf_counter(), offer=offer, shop=shop)
        after = feed.read()
        self.assertEqual(after["roster"]["status"], "stale")
        self.assertNotIn("Annie", after["augment"]["offers"][0]["reason"])
        self.assertIsNone(after["shop"]["slots"][0]["priority"])

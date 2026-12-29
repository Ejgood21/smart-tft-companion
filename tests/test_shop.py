import json
from pathlib import Path
from time import perf_counter
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from companion.capture import CaptureWorker
from companion.hud import HudReader, Layout
from companion.live_data import ACADEMY, METATFT, Catalog, Champion, Comp, LiveCatalog, load_catalog
from companion.service import Feed
from companion.shop import ShopReader, ShopReading, ShopSlot, match_champion, shop_state
from companion.state import ConfirmReadings

FIXTURES = Path(__file__).with_name("fixtures")


def fixture_data():
    return json.loads((FIXTURES / "shop_catalog.json").read_text())


def fixture_catalog():
    fixture = fixture_data()
    comp = fixture["comp"]
    return Catalog(fixture["patch"], fixture["set"], (),
                   (Comp(comp["id"], "", comp["name"], comp["tier"], "", None, (),
                         frozenset(comp["finalUnits"])),),
                   tuple(Champion(**row) for row in fixture["champions"]))


def shop_frame(ids, size=(1920, 1080), scale=1.0):
    units = {c.id: c for c in fixture_catalog().champions}
    with Image.open(FIXTURES / "standard.png") as hud:
        frame = hud.resize(size, Image.Resampling.BICUBIC).convert("RGB")
    w, h = size
    factor = h / 1080 * scale
    draw = ImageDraw.Draw(frame)
    names = ImageFont.load_default(size=round(21 * factor))
    costs = ImageFont.load_default(size=round(19 * factor))
    colors = {1: "#263746", 2: "#255440", 3: "#234462", 4: "#513860", 5: "#534621"}
    for slot, ident in enumerate(ids):
        champ = units[ident]
        left = w / 2 + (549 - 960 + 202 * slot) * factor
        draw.rectangle((round(left), round(h - 145 * factor), round(left + 198 * factor), h - 1),
                       fill=colors[champ.cost], outline="#192331", width=2)
        draw.rectangle((round(left + 3 * factor), round(h - 142 * factor),
                        round(left + 195 * factor), round(h - 38 * factor)),
                       fill="#0d1b2a", outline="#8a7351", width=2)
        draw.text((round(left + 10 * factor), round(h - 22 * factor)), champ.name,
                  anchor="lm", font=names, fill="#f1eee1")
        draw.ellipse((round(left + 160 * factor), round(h - 27 * factor),
                      round(left + 171 * factor), round(h - 18 * factor)), fill="#b89856")
        draw.text((round(left + 188 * factor), round(h - 22 * factor)), str(champ.cost),
                  anchor="mm", font=costs, fill="#f3edce")
    return frame


def slot_ids(reading):
    return [s.champion.id if s.champion else None for s in reading.slots]


class ShopTests(unittest.TestCase):
    def test_matches_only_unique_names_with_a_confirmed_catalog_price(self):
        champions = fixture_catalog().champions
        for text, cost, name_score, price_score, expected in (
            ("  ANNIE ", "2", .92, .94, "DA_Annie19"),
            ("Ann1e", "2", .93, .94, "DA_Annie19"),
            ("Kai Sa", "3", .91, .94, "DA_Kaisa19"),
            ("J1nx", "4", .94, .94, "DA_Jinx19"),
            ("Ann1e", "2", .80, .94, None),
            ("Anne", "2", .99, .99, None),
            ("Annie", "3", .98, .99, None),
            ("Annie", "2?", .98, .99, None),
            ("Annie", "2", .98, .68, None),
            ("Akali", "5", .99, .99, None),
        ):
            with self.subTest(text=text, cost=cost, name_score=name_score, price_score=price_score):
                champ = match_champion(text, cost, name_score, price_score, champions)
                self.assertEqual(champ.id if champ else None, expected)

    def test_loads_newest_public_guides_and_assets_when_page_patch_is_old(self):
        source = json.loads((FIXTURES / "augment_sources.json").read_text())
        catalog = fixture_catalog()
        guide_data = source["/api/tierlist/comps"]
        del guide_data["patch"]
        newest = dict(guide_data["guides"][0], id="new", title="New current guide", set=19,
                      updated="2026-12-02 15:47:29.987Z", mainChampion={"apiName": "DA_Zeri19", "cost": 5})
        newest["finalComp"] = [
            {"apiName": ident} for ident in catalog.comps[0].final_units
        ]
        guide_data["guides"].extend([newest, dict(newest, set=20, isPublic=False)])
        source["/api/assets/champions"]["champions"] = [
            {"apiName": c.id, "name": c.name, "cost": c.cost, "set": catalog.game_set} for c in catalog.champions
        ] + [
            {"apiName": "summon", "name": "Summon", "cost": 0, "set": catalog.game_set},
            {"apiName": "special", "name": "Special", "cost": 7, "set": catalog.game_set},
        ]
        for augment in source["/api/assets/augments"]["augments"]:
            augment["set"] = catalog.game_set
        for item in source["/api/assets/items"]["items"]:
            item["set"] = catalog.game_set
        overall = source["/tft-stat-api/unit_detail_overall"]
        overall.update(unit="DA_Zeri19", tft_set="TFTSet19", updated=1796231160494,
                       games=[{"day": 1, "count": 100, "patch": ["19.1", ""]}])
        items = source["/tft-stat-api/unit_detail_items"]
        items.update(unit="DA_Zeri19", tft_set="TFTSet19", build_games=[{"patch": "19.1", "b_patch_version": ""}])

        def fetch(host, path, **query):
            if host == ACADEMY:
                set_scoped = path.startswith("/api/assets/") or path in ("/api/tierlist/augments", "/api/tierlist/items")
                self.assertEqual(query, {"set": 19} if set_scoped else {})
                if path == "/tierlist/comps/__data.json":
                    return {"nodes": [{"data": [{"patch": 1}, "18.7"]}]}
            if host == METATFT:
                self.assertEqual(query["unit"], "DA_Zeri19")
            return source[path]

        fetched = load_catalog(fetch)
        self.assertEqual((fetched.game_set, fetched.patch), (19, "19.1"))
        self.assertEqual(fetched.champions, catalog.champions)
        self.assertEqual([c.id for c in fetched.comps], ["new"])
        self.assertEqual(fetched.comps[0].final_units, catalog.comps[0].final_units)
        newest["updated"] = "2026-12-01 13:00:00Z"
        with self.assertRaisesRegex(ValueError, "patches could not be matched"):
            load_catalog(fetch)
        source["/api/assets/champions"]["patch"] = "19.1"
        self.assertEqual(load_catalog(fetch).patch, "19.1")
        source["/api/assets/champions"]["patch"] = "19.2"
        with self.assertRaisesRegex(ValueError, "patches differ"):
            load_catalog(fetch)

    def test_ocr_reads_five_names_and_prices_in_full_and_ultrawide_capture(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        catalog = fixture_catalog()
        names = fixture_data()["offers"]
        for size, scale, final_frame in (
            ((1920, 1080), 1.0, 1), ((1920, 1080), .85, 2),
            ((3440, 1440), 1.0, 1), ((3440, 1440), 1.15, 3),
        ):
            with self.subTest(size=size, scale=scale):
                shop = ShopReader(reader.ocr, reader.pool)
                layout = Layout("Full frame", (0, 0, *size))
                frame = shop_frame(names, size, scale)
                self.assertEqual(slot_ids(shop.read(frame, layout, catalog, 0.0)), [None] * 5)
                for index in range(1, final_frame + 1):
                    found = shop.read(frame, layout, catalog, index * .65)
                self.assertEqual(slot_ids(found), names)
                self.assertEqual([s.champion.cost for s in found.slots], [2, 2, 1, 1, 5])

    def test_reroll_waits_for_agreement_and_hidden_shop_becomes_stale(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        shop = ShopReader(reader.ocr, reader.pool)
        data = fixture_data()
        catalog = fixture_catalog()
        layout = Layout("Full frame", (0, 0, 1920, 1080))
        frame, changed_frame = shop_frame(data["offers"]), shop_frame(data["reroll"])
        shop.read(frame, layout, catalog, 0.0)
        first = shop.read(frame, layout, catalog, 0.65)
        changed = shop.read(changed_frame, layout, catalog, 1.3)
        self.assertEqual(slot_ids(first), data["offers"])
        self.assertEqual(slot_ids(changed), [data["reroll"][0], None, None, None, data["reroll"][4]])
        self.assertEqual(slot_ids(shop.read(changed_frame, layout, catalog, 1.95)), data["reroll"])
        hidden = Image.new("RGB", frame.size, "#151a22")
        hidden_state = shop_state(shop.read(hidden, layout, catalog, 2.6), catalog, catalog.comps[0], 5, "live")
        self.assertEqual(hidden_state["status"], "stale")
        self.assertTrue(all(s["name"] is None and s["action"] is None for s in hidden_state["slots"]))
        self.assertEqual(slot_ids(shop.read(frame, layout, None, 3.25)), [None] * 5)
        self.assertEqual(slot_ids(shop.read(frame, layout, catalog, 3.9)), [None] * 5)

    def test_buy_flags_require_membership_and_fresh_affordable_gold(self):
        catalog = fixture_catalog()
        reading = ShopReading(catalog.patch, tuple(ShopSlot(c, .94) for c in catalog.champions[:5]))
        comp = catalog.comps[0]
        for selected, gold, expected in (
            (comp, 2, ["buy", "ignore", "ignore", "ignore", "unaffordable"]),
            (comp, 5, ["buy", "ignore", "ignore", "ignore", "buy"]),
            (comp, 0, ["unaffordable", "ignore", "ignore", "ignore", "unaffordable"]),
            (comp, None, ["gold-unread", "ignore", "ignore", "ignore", "gold-unread"]),
            (None, 99, [None] * 5),
        ):
            with self.subTest(selected=selected, gold=gold):
                state = shop_state(reading, catalog, selected, gold, "live")
                self.assertEqual([s["action"] for s in state["slots"]], expected)
                self.assertEqual(state["comp"]["tier"] if state["comp"] else None, "S" if selected else None)
        unverified = shop_state(reading, None, None, 99, "unavailable")
        self.assertEqual(unverified["status"], "live")
        self.assertEqual([s["name"] for s in unverified["slots"]], [c.name for c in catalog.champions[:5]])
        self.assertTrue(all(s["action"] is None for s in unverified["slots"]))

    def test_capture_feed_keeps_confirmed_shop_read_only_on_source_failure(self):
        catalog = fixture_catalog()
        source = LiveCatalog(lambda: catalog)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        reader = HudReader()
        self.addCleanup(reader.close)
        worker = CaptureWorker(feed)
        worker.shop_reader = ShopReader(reader.ocr, reader.pool)
        frame = shop_frame(fixture_data()["offers"])
        self.assertTrue(feed.set_comp(catalog.comps[0].id))
        agreement = ConfirmReadings()
        worker.analyze(reader, agreement, frame, perf_counter())
        self.assertEqual(feed.read()["shop"]["status"], "stale")
        worker.analyze(reader, agreement, frame, perf_counter())
        read = feed.read()["shop"]
        self.assertEqual(read["status"], "live")
        self.assertEqual(read["slots"][0]["action"], "buy")
        with patch("companion.service.perf_counter", return_value=perf_counter() + 3):
            self.assertEqual(feed.read()["shop"]["status"], "stale")
        with patch.object(source, "_load", side_effect=OSError("offline")):
            source.refresh()
        offline = feed.read()["shop"]
        self.assertEqual((offline["status"], offline["dataStatus"], offline["comp"]), ("live", "unavailable", None))
        self.assertTrue(all(s["name"] and s["action"] is None for s in offline["slots"]))
        worker.analyze(reader, agreement, frame, perf_counter())
        self.assertEqual(feed.read()["shop"]["status"], "unavailable")
        worker.analyze(reader, agreement, frame, perf_counter())
        self.assertEqual(feed.read()["shop"], offline)
        with patch("companion.service.perf_counter", return_value=perf_counter() + 3):
            self.assertEqual(feed.read()["shop"]["status"], "unavailable")
        source.refresh()
        self.assertEqual(feed.read()["shop"]["status"], "stale")

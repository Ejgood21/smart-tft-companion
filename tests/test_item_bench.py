"""Item tray fixtures exercise the visual reader and live-guide recipe ranking."""

from collections import Counter
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path
from time import perf_counter
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageEnhance

from companion.hud import Layout
from companion.carousel_capture import artwork
from companion.item_bench import BenchReading, ItemBenchReader, icon_art, item_bench_state, match_icon, tray_item
from companion.live_data import LiveCatalog, item_order, load_catalog
from companion.service import Feed
from companion.state import Reading

FIXTURES = Path(__file__).with_name("fixtures")
SWORD = "DA_Component_BFSword"
TEAR = "DA_Component_TearOfTheGoddess"
BOW = "DA_Component_RecurveBow"
GLOVES = "DA_Component_SparringGloves"
ROD = "DA_Component_NeedlesslyLargeRod"
SHOJIN = "DA_SpearOfShojin"
GAUNTLET = "DA_JeweledGauntlet"
DEATHCAP = "DA_RabadonsDeathcap"


def catalog():
    sources = json.loads((FIXTURES / "augment_sources.json").read_text())
    item_data = json.loads((FIXTURES / "item_bench_catalog.json").read_text())
    sources["/api/tierlist/comps"]["guides"][0].update(item_data["guide"])
    sources["/api/assets/items"]["items"] = [dict(row, set=18) for row in item_data["items"]]
    return load_catalog(lambda host, path, **query: sources[path])


def icon(ident):
    return Image.open(BytesIO(icon_art()[ident])).convert("RGB")


def bench_frame(icons, size=(1920, 1080), scale=1.0, expanded=False, dimmed=False):
    with Image.open(FIXTURES / "standard.png") as base:
        image = base.resize(size, Image.Resampling.BICUBIC).convert("RGB")
    unit = size[1] / 1080
    if size[0] > 1920:
        # Preserve the centered 16:9 HUD placement of the existing offline frame.
        width = round(1920 * unit)
        with Image.open(FIXTURES / "standard.png") as base:
            image.paste(base.resize((width, size[1]), Image.Resampling.BICUBIC).convert("RGB"), ((size[0] - width) // 2, 0))
    step = unit * scale
    top = round((540 - (540 - 260) * scale) * unit)
    left = round(9 * step)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, top - round(21 * step), round((125 if expanded else 58) * step),
                    top + round(554 * step)), fill="#162021")
    tiles = 20 if expanded else 10
    for index in range(tiles):
        x = left + round((index // 10) * 54 * step)
        y = top + round((index % 10) * 54 * step)
        n = round(47 * step)
        ident = icons[index] if index < len(icons) else None
        draw.rectangle((x, y, x + n - 1, y + n - 1), fill="#000000")
        for padding, fill in ((1, "#987f51" if ident else "#393a40"),
                              (2, "#c1a569" if ident else "#3c3f44"), (5, "#000000")):
            lead = round(padding * step)
            draw.rectangle((x + lead, y + lead, x + n - lead - 1, y + n - lead - 1), fill=fill)
        if ident:
            pad = round(5 * step)
            content = Image.new("RGB", (n - 2 * pad, n - 2 * pad), "#f606d9") if ident == "unknown" else icon(ident)
            image.paste(content.resize((n - 2 * pad, n - 2 * pad), Image.Resampling.BICUBIC), (x + pad, y + pad))
    if dimmed:
        image = Image.blend(Image.new("RGB", size, "#111111"), image, .58)
    return image


class ItemBenchTests(unittest.TestCase):
    def test_current_art_resolves_reused_names_but_leaves_identical_icons_unread(self):
        current = artwork()["items"]
        for ident, expected in (("DA_SunfireCape", "DA_SunfireCape"),
                                ("DA_KDA19_Emblem", None), ("DA_Heartsteel19_Emblem", None)):
            with self.subTest(ident=ident), Image.open(BytesIO(current[ident])) as image:
                known = frozenset({ident, "DA_RedBuff"})
                result, _ = tray_item(image.resize((37, 37)), known, use_current_art=True)
                self.assertEqual(result, expected)

    def test_recognizes_real_art_and_abstains_on_ambiguous_and_blank_tiles(self):
        for ident in (SWORD, TEAR, BOW, GLOVES, ROD, "other:JeweledGauntlet"):
            with self.subTest(ident=ident):
                reduced = ImageEnhance.Brightness(icon(ident).resize((25, 25))).enhance(.68)
                found, confidence = match_icon(reduced)
                self.assertEqual(found, ident)
                self.assertGreater(confidence, .92)
        near_tie = Image.blend(icon(SWORD), icon(BOW), .5)
        self.assertEqual(match_icon(near_tie), (None, 0.0))
        self.assertEqual(match_icon(Image.new("RGB", (38, 38), "#222222")), (None, 0.0))

    def test_tray_tracks_duplicates_in_16_by_9_and_ultrawide_expanded(self):
        live = catalog()
        for size, scale, dimmed, expanded in (
            ((1920, 1080), 1.0, True, False),
            ((3440, 1440), 1.15, False, True),
        ):
            with self.subTest(size=size, scale=scale):
                entries = [SWORD, ROD, ROD, BOW, "other:JeweledGauntlet", "unknown"]
                if expanded:
                    entries += [GLOVES, TEAR, SWORD, GLOVES, BOW, TEAR]
                layout = Layout("Full frame", (0, 0, *size))
                reader = ItemBenchReader()
                frame = bench_frame(entries, size, scale, expanded, dimmed)
                self.assertIsNone(reader.read(frame, layout, live, .0))
                found = reader.read(frame, layout, live, .6)
                self.assertIsNotNone(found, reader.last_attempt)
                self.assertEqual(dict(found.counts), Counter([GAUNTLET, *(row for row in entries if row.startswith("DA_"))]),
                                 reader.last_attempt)
                state = item_bench_state(found, live, None, "live")
                self.assertEqual([(item["id"], item["count"]) for item in state["completed"]], [(GAUNTLET, 1)])
                self.assertEqual({item["id"]: item["count"] for item in state["components"]},
                                 Counter(row for row in entries if row.startswith("DA_")))
                self.assertEqual(found.unread, 1, reader.last_attempt)
                self.assertEqual(reader.last_attempt["slots"], 20 if expanded else 10)

    def test_change_and_empty_tray_require_two_frames_and_hidden_is_stale(self):
        live = catalog()
        size = (1920, 1080)
        layout = Layout("Full frame", (0, 0, *size))
        reader = ItemBenchReader()
        first = bench_frame([ROD, ROD])
        reduced = bench_frame([ROD])
        empty = bench_frame([])
        hidden = Image.new("RGB", size, "#16242b")
        self.assertIsNone(reader.read(first, layout, live, 0))
        self.assertEqual(dict(reader.read(first, layout, live, .6).counts), {ROD: 2})
        pending = reader.read(reduced, layout, live, 1.2)
        self.assertEqual((dict(pending.counts), pending.unread, pending.cleared), ({ROD: 1}, 1, ()))
        reduced = reader.read(reduced, layout, live, 1.8)
        self.assertEqual((dict(reduced.counts), reduced.unread, dict(reduced.cleared)), ({ROD: 1}, 0, {ROD: 1}))
        self.assertEqual(reader.read(empty, layout, live, 2.4).unread, 1)
        self.assertEqual(reader.read(empty, layout, live, 3.0).counts, ())
        self.assertIsNone(reader.read(hidden, layout, live, 3.6))
        self.assertIsNone(reader.read(first, layout, live, 4.2))

    def test_live_item_guide_priorities_and_recipe_counts(self):
        live = catalog()
        comp = live.comps[0]
        self.assertEqual(comp.item_targets, (GAUNTLET, SHOJIN, DEATHCAP, SHOJIN))
        raw = json.loads((FIXTURES / "item_bench_catalog.json").read_text())["guide"]
        early_first = item_order({**raw, "carousel": [{"apiName": ROD}]}, live.items)
        self.assertEqual(early_first, (SHOJIN, DEATHCAP, GAUNTLET, SHOJIN))
        holdings = BenchReading(live.patch, ((ROD, 1), (GLOVES, 1), (SWORD, 2), (TEAR, 2), (BOW, 1)), .95, 0)
        state = item_bench_state(holdings, live, comp, "live")
        self.assertEqual([(i["id"], i["count"]) for i in state["suggestions"]], [(GAUNTLET, 1), (SHOJIN, 2)])
        item = state["suggestions"][0]
        self.assertEqual([part["count"] for part in item["recipe"]], [1, 1])
        holdings = replace(holdings, counts=((ROD, 2),))
        suggestions = item_bench_state(holdings, live, comp, "live")["suggestions"]
        self.assertEqual([(i["id"], i["count"], i["recipe"][0]["count"]) for i in suggestions], [(DEATHCAP, 1, 2)])
        self.assertEqual(item_bench_state(holdings, live, None, "live")["components"][0]["count"], 2)
        self.assertEqual(item_bench_state(holdings, live, None, "live")["suggestionStatus"], "read-only")
        self.assertEqual(item_bench_state(holdings, live, None, "live")["suggestions"], [])

    def test_capture_feed_rechecks_selection_age_and_live_metadata(self):
        live = catalog()
        source = LiveCatalog(lambda: live)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        reader = ItemBenchReader()
        frame = bench_frame([ROD, ROD])
        layout = Layout("Full frame", (0, 0, *frame.size))
        self.assertIsNone(reader.read(frame, layout, live, perf_counter()))
        bench = reader.read(frame, layout, live, perf_counter())
        readings = {key: Reading(value, .99) for key, value in {"gold": 42, "hp": 86, "level": 6, "stage": "3-2"}.items()}
        feed.update(readings, perf_counter(), bench=bench)
        unselected = feed.read()
        self.assertIsNone(unselected["goal"])
        self.assertEqual(unselected["itemBench"]["suggestionStatus"], "read-only")
        self.assertTrue(feed.set_comp(live.comps[0].id))
        bench = feed.read()["itemBench"]
        self.assertEqual(bench["components"][0]["count"], 2)
        self.assertEqual(bench["suggestions"][0]["id"], DEATHCAP)
        with patch("companion.service.perf_counter", return_value=perf_counter() + 3):
            expired = feed.read()["itemBench"]
            self.assertEqual((expired["status"], expired["suggestions"]), ("stale", []))
        with patch.object(source, "_load", side_effect=OSError("offline")):
            source.refresh()
        state = feed.read()
        failed = state["itemBench"]
        self.assertEqual((failed["status"], failed["dataStatus"], failed["suggestionStatus"]),
                         ("live", "unavailable", "unavailable"))
        self.assertEqual((failed["components"][0]["count"], failed["suggestions"]), (2, []))
        self.assertEqual(state["compRecommendation"]["status"], "unavailable")
        self.assertEqual(state["carousel"]["status"], "unavailable")

    def test_item_bench_confirms_two_frames_without_ever_loading_a_catalog(self):
        layout = Layout("Full frame", (0, 0, 3440, 1440))
        reader = ItemBenchReader()
        frame = bench_frame([ROD, ROD], size=(3440, 1440), scale=1.15)
        self.assertIsNone(reader.read(frame, layout, None, 0))
        reading = reader.read(frame, layout, None, .6)
        self.assertIsNotNone(reading, reader.last_attempt)
        self.assertIsNone(reading.patch)
        offline = item_bench_state(reading, None, None, "unavailable")
        self.assertEqual(offline["components"], [
            {"id": ROD, "name": "Needlessly Large Rod", "count": 2, "icon": f"/component-icons/{ROD}"},
        ])
        live = catalog()
        self.assertEqual(item_bench_state(reading, live, live.comps[0], "live")["suggestions"], [])

    def test_centered_text_view_reads_the_left_edge_item_tray(self):
        size = (3440, 1440)
        layout = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440))
        for edge in (0, 440):
            with self.subTest(edge=edge):
                frame = bench_frame([ROD, ROD, TEAR], size, 1.15)
                if edge:
                    stripe = frame.crop((0, 0, 185, size[1]))
                    frame.paste("#11171d", (0, 0, 185, size[1]))
                    frame.paste(stripe, (edge, 0))
                reader = ItemBenchReader()
                self.assertIsNone(reader.read(frame, layout, None, 0))
                found = reader.read(frame, layout, None, .7)
                self.assertIsNotNone(found, reader.last_attempt)
                self.assertEqual(dict(found.counts), {ROD: 2, TEAR: 1})
                self.assertEqual(reader.last_attempt["regions"][-1][0], edge)

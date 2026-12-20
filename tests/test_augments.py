from dataclasses import replace
from http.client import HTTPConnection, IncompleteRead
import json
from pathlib import Path
from threading import Thread
from time import perf_counter
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from companion.augment_advice import MatchContext, evaluate, match_name, name_groups, offer_verdict, recommend
from companion.augment_capture import OfferReader, OfferReading, reroll_button_row
from companion.capture import CaptureWorker
from companion.hud import HudReader, Layout, Observation
from companion.live_data import ACADEMY, METATFT, LiveCatalog, load_catalog
from companion.service import Feed, make_server
from companion.state import ConfirmReadings, FIELDS, Reading

FIXTURES = Path(__file__).with_name("fixtures")


def source_fixture():
    return json.loads((FIXTURES / "augment_sources.json").read_text())


def catalog_fixture():
    source = source_fixture()
    return load_catalog(lambda host, path, **query: source[path])


def offer_frame(names, size=(1920, 1080), heading="Choose One", title_y=472, *, buttons=(), button_scale=1.0):
    with Image.open(FIXTURES / "standard.png") as base:
        frame = base.resize(size, Image.Resampling.BICUBIC).convert("RGB")
    w, h = size
    center = w / 2
    scale = h / 1080
    draw = ImageDraw.Draw(frame)
    font = ImageFont.load_default(size=round(37 * scale))
    title_font = ImageFont.load_default(size=round(25 * scale))
    stage_font = ImageFont.load_default(size=round(24 * h / 1080))
    xstage = round(792 * w / 1920)
    draw.rectangle((xstage - 55, 0, xstage + 55, round(40 * scale)), fill=(27, 35, 42))
    draw.text((xstage, round(18 * scale)), "2-1", font=stage_font, anchor="mm", fill="#f5f2e6")
    draw.text((round(center), round(240 * scale)), heading, font=font, anchor="mm", fill="#f4e9c3")
    for offset, name in zip((-340, 0, 340), names):
        x = round(center + offset * scale)
        draw.rectangle((x - round(143 * scale), round(320 * scale),
                        x + round(143 * scale), round(760 * scale)), fill="#232d44", outline="#b08d55", width=2)
        draw.text((x, round(title_y * scale)), name, font=title_font, anchor="mm", fill="#f6efdf")
        draw.text((x, round((title_y + 80) * scale)), "Fixture description", font=title_font,
                  anchor="mm", fill="#b6af9f")
    for slot, available in zip((-410, 0, 410), buttons):
        if available is None:
            continue
        x = center + slot * scale * button_scale
        span = 50 * scale * button_scale
        draw.rectangle((round(x - span), round(834 * scale), round(x + span), round(884 * scale)),
                       outline="#b6a58a" if available else "#585b62", width=round(3 * scale), fill="#222730")
    return frame


class AugmentTests(unittest.TestCase):
    def test_name_matching_abstains_on_bad_reads_and_same_name_variants(self):
        groups = name_groups(catalog_fixture(), "2-1")
        for text, confidence, expected in (
            (" LEVEL   UP! ", .92, "level"), ("Leve1 Up!", .94, "level"),
            ("Tradc Seetor", .99, None), ("Leve1 Up!", .65, None),
            ("Epoch", .99, None), ("Ep0ch", .99, None), ("Epoch+", .99, "epochplus"),
            ("Spellcraft", .99, None), ("Final Stand", .99, None),
        ):
            with self.subTest(text=text, confidence=confidence):
                matched = match_name(text, confidence, groups)
                self.assertEqual(matched.id if matched else None, expected)

    def test_only_unique_high_confidence_multiword_title_fragments_match(self):
        catalog = catalog_fixture()
        sample = replace(catalog.augments[0], name="Golden Battles Rhythm")
        competitor = replace(sample, id="another", name="Golden Battles Strategy")
        groups = name_groups(replace(catalog, augments=(sample,)))
        self.assertEqual(match_name("Golden Battles Rhythm", .66, groups), sample)
        self.assertEqual(match_name("Golden Battles", .95, groups), sample)
        self.assertIsNone(match_name("Golden Battles", .89, groups))
        self.assertIsNone(match_name("Golden", .99, groups))
        ambiguous = name_groups(replace(catalog, augments=(sample, competitor)))
        self.assertIsNone(match_name("Golden Battles", .99, ambiguous))

    def test_ultrawide_reroll_buttons_distinguish_spent_and_unknown(self):
        size = (3440, 1440)
        layout = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440), 1.15)
        names = ("Level Up!", "Trade Sector", "Windfall")
        for states in ((True, False, True), (True, None, False), (False, False, False)):
            with self.subTest(states=states):
                image = offer_frame(names, size, heading="", buttons=states, button_scale=1.15)
                reading = reroll_button_row(image, layout, tracking=True)
                self.assertIsNotNone(reading)
                self.assertEqual(reading.available, states)

    def test_live_fetch_is_set_specific_and_rejects_patch_mismatches(self):
        source, calls = source_fixture(), []

        def fetch(host, path, **query):
            calls.append((host, path, query))
            return source[path]

        catalog = load_catalog(fetch)
        self.assertEqual((catalog.game_set, catalog.patch), (18, "18.7"))
        self.assertEqual({host for host, _, _ in calls}, {ACADEMY, METATFT})
        self.assertIn((ACADEMY, "/api/tierlist/comps", {}), calls)
        self.assertIn((ACADEMY, "/api/assets/champions", {"set": 18}), calls)
        source["/tft-stat-api/unit_detail_items"]["build_games"][0]["patch"] = "18.6"
        with self.assertRaisesRegex(ValueError, "patches differ"):
            load_catalog(fetch)

    def test_metadata_failure_immediately_discards_previously_live_data(self):
        catalog = catalog_fixture()
        class Source:
            broken = False

            def __call__(self):
                if self.broken:
                    raise IncompleteRead(b"truncated")
                return catalog
        fetch = Source()
        now = [0]
        live = LiveCatalog(fetch, clock=lambda: now[0])
        live.refresh()
        self.assertEqual(live.read(), (catalog, "live"))
        now[0] = 301
        self.assertEqual(live.read(), (None, "unavailable"))
        live.refresh()
        fetch.broken = True
        live.refresh()
        self.assertEqual(live.read(), (None, "unavailable"))

    def test_academy_precedence_and_selected_comp_change_the_pick(self):
        catalog = catalog_fixture()
        ctx = MatchContext("2-1", gold=8, hp=92, level=3)
        ids = ("level", "trade", "gold")
        any_comp = recommend(ids, catalog, ctx)
        self.assertEqual([(r["action"], r["tier"]) for r in any_comp], [("take", "S"), ("skip", "S"), ("skip", "B")])
        self.assertIn({"name": "High Tower Fast 9", "tier": "S"}, any_comp[0]["comps"])
        with_comp = recommend(ids, catalog, ctx, catalog.comps[1])
        self.assertEqual([r["action"] for r in with_comp], ["skip", "take", "skip"])
        self.assertIn("Moon Reroll", with_comp[1]["reason"])
        self.assertIn({"name": "Briar Reroll", "tier": "X"}, with_comp[1]["comps"])

    def test_published_round_tier_controls_unpinned_fallback(self):
        catalog = replace(catalog_fixture(), augment_tiers=(("2-1", 3, "gold", "S"), ("All", 3, "gold", "C")))
        offers = recommend(("gold", "combat", "reserve"), catalog, MatchContext("2-1"))
        self.assertEqual(offers[0]["tier"], "S")
        self.assertTrue(offers[0]["academyTier"])
        self.assertEqual(offer_verdict(offers), {"action": "take", "name": "Windfall"})

    def test_live_state_and_round_weigh_only_read_fields(self):
        catalog = catalog_fixture()
        gold = next(a for a in catalog.augments if a.id == "gold")
        xp = next(a for a in catalog.augments if a.id == "level")
        delayed = next(a for a in catalog.augments if a.id == "reserve")
        self.assertEqual(evaluate(gold, {gold.id}, None, MatchContext("2-1", gold=8), catalog).points, 3)
        self.assertEqual(evaluate(gold, {gold.id}, None, MatchContext("2-1"), catalog).points, 0)
        self.assertEqual(evaluate(gold, {gold.id}, None, MatchContext("3-2", gold=15), catalog).points, 3)
        self.assertEqual(evaluate(gold, {gold.id}, None, MatchContext("2-1", gold=15), catalog).points, 0)
        self.assertEqual(evaluate(xp, {xp.id}, None, MatchContext("2-1", level=3), catalog).points, 2)
        self.assertEqual(evaluate(delayed, {delayed.id}, None, MatchContext("2-1", hp=75), catalog).points, -3)
        result = recommend(("gold", "combat", "reserve"), catalog, MatchContext("2-1", gold=30, hp=75), catalog.comps[1])
        self.assertEqual([r["action"] for r in result], ["skip", "take", "skip"])
        self.assertNotIn("win rate", json.dumps(result).lower())
        offered_only = replace(catalog, augments=tuple(a for a in catalog.augments if a.id in ("gold", "combat", "reserve")))
        rows = recommend(("gold", "combat", "reserve"), offered_only, MatchContext("2-1", gold=30, hp=75),
                         catalog.comps[1], rerollable=(True, True, True))
        self.assertEqual([r["action"] for r in rows], ["skip", "take", "reroll"])
        self.assertEqual(offer_verdict(rows), {"action": "reroll", "name": "Fortune Reserve"})

    def test_optional_opener_uses_matching_patch_only(self):
        catalog = catalog_fixture()
        comp = replace(catalog.comps[1], slug="set-18-solar-kayle", featured=None, listed=())
        a = replace(catalog.augments[0], id="DA_PrismaticTicket")
        ctx = MatchContext("2-1")
        current = evaluate(a, {a.id}, comp, ctx, catalog)
        opener = evaluate(a, {a.id}, comp, ctx, replace(catalog, patch="18.3b"))
        self.assertEqual(opener.points, current.points + 2)
        self.assertFalse(any("BunnyMuffins" in reason for reason in current.reasons))

    def test_ocr_detects_three_aligned_titles_and_withholds_an_unread_slot(self):
        reader = HudReader()
        self.addCleanup(reader.close)
        offers = OfferReader(reader.ocr)
        catalog = catalog_fixture()
        for size in ((1920, 1080), (3440, 1440)):
            with self.subTest(size=size):
                layout = Layout("full frame", (0, 0, *size))
                frame = offer_frame(("Level Up!", "Trade Sector", "Windfall"), size)
                parsed = offers.read(frame, layout, "2-1", catalog)
                self.assertIsNotNone(parsed)
                self.assertEqual(parsed.ids, ("level", "trade", "gold"))
                unknown = offer_frame(("Level Up!", "Unreadable", "Windfall"), size)
                self.assertEqual(offers.read(unknown, layout, "2-1", catalog).ids, ("level", None, "gold"))
                closed = offer_frame(("Level Up!", "Trade Sector", "Windfall"), size, heading="Combat")
                self.assertIsNone(offers.read(closed, layout, "2-1", catalog))

    def test_capture_publishes_recommendation_on_first_offer_frame(self):
        catalog = LiveCatalog(catalog_fixture)
        catalog.refresh()
        feed = Feed(catalog)
        feed.set_capture("fixture")
        self.assertTrue(feed.set_comp("fast"))
        worker = CaptureWorker(feed)
        reader = HudReader()
        self.addCleanup(reader.close)
        worker.offer_reader = OfferReader(reader.ocr)
        gate = ConfirmReadings()
        frame = offer_frame(("Level Up!", "Trade Sector", "Windfall"))
        worker.analyze(reader, gate, frame, perf_counter())
        offers = feed.read()["augment"]
        self.assertEqual(offers["stage"], "2-1")
        self.assertEqual(offers["offers"][0]["action"], "take")

    def test_ultrawide_chooser_recovers_after_temporary_round_label_loss(self):
        from types import SimpleNamespace

        from carousel_fixture import carousel_catalog

        size = (3440, 1440)
        viewport = Layout("Centered 16:9 viewport", (440, 0, 3000, 1440), 1.15)
        home = Image.new("RGB", size, "#273031")
        chooser = offer_frame(("Level Up!", "Trade Sector", "Windfall"), size, heading="", title_y=542,
                              buttons=(True, True, True), button_scale=1.15)
        self.assertEqual(reroll_button_row(chooser, viewport).available, (True, True, True))
        self.assertIsNone(reroll_button_row(home, viewport))
        live = LiveCatalog(carousel_catalog)
        live.refresh()
        feed = Feed(live)
        feed.set_capture("fixture")
        worker = CaptureWorker(feed)
        reader = HudReader()
        self.addCleanup(reader.close)
        worker.offer_reader = OfferReader(reader.ocr)
        readings = {field: Reading() for field in FIELDS}
        stage = None
        hud = SimpleNamespace(observe=lambda _: Observation(viewport, {}, readings, [], stage))
        gate = ConfirmReadings()

        def analyze(frame):
            worker.analyze(hud, gate, frame, perf_counter())
            return feed.read()["augment"]

        first = analyze(chooser)
        self.assertIsNone(first["stage"])
        self.assertEqual(first["popup"]["verdict"]["action"], "reroll")
        self.assertEqual(first["basis"]["kind"], "top-ranked")
        self.assertEqual(first["basis"]["id"], feed.read()["compRecommendation"]["top"][0]["id"])
        self.assertIsNone(feed.read()["goal"])
        trace = feed.diagnostics()
        self.assertEqual(trace["lastAttempt"]["augmentChooser"]["trigger"], "Reroll button rims")
        self.assertIn("chooser", trace["lastAttempt"]["timingsMs"])
        self.assertEqual(trace["catalog"]["patch"], live.read()[0].patch)
        stage = "1-4"
        self.assertEqual(analyze(home)["offers"], [])
        stage = None
        result = analyze(chooser)
        self.assertEqual(result["stage"], "2-1")
        self.assertEqual(result["offers"][0]["action"], "take")
        self.assertEqual(feed.diagnostics()["lastAttempt"]["augmentChooser"]["trigger"], "Visible chooser after 1-4")

    def test_worker_replays_rerolls_and_holds_the_instruction_on_ocr_misses(self):
        live = LiveCatalog(catalog_fixture)
        live.refresh()
        feed = Feed(live)
        feed.set_capture("fixture")
        self.assertTrue(feed.set_comp("reroll"))
        worker = CaptureWorker(feed)
        reader = HudReader()
        self.addCleanup(reader.close)
        worker.offer_reader = OfferReader(reader.ocr)
        gate = ConfirmReadings()

        size = (3440, 1440)
        started_at = []
        def replay(names, buttons):
            image = offer_frame(names, size, title_y=542, buttons=buttons, button_scale=1.15)
            started = perf_counter()
            feed.frame_received(image.size, started)
            worker.analyze(reader, gate, image, started)
            popup = feed.read()["augment"]["popup"]
            started_at.append(round(1000 * (perf_counter() - started)))
            return popup

        opening = replay(("Trade Sector", "Windfall", "Fortune Reserve"), (True, True, True))
        self.assertEqual(opening["verdict"], {"action": "reroll", "name": "Fortune Reserve"})
        dropped_titles = replay(("Unreadable", "Windfall", "Unreadable"), (True, True, True))
        self.assertEqual(dropped_titles, opening)
        next_card = replay(("Trade Sector", "Windfall", "Epoch+"), (True, True, False))
        self.assertEqual(next_card["verdict"], {"action": "reroll", "name": "Windfall"})
        self.assertEqual(next_card["offers"][2]["name"], "Epoch+")
        final = replay(("Trade Sector", "Frontline Resolve", "Epoch+"), (True, False, False))
        self.assertEqual(final["verdict"], {"action": "take", "name": "Trade Sector"})
        self.assertEqual([row["rerollable"] for row in final["offers"]], [True, False, False])
        print(f"Ultrawide chooser frame to verdict ms (open, unread, reroll, take): {started_at}")

    def test_two_titles_instruct_and_a_used_button_cannot_be_recommended_again(self):
        source = LiveCatalog(catalog_fixture)
        source.refresh()
        catalog, _ = source.read()
        feed = Feed(source)
        feed.set_capture("fixture")
        self.assertTrue(feed.set_comp("reroll"))
        hud = {**dict.fromkeys(FIELDS, Reading()), "stage": Reading("2-1")}

        def observe(ids, buttons):
            feed.update(hud, perf_counter(),
                        offer=OfferReading("2-1", catalog.patch, ids, buttons))
            return feed.read()["augment"]["popup"]

        first = observe(("trade", None, "reserve"), (True, True, True))
        self.assertEqual(first["verdict"], {"action": "reroll", "name": "Fortune Reserve"})
        self.assertIsNone(first["offers"][1]["name"])
        self.assertEqual(observe((None, None, None), (None, None, None)), first)
        # The button dims before the replacement title is legible.
        spent = observe(("trade", None, "reserve"), (True, True, False))
        self.assertEqual(spent["verdict"], {"action": "take", "name": "Trade Sector"})
        self.assertIsNone(spent["offers"][2]["name"])
        self.assertEqual(observe(("trade", None, "reserve"), (True, True, True)), spent)
        self.assertEqual(observe(("trade", "gold", "epochplus"), (True, True, False))["verdict"],
                         {"action": "reroll", "name": "Windfall"})

    def test_popup_holds_card_and_named_verdict_on_expiry_then_closes_on_home_hud(self):
        catalog = catalog_fixture()
        source = LiveCatalog(lambda: catalog)
        source.refresh()
        feed = Feed(source)
        feed.set_capture("fixture")
        feed.set_comp("reroll")
        stage = "2-1"
        offer = OfferReading(stage, catalog.patch, ("reserve", "gold", "epochplus"), (True, False, False))
        hud = dict.fromkeys(FIELDS, Reading())
        with patch("companion.service.perf_counter", return_value=100.2):
            feed.update(hud, 100, offer=offer)
            opened = feed.read()["augment"]["popup"]
        self.assertTrue(opened["open"])
        self.assertEqual(opened["verdict"], {"action": "reroll", "name": "Fortune Reserve"})
        with patch("companion.service.perf_counter", return_value=103):
            expired = feed.read()["augment"]
            self.assertFalse(expired["offers"])
            self.assertEqual(expired["popup"], {**opened, "fresh": False})
        closing = {**hud, "stage": Reading(stage), "level": Reading(4)}
        with patch("companion.service.perf_counter", return_value=104.1):
            feed.update(closing, 103.4)
            self.assertEqual(feed.read()["augment"]["popup"], {**opened, "fresh": False})
            feed.update(closing, 104)
            self.assertEqual(feed.read()["augment"]["popup"], {"open": False})

    def test_open_popup_rescores_expired_offers_after_comp_change(self):
        source = LiveCatalog(catalog_fixture)
        source.refresh()
        catalog, _ = source.read()
        feed = Feed(source)
        feed.set_capture("fixture")
        self.assertTrue(feed.set_comp("fast"))
        hud = dict.fromkeys(FIELDS, Reading())
        offer = OfferReading("2-1", catalog.patch, ("trade", "level", "gold"))
        with patch("companion.service.perf_counter", return_value=100.2):
            feed.update(hud, 100, offer=offer)
            self.assertEqual(feed.read()["augment"]["popup"]["verdict"], {"action": "take", "name": "Level Up!"})
        self.assertTrue(feed.set_comp("reroll"))
        with patch("companion.service.perf_counter", return_value=104):
            changed = feed.read()["augment"]["popup"]
        self.assertTrue(changed["open"])
        self.assertFalse(changed["fresh"])
        self.assertEqual(changed["selectedComp"], "reroll")
        self.assertEqual(changed["verdict"], {"action": "take", "name": "Trade Sector"})
        self.assertNotIn("generalVerdict", changed)

    def test_fuzzy_competitor_veto_survives_alternate_ocr_profile(self):
        from companion.hud import Word

        catalog = catalog_fixture()
        # 'Golden T1de' is a characteristic OCR miss for Tide and an edit
        # away from Tade. The exact title from a second pass can't break the tie.
        bases = catalog.augments
        ambiguous = (replace(bases[0], id="tide", name="Golden Tide"),
                     replace(bases[1], id="tade", name="Golden Tade"))
        catalog = replace(catalog, augments=bases + ambiguous)
        reader = OfferReader(None)

        def words(_image, box, threshold):
            if box[1] < 110:
                return [Word("Choose One", .99, 901, 220, 100, 30)]
            left = "Golden T1de" if threshold is None else "Golden Tide"
            if threshold is None:
                return [Word(left, .99, 554, 472, 140, 23), Word("Windfall", .99, 1250, 472, 90, 23)]
            return [Word(left, .99, 554, 472, 140, 23), Word("Trade Sector", .99, 900, 472, 120, 23),
                    Word("Windfall", .99, 1250, 472, 90, 23)]

        reader.words = words
        frame = Image.new("RGB", (1920, 1080))
        offer = reader.read(frame, Layout("full", (0, 0, 1920, 1080)), "2-1", catalog)
        self.assertEqual(offer.ids, (None, "trade", "gold"))
        self.assertEqual(recommend(offer.ids, catalog, MatchContext("2-1"))[0]["action"], "unread")

    def test_offer_feed_and_comp_post_are_local_and_expire(self):
        fixture = catalog_fixture()
        live = LiveCatalog(lambda: fixture)
        live.refresh()
        feed = Feed(live)
        feed.set_capture("capturing")
        server = make_server(feed, port=0)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        address = f"http://127.0.0.1:{server.server_port}"

        def request(method, path, body=None, origin=None):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            try:
                headers = {} if origin is None else {"Origin": origin}
                if body is not None:
                    headers["Content-Type"] = "application/json"
                conn.request(method, path, body=body, headers=headers)
                res = conn.getresponse()
                return res.status, res.read()
            finally:
                conn.close()

        now = perf_counter()
        readings = {field: Reading(value, .92) for field, value in zip(FIELDS, (8, 90, 3, "2-1"))}
        offer = OfferReading("2-1", "18.7", ("level", "trade", "gold"))
        feed.update(readings, now, offer=offer)
        self.assertEqual(request("POST", "/comp", '{"id":"reroll"}', "https://ejgood21.github.io")[0], 403)
        self.assertEqual(request("POST", "/comp", '{"id":"reroll"}', address)[0], 204)
        body = json.loads(request("GET", "/state")[1])
        self.assertEqual(body["augment"]["selectedComp"], "reroll")
        self.assertEqual(body["augment"]["offers"][1]["action"], "take")
        feed.update(readings, now - 3, offer=offer)
        self.assertEqual(json.loads(request("GET", "/state")[1])["augment"]["offers"], [])
        feed.update(readings, perf_counter())
        self.assertEqual(json.loads(request("GET", "/state")[1])["augment"]["status"], "idle")
        feed.update({**readings, "stage": Reading("1-2", .91)}, perf_counter())
        self.assertIsNone(json.loads(request("GET", "/state")[1])["augment"]["selectedComp"])

"""Verify the vendored Carousel view and its local capture bridge in Chromium."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import re
from threading import Event, Thread
from time import perf_counter
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from carousel_fixture import CYBERNETIC_IMPLANTS, PARITY, b_patch_source, patch_day_source
from companion.augment_capture import OfferReading
from companion.board_items import BoardReading
from companion.carousel_advice import Candidate, CarouselReading
from companion.item_bench import BenchReading
from companion.live_data import LiveCatalog, load_catalog
from companion.service import Feed, make_server
from companion.shop import ShopReading, ShopSlot
from companion.state import Reading

ROD = "DA_Component_NeedlesslyLargeRod"
GLOVES = "DA_Component_SparringGloves"
EMBLEM = "DA_Arcanist19_Emblem"
UNUSED_EMBLEM = "DA_KDA19_Emblem"
CLASSICAL = "DA_Virtuosos19_Emblem"
ARTIFACT = "DA_Artifact_InfinityForce"
CROSS_ITEM = "DA_Artifact_DeathfireGrasp"
UNUSED_ITEM = "DA_Artifact_ForbiddenIdol"
HERO = "DA_Renekton19_HeroAugment"
VEST = "DA_Component_ChainVest"
CLOAK = "DA_Component_NegatronCloak"
STONEPLATE = "DA_GargoyleStoneplate"
SERAPHINE = "DA_Seraphine19_Indie"


def check_set19_openers(browser):
    fixture = json.loads(Path(__file__).with_name("fixtures").joinpath("set19_openers.json").read_text(encoding="utf-8"))
    data = b_patch_source()
    penta = "DA_Pentakill19_Emblem"
    opener_guides = [dict(guide, isPublic=True) for guide in fixture["guides"]]
    guide_rows = data["/api/tierlist/comps"]["guides"]
    guide_rows.extend(opener_guides)
    for kind in ("champions", "items", "augments"):
        rows = data[f"/api/assets/{kind}"][kind]
        fixture_ids = {row["apiName"] for row in fixture[kind]}
        fixture_names = {row["name"] for row in fixture[kind]}
        rows[:] = [row for row in rows
                   if row["apiName"] not in fixture_ids and row["name"] not in fixture_names] + fixture[kind]
    items = data["/api/assets/items"]["items"]
    for api, name in ((VEST, "Chain Vest"), (CLOAK, "Negatron Cloak")):
        if not any(item["apiName"] == api for item in items):
            items.append({"apiName": api, "name": name, "type": "components"})
    data["/tft-stat-api/unit_detail_overall"]["games"][1]["patch"][1] = "c"
    data["/tft-stat-api/unit_detail_items"]["build_games"][0]["b_patch_version"] = "c"
    source = LiveCatalog(lambda: load_catalog(lambda host, path, **query: data[path]))
    source.refresh()
    catalog, status = source.read()
    assert status == "live" and catalog.patch == fixture["patch"]
    feed = Feed(source)
    with make_server(feed, port=0) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        page = browser.new_page()
        try:
            page.route("**/meta/**", lambda route: route.fulfill(status=503))
            page.add_init_script("""localStorage.setItem('smart-tft-carousel-v1', JSON.stringify({
              queue: [], owned: {}, pins: [], enteredComponents: {ChainVest: 1, NegatronCloak: 1}
            }));""")
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            opener = page.locator("#comp-finder > details#opener-guide")
            expect(page.locator(".opener-banner")).to_have_count(0)
            expect(opener).not_to_have_attribute("open", "")
            opener.locator("summary").get_by_text("Opener guide Patch 19.1d", exact=True).click()
            tempo = opener.get_by_text("Play for a win streak and slam useful items early to keep it.", exact=True)
            expect(tempo).to_be_visible()
            expect(opener.get_by_text("Favor a 2-1 item augment", exact=False)).to_be_visible()
            route = opener.get_by_text("Pentakill Emblem → 7 Pentakill", exact=True)
            expect(route).to_have_count(0)
            page.get_by_role("searchbox", name="Add an owned completed item").fill("Pentakill")
            page.get_by_role("button", name="Record owned Pentakill Emblem", exact=True).click()
            expect(route).to_be_visible()

            def add_champion(name):
                page.get_by_role("searchbox", name="Add a champion").fill(name)
                page.get_by_role("button", name=f"Add {name}", exact=True).click()

            add_champion("Ziggs")
            page.get_by_role("button", name="Ziggs 2 stars", exact=True).click()
            hyperpop = opener.get_by_text("Ziggs 2 → Hyperpop", exact=True)
            expect(hyperpop).to_be_visible()
            penta_guide = opener_guides[0]
            guides = data["/api/tierlist/comps"]
            assets = data["/api/assets/items"]
            for payload, key, rows in (
                (guides, "guides", [dict(row, tier="X") if row is penta_guide else row for row in guide_rows]),
                (guides, "guides", [dict(row, isPublic=False) if row is penta_guide else row for row in guide_rows]),
                (assets, "items", [item for item in items if item["apiName"] != penta]),
            ):
                saved = payload[key]
                payload[key] = rows
                source.refresh()
                expect(route).to_have_count(0)
                expect(hyperpop).to_be_visible()
                expect(tempo).to_be_visible()
                payload[key] = saved
                source.refresh()
                expect(route).to_be_visible()

            page.get_by_role("button", name="Remove owned Pentakill Emblem", exact=True).click()
            page.locator("#first-augment").select_option("DA_LevelUp", force=True, timeout=5000)
            economy = opener.get_by_text("Only consider a lose streak with a 2-1 econ augment.", exact=True)
            expect(economy).to_be_visible()
            level_up = next(row for row in data["/api/assets/augments"]["augments"] if row["apiName"] == "DA_LevelUp")
            level_up["stages"] = ["3-2"]
            source.refresh()
            expect(economy).to_have_count(0)
            expect(tempo).to_be_visible()
            level_up["stages"] = ["2-1"]
            source.refresh()
            expect(economy).to_be_visible()
            level_up["disabled"] = True
            source.refresh()
            expect(economy).to_have_count(0)

            add_champion("Nasus")
            classical = opener.get_by_text("Nasus 2 + Gargoyle Stoneplate → Classical Jhin", exact=True)
            expect(classical).to_have_count(0)
            page.get_by_role("button", name="Nasus 2 stars", exact=True).click()
            expect(classical).to_be_visible()
            assets["items"] = [item for item in items if item["apiName"] != STONEPLATE]
            source.refresh()
            expect(classical).to_have_count(0)
            expect(hyperpop).to_be_visible()
            expect(tempo).to_be_visible()
            print("Set 19 opener disclosure passed live-patch, route validation, econ, and Nasus checks")
        finally:
            page.close()
            server.shutdown()
            worker.join()


def check_seraphine_reminder(browser, cache_path):
    data = patch_day_source()
    fast, reroll = data["/api/tierlist/comps"]["guides"]
    unit = {"apiName": SERAPHINE, "items": []}
    fast["finalComp"].append({"boardIndex": 3, **unit})
    reroll.update(earlyComp=[unit], levelUpUnits=[unit], altBuilds=[unit])
    data["/api/assets/champions"]["champions"].append({
        "apiName": SERAPHINE, "name": "Seraphine", "hexIndex": "24", "cost": 1, "traits": ["K/DA"], "set": 19,
    })
    data["/api/assets/items"]["items"].append({
        "apiName": CLASSICAL, "name": "Classical Emblem", "type": "emblems", "set": 19,
    })
    catalog = load_catalog(lambda host, path, **query: data[path])

    def load():
        if not data["/tft-stat-api/unit_detail_items"].get("tft_set"):
            raise OSError("MetaTFT unavailable")
        return catalog

    source = LiveCatalog(load, cache_path=cache_path)
    source.refresh()
    feed = Feed(source)
    feed.set_capture("fixture")
    seraphine_comp, other_comp = fast["title"], reroll["title"]
    code = PARITY["codes"]["fast02"].replace("022000", "022024", 1).replace("TFTSet18", "TFTSet19")
    other_code = PARITY["codes"]["loop01"].replace("TFTSet18", "TFTSet19")
    paste = """code => {
      const data = new DataTransfer();
      data.setData('text/plain', code);
      document.body.dispatchEvent(new ClipboardEvent('paste', {clipboardData: data, bubbles: true, cancelable: true}));
    }"""
    with make_server(feed, port=0) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        page = browser.new_page(viewport={"width": 1360, "height": 900})
        origin = f"http://127.0.0.1:{server.server_port}"
        try:
            page.route(re.compile(r"/meta/(overall|items)\?"), lambda route: route.fulfill(status=503))
            page.goto(origin)
            warning = page.locator("#live-data-warning")
            expect(warning).to_be_hidden()
            expect(page.locator("#catalog-patches")).to_have_text("Academy Patch 19.1c · MetaTFT Patch 19.2")
            explorer = page.locator("#emblem-explorer")
            rows = {"data": [{"unit_items": f"{SERAPHINE}&{CLASSICAL}", "placement_count": [200, 0, 0, 0, 0, 0, 0, 0]}]}
            with patch("companion.service.get_json", return_value=rows) as meta:
                page.get_by_role("button", name="Explore emblems", exact=True).click()
                explorer.locator(f'[data-explore-emblem="{CLASSICAL}"]').click()
                expect(explorer.locator("#emblem-academy-title + .emblem-source")).to_contain_text("Patch 19.1c")
                expect(explorer.locator("#emblem-meta-results")).to_contain_text("Patch 19.2")
                expect(explorer.locator(".emblem-holder strong")).to_have_text(["Seraphine"])
                explorer.get_by_role("button", name="Close emblem explorer").click()
            assert meta.call_args.kwargs["patch"] == "19.2" and "b_patch" not in meta.call_args.kwargs
            title = page.locator("#app-title")
            dialog = page.locator("#seraphine-reminder")
            confirm = dialog.get_by_role("button", name="Got it — rolling 4×", exact=True)
            detected = page.locator("#academy-comp-suggestion")
            gold = 20

            def publish(stage, overlay=False):
                nonlocal gold
                gold += 1
                comp = next(comp for comp in catalog.comps if comp.id == fast["id"])
                readings = {"gold": Reading(gold, .98), "hp": Reading(), "level": Reading(), "stage": Reading(stage, .98)}
                bench = BenchReading(catalog.patch, ((ROD, 2),), .98, 0)
                for _ in range(2 if overlay else 1):
                    feed.update(readings, perf_counter(), bench=bench, academy_pin=(catalog, comp) if overlay else None)
                expect(page.locator("#hud-gold")).to_have_text(str(gold))

            def choose(name):
                if not page.locator("#comp-finder").is_visible():
                    page.get_by_role("button", name="Explore builds", exact=True).click()
                page.get_by_role("button", name=f"Choose {name}", exact=True).click(timeout=8000)
                expect(title).to_have_text(f"Goal: {name}")

            publish("1-4", overlay=True)
            expect(detected).to_have_text(f"Detected: {seraphine_comp}")
            expect(title).to_have_text("Choose a goal comp")
            expect(dialog).to_be_hidden()

            choose(other_comp)
            expect(dialog).to_be_hidden()
            choose(seraphine_comp)
            expect(page.locator("#seraphine-reminder:modal")).to_be_visible()
            expect(dialog.get_by_role("heading", name="ROLL 4 TIMES FOR SERAPHINE", exact=True)).to_be_visible()
            expect(dialog.get_by_text("before first carousel", exact=True)).to_be_visible()
            assert dialog.bounding_box() == {"x": 0, "y": 0, **page.viewport_size}
            expect(confirm).to_be_focused()
            page.keyboard.press("Escape")
            page.mouse.click(5, 5)
            page.evaluate(paste, other_code)
            expect(title).to_have_text(f"Goal: {seraphine_comp}")
            expect(dialog).to_be_visible()
            confirm.click()
            expect(dialog).to_be_hidden()
            publish("2-3")
            expect(dialog).to_be_hidden()

            choose(other_comp)
            publish("2-4")
            choose(seraphine_comp)
            expect(dialog).to_be_visible()
            confirm.click()
            for stage in ("2-5", "3-1"):
                choose(other_comp)
                publish(stage)
                choose(seraphine_comp)
                expect(dialog).to_be_hidden()

            publish(None)
            choose(other_comp)
            page.evaluate(paste, code)
            expect(title).to_have_text(f"Goal: {seraphine_comp}")
            expect(dialog).to_be_visible()

            reset = page.request.post(f"{origin}/new-game", headers={"Origin": origin})
            assert reset.ok
            expect(dialog).to_be_hidden()
            expect(title).to_have_text("Choose a goal comp")
            page.emulate_media(reduced_motion="reduce")
            publish("2-3", overlay=True)
            expect(detected).to_be_visible()
            expect(dialog).to_be_hidden()
            detected.click()
            expect(dialog).to_be_visible()
            expect(dialog).to_have_css("animation-duration", "4s")
            page.keyboard.press("Enter")
            expect(dialog).to_be_hidden()
            old_revision = catalog.carousel_revision
            resolved = data["/tft-stat-api/unit_detail_items"].pop("tft_set")
            source.refresh()
            expect(warning).to_be_visible()
            fetched_at = json.loads(cache_path.read_bytes())["fetchedAt"]
            date = page.evaluate("(time) => new Date(time).toLocaleString()", fetched_at)
            expect(warning).to_have_text(f"Live data unavailable — showing saved data from {date} (Patch 19.2)")
            feed._catalog = LiveCatalog(load, cache_path=cache_path)
            page.reload()
            expect(warning).to_be_visible()
            choose(other_comp)
            choose(seraphine_comp)
            expect(dialog).to_be_visible()
            confirm.click()

            data["/tft-stat-api/unit_detail_items"]["tft_set"] = resolved
            feed._catalog.refresh()
            assert feed.catalog()[0].carousel_revision == old_revision
            expect(warning).to_be_hidden()
            expect(page.locator("#catalog-patches")).to_be_visible()
            print("Seraphine reminder, patch labels, emblem lookup, and saved catalog passed Chromium checks")
        finally:
            page.close()
            server.shutdown()
            worker.join()


def check_smeech_and_augment_marks(browser):
    data = b_patch_source()
    fast, _ = data["/api/tierlist/comps"]["guides"]
    emblems = [(EMBLEM, "Arcanist Emblem", "DA_Arcanist19"),
               (UNUSED_EMBLEM, "K/DA Emblem", "DA_KDA19"),
               (CLASSICAL, "Classical Emblem", "DA_Virtuosos19")]
    items = data["/api/assets/items"]["items"]
    items[:] = [item for item in items if item["apiName"] not in {row[0] for row in emblems}]
    items.extend({"apiName": api, "name": name, "type": "emblems", "set": 19, "trait": trait}
                 for api, name, trait in emblems)
    data["/api/assets/traits"] = {"traits": [
        {"apiName": trait, "id": trait.lower(), "name": name.removesuffix(" Emblem"), "set": 19, "breakpoints": [2, 4]}
        for _, name, trait in emblems
    ]}
    ahri, annie, zeri = data["/api/assets/champions"]["champions"]
    for unit in (ahri, annie, zeri):
        unit["traitContributions"] = {}
    data["/api/assets/champions"]["champions"].append({
        "apiName": "DA_Mel19", "name": "Mel", "cost": 5, "set": 19,
        "traitContributions": {trait: 1 for _, _, trait in emblems},
    })
    fast.update(tier="X", gatedBy={"type": "emblem", "id": CLASSICAL}, finalComp=[
        {"apiName": row["apiName"], "items": [api, "DA_JeweledGauntlet"], "boardIndex": i}
        for i, (row, (api, _, _)) in enumerate(zip((ahri, annie, zeri), emblems))
    ] + [{"apiName": "DA_Mel19", "items": [], "boardIndex": 25}])
    data["/api/tierlist/comps"]["guides"].append({**fast, "id": "bench-line", "title": "Bench Line",
        "tier": "C", "gatedBy": None, "finalComp": [{"apiName": ahri["apiName"], "items": ["DA_JeweledGauntlet"]}]})
    catalog = load_catalog(lambda host, path, **query: data[path])
    source = LiveCatalog(lambda: catalog)
    source.refresh()
    feed = Feed(source)
    feed.set_capture("fixture")
    stage = "2-1"
    hud = {"gold": Reading(4), "hp": Reading(100), "level": Reading(3), "stage": Reading(stage)}
    feed.update(hud, perf_counter(), offer=OfferReading(stage, catalog.patch, ("trade", "gold", "level")))
    with make_server(feed, port=0) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        page = browser.new_page(viewport={"width": 3440, "height": 1440})
        try:
            page.route("**/meta/**", lambda route: route.fulfill(json={"data": []}))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            popup = page.get_by_role("dialog", name="Augment choices")
            instruction = popup.locator("#captured-augment-verdict")
            trade = popup.get_by_role("button", name="Mark taken Trade Sector")
            trade.click()
            expect(instruction).to_have_text("Taken · Trade Sector")
            popup.get_by_role("button", name="Mark taken Windfall").click()
            expect(instruction).to_have_text("Taken · Windfall")
            expect(popup.get_by_role("button", name="Undo Windfall")).to_have_attribute("aria-pressed", "true")
            popup.get_by_role("button", name="Undo Windfall").click()
            expect(trade).to_be_visible()
            trade.click()
            expect(instruction).to_have_text("Taken · Trade Sector")
            feed.update({**hud, "stage": Reading("2-2")}, perf_counter())
            expect(popup).to_be_hidden()
            taken = page.get_by_role("region", name="Taken augments")
            taken.get_by_role("button", name="Undo Trade Sector").click()
            expect(taken).to_be_hidden()

            page.get_by_role("button", name="Smeech", exact=True).click()
            smeech = page.get_by_role("dialog", name="Smeech")
            smeech.get_by_role("searchbox", name="Search emblems").fill("Arcanist")
            smeech.get_by_role("button", name="Arcanist Emblem", exact=True).click()
            smeech.get_by_role("button", name="K/DA Emblem", exact=True).click()
            smeech.get_by_role("button", name="Classical Emblem", exact=True).click()
            best = smeech.locator(".smeech-result").first
            expect(best).to_contain_text("Best overall")
            expect(best).to_contain_text("High Tower Fast 9")
            expect(best).to_contain_text("X · Unlocked")
            expect(best).to_contain_text("3/3 emblems")
            expect(best).to_contain_text("Arcanist Emblem · Ahri · Arcanist 2")
            best.get_by_role("button", name="Aim for High Tower Fast 9").click()
            expect(smeech).to_be_hidden()
            expect(page.locator("#app-title")).to_have_text("Goal: High Tower Fast 9")
            page.wait_for_function("""async () => {
                const {goal, inventory} = await (await fetch('/state')).json();
                return goal?.id === 'fast' && inventory.completed.includes('DA_Virtuosos19_Emblem');
            }""")

            page.get_by_role("button", name="Smeech", exact=True).click()
            expect(smeech.get_by_role("button", name="Aim for Bench Line")).to_have_count(0)
            smeech.get_by_role("button", name="Browse all comps").click()
            picker = page.get_by_role("dialog", name="Choose a comp")
            picker.get_by_role("searchbox").fill("Bench Line")
            expect(picker.locator(".academy-tier")).to_have_text("C")
            picker.get_by_role("button", name="Aim for Bench Line").click()
            expect(page.locator("#app-title")).to_have_text("Goal: Bench Line")

            def unavailable():
                raise OSError("fixture outage")

            source._load = unavailable
            source.refresh()
            page.get_by_role("button", name="Smeech", exact=True).click()
            expect(smeech.get_by_role("status")).to_have_text("Live data unavailable.")
            expect(smeech.locator(".smeech-result")).to_have_count(0)
            print("Popup marks, undo, and Smeech's one-tap unlocked goal passed Chromium checks")
        finally:
            page.close()
            server.shutdown()
            thread.join()


def check_manual_pivots(browser):
    data = b_patch_source()
    guides = data["/api/tierlist/comps"]["guides"]
    fast, _ = guides
    for tier, title, ident in (("B", "Brawler B", "brawler"), ("C", "Classic C", "classic"),
                               ("D", "Draft D", "draft"), ("X", "Situational X", "situational")):
        guide = {**fast, "id": ident, "title": title, "tier": tier, "mainItem": None, "mainAugment": None,
                 "gatedBy": None, "finalComp": [dict(unit) for unit in fast["finalComp"]]}
        if tier == "C":
            guide["finalComp"][1]["items"] = ["DA_JeweledGauntlet", CLASSICAL]
        guides.append(guide)
    items = data["/api/assets/items"]["items"]
    items.extend([
        {"apiName": VEST, "name": "Chain Vest", "type": "components", "set": 19},
        {"apiName": CLOAK, "name": "Negatron Cloak", "type": "components", "set": 19},
        {"apiName": STONEPLATE, "name": "Gargoyle Stoneplate", "type": "craftables", "composition": [VEST, CLOAK], "set": 19},
        {"apiName": ARTIFACT, "name": "Infinity Force", "type": "ornns", "set": 19},
        {"apiName": CLASSICAL, "name": "Classical Emblem", "type": "emblems", "set": 19},
    ])
    cap, spear, gauntlet, giant = "DA_RabadonsDeathcap", "DA_SpearOfShojin", "DA_JeweledGauntlet", "DA_GiantSlayer"
    builds = [
        {"buildNames": "|".join(ids), "places": [0, 0, 100, 0, 0, 0, 0, 0]} for ids in
        ((cap, spear, gauntlet), (cap, cap, spear), (cap, spear, spear))
    ]
    builds += [
        {"buildNames": "|".join((giant, cap, ARTIFACT)), "places": [0, 0, 0, 38, 62, 0, 0, 0]},
        {"buildNames": "|".join((STONEPLATE, cap, spear)), "places": [0, 0, 0, 26, 74, 0, 0, 0]},
    ]
    data["/tft-stat-api/unit_detail_items"]["builds"] = builds
    live = load_catalog(lambda host, path, **query: data[path])
    source = LiveCatalog(lambda: live)
    source.refresh()
    feed = Feed(source)
    feed.set_capture("fixture")
    feed.update({"stage": Reading("2-2"), "gold": Reading(8), "hp": Reading(96), "level": Reading(4)}, perf_counter())

    def meta(route):
        url = urlsplit(route.request.url)
        endpoint = url.path.removeprefix("/meta/")
        if endpoint == "emblem":
            route.fulfill(json={"data": []})
            return
        unit = parse_qs(url.query)["id"][0]
        route.fulfill(json={**data[f"/tft-stat-api/unit_detail_{endpoint}"], "unit": unit})

    with make_server(feed, port=0) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        page = browser.new_page()
        page.set_default_timeout(8000)
        try:
            page.route("**/meta/**", meta)
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            title = page.locator("#app-title")
            recommended = page.locator("#comp-suggestions")
            expect(recommended).not_to_contain_text("Classic C")
            page.get_by_role("button", name="Choose a comp", exact=True).click()
            picker = page.get_by_role("dialog", name="Choose a comp")
            query = picker.get_by_role("searchbox")
            query.fill("Ahri")
            for tier in ("S", "B", "C", "D", "X"):
                expect(picker.get_by_text(tier, exact=True).first).to_be_visible()
            picker.get_by_role("button", name="Aim for Brawler B").click()
            expect(title).to_have_text("Goal: Brawler B")
            page.get_by_role("button", name="Ahri item builds", exact=True).click()
            reference = page.locator("#meta-reference")
            reference.get_by_role("button", name="Choose a comp", exact=True).click()
            expect(query).to_have_value("Ahri")
            query.fill("Situational")
            picker.get_by_role("button", name="Aim for Situational X").click()
            expect(title).to_have_text("Goal: Situational X")

            page.get_by_role("button", name="Open Ahri item builds", exact=True).click()
            expect(reference.locator(".meta-tier[data-tier=B]")).to_be_visible()
            expect(reference.locator(".meta-tier[data-tier=C]")).to_be_visible()
            reference.get_by_role("button", name="Pivot to an item…").click()
            items_dialog = page.locator("#champion-pivot")
            search = items_dialog.get_by_role("searchbox")
            search.fill("Giant Slayer")
            row = items_dialog.locator(".decision-row")
            expect(row.locator(".academy-tier")).to_have_text("B")
            expect(row).to_contain_text("MetaTFT reference · manual plan")
            row.get_by_role("button", name="Plan pivot").click()
            expect(page.locator("#queue")).to_contain_text("Giant Slayer")
            expect(page.locator("#queue")).not_to_contain_text("Infinity Force")

            reference.get_by_role("button", name="Pivot to an item…").click()
            search.fill("Stoneplate")
            expect(row.locator(".meta-tier[data-tier=C]")).to_be_visible()
            row.get_by_role("button", name="Plan pivot").click()
            expect(page.locator("#queue")).to_contain_text("Gargoyle Stoneplate")
            expect(page.locator("#queue")).not_to_contain_text("Giant Slayer")
            reference.get_by_role("button", name="Close builds").click()

            page.get_by_role("button", name="Explore emblems", exact=True).click()
            explorer = page.locator("#emblem-explorer")
            explorer.locator(f'[data-explore-emblem="{CLASSICAL}"]').click()
            route = explorer.locator(".emblem-route", has_text="Classic C")
            expect(route.locator(".academy-tier")).to_have_text("C")
            route.get_by_role("button", name="Aim for Classic C").click()
            expect(title).to_have_text("Goal: Classic C")
            page.wait_for_function("""async () => {
              const report = await (await fetch('/state')).json();
              return report.goal?.id === 'classic' && report.compRecommendation.pinned?.tier === 'C';
            }""")
            print("All-tier comp selection, B/C item pivots, and emblem goals passed Chromium checks")
        finally:
            page.close()
            server.shutdown()
            thread.join()


def check_assign_items(browser):
    data = b_patch_source()
    guide = data["/api/tierlist/comps"]["guides"][0]
    ahri, annie = "DA_19_Ahri", "DA_Annie19"
    cap, spear, gauntlet, giant = "DA_RabadonsDeathcap", "DA_SpearOfShojin", "DA_JeweledGauntlet", "DA_GiantSlayer"
    lich = "DA_Artifact_LichBane"
    guide.update(title="Ahri Yuumi", finalComp=[
        {"apiName": annie, "items": [gauntlet], "boardIndex": 8},
        {"apiName": ahri, "items": [cap, spear, gauntlet], "boardIndex": 24},
    ], altBuilds=[{"apiName": annie, "items": [ARTIFACT, spear]}])
    data["/api/assets/items"]["items"].extend([
        {"apiName": lich, "name": "Lich Bane", "type": "ornns", "set": 19},
        {"apiName": ARTIFACT, "name": "Infinity Force", "type": "ornns", "set": 19},
        {"apiName": CROSS_ITEM, "name": "Deathfire Grasp", "type": "ornns", "set": 19},
    ])
    builds = [
        {"buildNames": "|".join(items), "places": places} for items, places in (
            ((lich, spear, gauntlet), [100, 0, 0, 0, 0, 0, 0, 0]),
            ((cap, cap, spear), [100, 0, 0, 0, 0, 0, 0, 0]),
            ((lich, cap, giant), [0, 75, 25, 0, 0, 0, 0, 0]),
        )
    ]
    live = load_catalog(lambda host, path, **query: data[path])
    source = LiveCatalog(lambda: live)
    source.refresh()
    feed = Feed(source)
    feed.set_capture("fixture")
    feed.update({"stage": Reading("2-2"), "gold": Reading(8), "hp": Reading(96), "level": Reading(4)}, perf_counter())

    def meta(route):
        url = urlsplit(route.request.url)
        detail = url.path.removeprefix("/meta/")
        unit = parse_qs(url.query)["id"][0]
        payload = {**data[f"/tft-stat-api/unit_detail_{detail}"], "unit": unit}
        if detail == "items":
            payload["builds"] = builds if unit == ahri else []
        route.fulfill(json=payload)

    with make_server(feed, port=0) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        page = browser.new_page()
        try:
            page.route("**/meta/**", meta)
            page.set_default_timeout(8000)
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.get_by_role("button", name="Choose a comp", exact=True).click()
            page.get_by_role("button", name="Aim for Ahri Yuumi").click()
            queue = page.locator("#queue .qcard")
            board = page.locator("#position-board")
            ahri_board = board.locator('.unit-cell[aria-label^="Ahri,"] .board-item')
            annie_board = board.locator('.unit-cell[aria-label^="Annie,"] .board-item')
            dialog = page.get_by_role("dialog", name="Item holder")
            choices = dialog.get_by_role("group", name="Item holder options").get_by_role("button")

            def receive(name):
                page.get_by_role("button", name="Explore builds", exact=True).click()
                page.locator("#owned-item-search").fill(name)
                page.get_by_role("button", name="Record owned " + name).click()
                page.get_by_role("button", name="Back to plan", exact=True).click()

            def open_assignment(name):
                page.get_by_role("button", name=re.compile(r"^Assign " + re.escape(name) + r"; holder:")).click()
                dialog.get_by_role("button", name="Item holder", exact=True).click()

            queue.filter(has=page.get_by_role("heading", name="Rabadon's Deathcap", exact=True)).get_by_role("button", name="Mark as built").click()
            receive("Lich Bane")
            expect(page.locator(f'[data-advice-item="{lich}"] .holder-build strong').first).to_have_text("Ahri · Ahri Yuumi")
            open_assignment("Lich Bane")
            expect(choices.first).to_contain_text("Ahri")
            expect(choices.first).to_contain_text("Suggested holder")
            expect(choices.nth(1)).to_contain_text("Annie")
            choices.first.click()
            expect(dialog.locator("#holder-fit")).to_contain_text("Giant Slayer")
            dialog.get_by_role("button", name="Assign item").click()
            expect(ahri_board).to_have_count(3)
            expect(board.get_by_role("button", name="Ahri: Lich Bane, Completed")).to_be_visible()
            expect(board.get_by_role("button", name="Ahri: Rabadon's Deathcap, Completed")).to_be_visible()
            expect(queue.filter(has=page.get_by_role("heading", name="Giant Slayer", exact=True))).to_have_count(1)
            expect(queue.filter(has=page.get_by_role("heading", name="Spear of Shojin", exact=True))).to_have_count(0)
            expect(queue.filter(has=page.get_by_role("heading", name="Jeweled Gauntlet", exact=True))).to_have_count(1)

            receive("Infinity Force")
            open_assignment("Infinity Force")
            choices.filter(has_text="Annie").click()
            expect(dialog.locator("#holder-fit")).to_contain_text("Spear of Shojin")
            dialog.get_by_role("button", name="Assign item").click()
            expect(annie_board).to_have_count(2)
            expect(board.get_by_role("button", name="Annie: Spear of Shojin, Planned")).to_be_visible()

            queue.filter(has=page.get_by_role("heading", name="Giant Slayer", exact=True)).get_by_role("button", name="Mark as built").click()
            receive("Deathfire Grasp")
            open_assignment("Deathfire Grasp")
            choices.filter(has_text="Ahri").click()
            expect(dialog.locator("#holder-fit")).to_contain_text("Moves Giant Slayer to Unassigned.")
            dialog.get_by_role("button", name="Assign item").click()
            expect(page.locator("#toast")).to_contain_text("Moves Giant Slayer to Unassigned.")
            expect(ahri_board).to_have_count(3)
            expect(board.get_by_role("button", name="Ahri: Deathfire Grasp, Completed")).to_be_visible()
            expect(page.get_by_role("button", name="Assign Giant Slayer; holder: unassigned")).to_be_visible()
            page.reload()
            expect(ahri_board).to_have_count(3)
            expect(page.get_by_role("button", name="Assign Giant Slayer; holder: unassigned")).to_be_visible()
            print("Assignment uses the banner's holder order and keeps MetaTFT and Academy builds within three slots")
        finally:
            page.close()
            server.shutdown()
            worker.join()


def check_anvil_priority(browser):
    data = b_patch_source()
    champions = [("DA_Gragas19", "Gragas", "Magic Tank", 2), ("DA_Evelynn19", "Evelynn", "Magic Fighter", 3),
                 ("DA_Qiyana19", "Qiyana", "Attack Fighter", 2)]
    data["/api/assets/champions"]["champions"].extend(
        {"apiName": ident, "name": name, "cost": cost, "role": role, "set": 19}
        for ident, name, role, cost in champions
    )
    standard = ["DA_GargoyleStoneplate", "DA_JeweledGauntlet", "DA_Deathblade", "DA_SpiritVisage", "DA_InfinityEdge"]
    radiant = ["DA_GargoyleStoneplate_Radiant", "DA_JeweledGauntletRadiant", "DA_DeathbladeRadiant",
               "DA_SpiritVisage_Radiant", "DA_InfinityEdgeRadiant"]
    names = ["Gargoyle Stoneplate", "Jeweled Gauntlet", "Deathblade", "Spirit Visage", "Infinity Edge"]
    assets = data["/api/assets/items"]["items"]
    for ids, kind, prefix in ((standard, "craftables", ""), (radiant, "radiants", "Radiant ")):
        known = {row["apiName"] for row in assets}
        assets.extend({"apiName": ident, "name": prefix + name, "type": kind, "set": 19}
                      for ident, name in zip(ids, names) if ident not in known)
    data["/api/tierlist/items"] = {"items_tierlists": [
        {"set": 19, "type": "radiants", "updated": "2026-12-02T15:00:00Z", "tier": {
            "D": [radiant[0]], "A": radiant[1:4], "S": [radiant[4]],
        }}
    ]}
    data["/api/tierlist/comps"]["guides"].append({
        "id": "renegade", "title": "Renegade Reroll", "tier": "S", "style": "2-Cost Reroll", "set": 19,
        "isPublic": True, "mainChampion": {"apiName": "DA_Qiyana19", "cost": 2},
        "carousel": [{"apiName": ident} for ident in standard[:3]],
        "finalComp": [
            {"apiName": "DA_Gragas19", "items": [standard[0], standard[3]], "boardIndex": 0},
            {"apiName": "DA_Evelynn19", "items": [standard[1]], "boardIndex": 14},
            {"apiName": "DA_Qiyana19", "items": [standard[2]], "boardIndex": 15},
        ],
    })
    source = LiveCatalog(lambda: load_catalog(lambda host, path, **query: data[path]))
    source.refresh()
    with make_server(Feed(source), port=0) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        page = browser.new_page()
        page.set_default_timeout(8000)
        try:
            page.route("**/meta/**", lambda route: route.fulfill(status=503))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.get_by_role("button", name="Choose a comp", exact=True).click()
            page.get_by_role("button", name="Aim for Renegade Reroll").click()
            page.get_by_role("button", name="Anvil choices", exact=True).click()
            dialog = page.locator("#anvil-dialog")
            dialog.get_by_role("button", name="Radiant", exact=True).click()
            rows = dialog.locator(".anvil-row")
            # Main carry, then the A-tier secondary carry and tank. Generic S-tier has no holder.
            expect(rows.locator(".decision-primary strong")).to_have_text([f"Radiant {names[i]}" for i in (2, 1, 3, 0, 4)])
            gauntlet = rows.nth(1)
            stoneplate = rows.nth(3)
            expect(gauntlet.locator(".anvil-fit")).to_contain_text("Evelynn")
            expect(gauntlet.locator(".meta-tier")).to_have_text("AAcademy")
            expect(stoneplate.locator(".anvil-fit")).to_contain_text("Gragas")
            expect(stoneplate.locator(".meta-tier")).to_have_text("DAcademy")

            dialog.get_by_role("button", name="Add Radiant Gargoyle Stoneplate to offers").click()
            dialog.get_by_role("searchbox").fill("Jeweled Gauntlet")
            dialog.get_by_role("searchbox").press("Enter")
            expect(rows.first.get_by_role("button", name="Recommended: take Radiant Jeweled Gauntlet from anvil")).to_be_visible()
            print("Renegade anvil priority passed for global tier, holder importance, and exact-fit precedence")
        finally:
            page.close()
            server.shutdown()
            worker.join()


def main():
    data = b_patch_source()
    implants = CYBERNETIC_IMPLANTS["apiName"]
    data["/api/assets/augments"]["augments"].append(CYBERNETIC_IMPLANTS)
    transform = {**CYBERNETIC_IMPLANTS, "apiName": "transform", "name": "Board Swap",
                 "description": "Replace all your champions with random champions. Gain 10 free rerolls."}
    data["/api/assets/augments"]["augments"].append(transform)
    for ident, name in (("new-troops", "New Troops"), ("full-replacement", "Full Replacement")):
        data["/api/assets/augments"]["augments"].append({**transform, "apiName": ident, "name": name})
    data["/api/assets/augments"]["augments"].append({**transform, "apiName": HERO, "name": "Lifeguard on Duty", "stages": ["4-2"],
        "description": "Gain a Renekton. Your strongest Renekton becomes an Attack Fighter."})
    fast, reroll = data["/api/tierlist/comps"]["guides"]
    ordered_augments = [
        ("DA_PandorasItemsIIPlus", "Pandora's Items II+"),
        ("DA_ExpectedUnexpectedness", "Expected Unexpectedness"),
        ("DA_Swiftstriker19_DeathByAThousandCuts", "Death by a Thousand Cuts"),
        ("DA_Choreographer19_DanceParty", "Dance Party"),
        ("DA_DemonVision19_Deathbringer", "Deathbringer"),
        ("DA_DemonVision19_RockAllNite", "Rock All Nite"),
        ("DA_Heavenscale19_TheImmortalJourney", "The Immortal Journey"),
        ("DA_19_ArcanistCrown", "Arcanist Crown"),
        ("DA_19_ChoreographerCrown", "Choreographer Crown"),
    ]
    academy_description = "Round start: items on your bench are randomized.\n\nGain 2 random components and 4 gold."
    tooltip_fixtures = {
        ordered_augments[0][0]: {"description": academy_description, "stages": ["4-2"]},
        ordered_augments[1][0]: {"description": "", "stages": ["4-2"]},
    }
    data["/api/assets/augments"]["augments"].extend(
        {**transform, "apiName": ident, "name": name, **tooltip_fixtures.get(ident, {})}
        for ident, name in ordered_augments
    )
    fast.update(sticker=2, difficulty="MEDIUM", mainItem={"apiName": "DA_KDA19_Emblem"}, mainAugment={"apiName": HERO},
                augments=[{"apiName": ident} for ident, _ in ordered_augments] +
                         [{"apiName": implants}, {"apiName": "level"}],
                augmentTypes=["ITEMS", "ECON", "COMBAT"],
                earlyComp=[{"apiName": "DA_19_Ahri", "items": ["DA_RabadonsDeathcap"]}],
                levelUpUnits=[{"apiName": "DA_Zeri19", "items": [ROD], "predecessors": ["TFT_Flex_Lv9"]}],
                altBuilds=[{"apiName": "DA_19_Ahri", "items": ["DA_RabadonsDeathcap"]},
                           {"apiName": "DA_Annie19", "items": [GLOVES], "trait": "TFT_Flex_Lv10"}])
    reroll.update(sticker=10, difficulty="EASY", mainAugment={"apiName": implants},
                  augments=[{"apiName": "trade"}], style="1-Cost Reroll")
    reroll["mainChampion"]["cost"] = 1
    data["/api/assets/traits"] = {"traits": [
        {"apiName": api, "id": ident, "name": label, "set": 19}
        for api, ident, label in (
            ("DA_Arcanist19", "caster-trait", "Arcanist"),
            ("DA_Swiftstriker19", "marksman-trait", "Swiftstriker"),
            ("DA_KDA19", "kda-trait", "K/DA"),
            ("DA_IonicSpark19", "spark-trait", "Ionic Spark"),
            ("DA_UnbundledTrait", "label-trait", "Unbundled trait"),
        )
    ]}
    ahri, annie, zeri = data["/api/assets/champions"]["champions"]
    ahri.update(traitKeys=[], traitContributions={"DA_Arcanist19": 1, "DA_UnbundledTrait": 1,
                                                 "DA_IonicSpark19": 0, "DA_UnpublishedTrait": 1})
    annie["traits"] = [*annie["traits"], "caster-trait"]
    zeri.update(traitKeys=[], traitContributions={"DA_Swiftstriker19": 1})
    data["/api/assets/champions"]["champions"].append({"apiName": "DA_Mel19", "name": "Mel", "set": 19, "cost": 5})
    data["/api/tierlist/augments"] = {"augments_tierlists": [
        {"set": 19, "stage": "2-1", "augmenttier": 3, "tier": {"B": ["gold"], "A": ["combat"], "C": ["reserve"]}},
    ]}
    for api_name, name, kind in (
        (EMBLEM, "Arcanist Emblem", "emblems"), (UNUSED_EMBLEM, "K/DA Emblem", "emblems"),
        (CLASSICAL, "Classical Emblem", "emblems"),
        (ARTIFACT, "Infinity Force", "ornns"), (CROSS_ITEM, "Deathfire Grasp", "ornns"),
        (UNUSED_ITEM, "Forbidden Idol", "ornns"),
        (VEST, "Chain Vest", "components"), (CLOAK, "Negatron Cloak", "components"),
    ):
        data["/api/assets/items"]["items"].append({"apiName": api_name, "name": name, "type": kind, "set": 19})
    data["/api/assets/items"]["items"].append({"apiName": STONEPLATE, "name": "Gargoyle Stoneplate",
        "type": "craftables", "set": 19, "composition": [VEST, CLOAK]})
    live = load_catalog(lambda host, path, **query: data[path])
    normalized = next(comp for comp in live.comps if comp.id == "fast")
    assert normalized.augment_types == ("ITEMS", "ECON", "COMBAT")
    assert normalized.level_up_units[0].id == "DA_Zeri19"
    source = LiveCatalog(lambda: live)
    source.refresh()
    feed = Feed(source)
    feed.set_capture("fixture")
    flags = {"round": "2-1", "rod": 2, "offers": ("gold", "combat", "reserve"), "buttons": (False, False, True)}
    shop = ShopReading(live.patch, tuple(ShopSlot(live.champions[i % 3], .98) for i in range(5)))
    stop = Event()

    def observe():
        captured = perf_counter()
        manual = feed.pending_item_scan(captured)
        stage = flags["round"]
        hud = {"gold": Reading(20, .98), "hp": Reading(), "level": Reading(4, .98),
               "stage": Reading(stage, .98), "xp": Reading("4/6", .98)}
        offer = (OfferReading(stage, live.patch, flags.get("offers", ("level", "trade", "gold")),
                              flags.get("buttons", (False, False, False))) if stage == "2-1" else None)
        tray = [(ROD, flags["rod"])] if flags["rod"] else []
        tray.extend((api, 1) for api in flags.get("advisorItems", ()))
        if flags.get("benchCompleted"):
            tray.append(("DA_JeweledGauntlet", 1))
        tray = flags.get("tray", tray)
        bench = BenchReading(live.patch, tuple(tray), .98, flags.get("unread", 0)) if not flags.get("hiddenBench") else None
        draft = CarouselReading(live.patch, stage, (Candidate(GLOVES, None, .58, .43),)) if stage == "2-4" else None
        equipped = [("DA_JeweledGauntlet", 2), (ROD, 1)]
        if flags.get("crafted"):
            equipped.append(("DA_RabadonsDeathcap", 1))
        equipped = flags.get("equipped", equipped)
        board = BoardReading(live.patch, tuple(equipped), .98, 1) if flags.get("board") else None
        overlay = next((comp for comp in live.comps if comp.id == flags.get("overlay")), None)
        if manual is not None:
            scan_failure = flags.get("scanFailure")
            feed.finish_item_scan(manual, captured, board if not scan_failure else None,
                                  bench if not scan_failure else None, scan_failure,
                                  {"boardItems": {"reason": "Return Home control visible"}})
            return
        feed.update(hud, captured, offer=offer, shop=shop, bench=bench, carousel=draft, board=board,
                    academy_pin=(live, overlay) if overlay else None,
                    held=(live.patch, (("4-2", HERO),)) if flags.get("heroTaken") else None)

    def replay_frames():
        while not stop.wait(.12):
            observe()

    observe()
    with make_server(feed, port=0) as server, sync_playwright() as playwright:
        server_thread = Thread(target=server.serve_forever)
        frames = Thread(target=replay_frames)
        server_thread.start()
        frames.start()
        chromium = Path("/usr/bin/chromium")
        bundled = Path(playwright.chromium.executable_path).is_file()
        executable = str(chromium) if not bundled and chromium.is_file() else None
        browser = playwright.chromium.launch(executable_path=executable, args=["--no-sandbox"])
        try:
            page = browser.new_page(viewport={"width": 1360, "height": 1050}, has_touch=True)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda event: errors.append(event.text) if event.text.startswith("Carousel could not start") else None)

            def serve_meta(route):
                url = urlsplit(route.request.url)
                endpoint = url.path.removeprefix("/meta/")
                if endpoint == "emblem":
                    route.fallback()
                    return
                if endpoint not in ("overall", "items"):
                    route.fulfill(status=404)
                    return
                params = parse_qs(url.query)
                unit = params["id"][0]
                response = {**data[f"/tft-stat-api/unit_detail_{endpoint}"], "unit": unit}
                if endpoint == "items" and params.get("strict") == ["1"]:
                    owned = {"DA_19_Ahri": [EMBLEM, CROSS_ITEM], "DA_Annie19": [ARTIFACT], "DA_Zeri19": [CROSS_ITEM]}.get(unit, [])
                    response["builds"] = [
                        {"places": [70, 30, 0, 0, 0, 0, 0, 0],
                         "buildNames": f"{item}|DA_RabadonsDeathcap|DA_SpearOfShojin"}
                        for item in [*owned, "TFT_Emblem_CHANGEME"]
                    ]
                    if unit == "DA_Annie19":
                        cap, shojin, gauntlet, giant = "DA_RabadonsDeathcap", "DA_SpearOfShojin", "DA_JeweledGauntlet", "DA_GiantSlayer"
                        for parts, fifth in (
                            ((cap, gauntlet), 10), ((cap, giant), 20),  # S
                            ((shojin, gauntlet), 47), ((shojin, giant), 62),  # A and B
                            ((gauntlet, giant), 74), ((giant, STONEPLATE), 95),  # C and D
                        ):
                            response["builds"].append({"places": [0, 0, 0, 100 - fifth, fifth, 0, 0, 0],
                                "buildNames": "|".join((ARTIFACT, *parts))})
                        response["builds"].append({"places": [0, 0, 0, 38, 62, 0, 0, 0],
                            "buildNames": f"{UNUSED_ITEM}|{cap}|{shojin}"})
                route.fulfill(json=response)

            page.route("**/meta/**", serve_meta)
            base = f"http://127.0.0.1:{server.server_port}"
            page.goto(base)
            expect(page.locator(".hud-badge svg")).to_have_count(5)
            expect(page.locator("#hud-hp")).to_have_text("?")
            expect(page.locator("#hud-xp")).to_have_text("4/6")
            expect(page.locator("#app-title")).to_have_text("Choose a goal comp")
            expect(page.locator("#comp-select, #queue .qcard")).to_have_count(0)
            expect(page.locator(".comp-suggestion .finder-fit-score")).to_have_count(2)
            assert feed.read()["goal"] is None
            unpinned = page.locator("#augment-popup:modal")
            expect(unpinned).to_be_visible()
            top = feed.read()["compRecommendation"]["top"][0]["name"]
            expect(page.locator("#augment-recommendation-basis")).to_have_text(f"Top-ranked comp: {top}")
            expect(page.locator("#captured-augment-verdict")).not_to_be_empty()
            page.locator("#close-captured-augments").click()
            flags["round"] = "2-2"
            expect(page.locator("#hud-stage")).to_have_text("2-2")

            frame_results = {"academy": "allowed", "meta": "allowed"}
            page.route("**/site-framing?*", lambda route: route.fulfill(
                json={"status": frame_results[parse_qs(urlsplit(route.request.url).query)["site"][0]]}))
            search_pages = [("academy", "TFTAcademy", "https://tftacademy.com/tierlist/comps"),
                            ("meta", "MetaTFT", "https://www.metatft.com")]
            for key, name, url in search_pages:
                page.route(url if key == "academy" else url + "/", lambda route: route.fulfill(
                    content_type="text/html", body='<input type="search" aria-label="Search items">'))
                trigger = page.get_by_role("button", name=name, exact=True)
                trigger.click()
                site = page.get_by_role("dialog", name=name)
                expect(site).to_be_visible()
                assert site.bounding_box()["width"] >= 1340
                link = site.get_by_role("link", name=re.compile("Open in new tab"))
                expect(link).to_have_attribute("href", url)
                expect(link).to_have_attribute("target", "_blank")
                frame = site.locator("iframe")
                expect(frame).to_have_attribute("src", url)
                search = site.frame_locator("iframe").get_by_role("searchbox", name="Search items")
                search.fill("gold")
                expect(search).to_have_value("gold")
                site.get_by_role("button", name="Close site").click()
                expect(site).to_have_count(0)

                frame_results[key] = "blocked" if key == "academy" else "unavailable"
                trigger.click()
                expect(site.get_by_role("status")).to_contain_text(
                    "This site doesn’t allow embedding." if key == "academy" else "Couldn’t reach this site here.")
                expect(frame).to_be_hidden()
                expect(link).to_have_attribute("href", url)
                page.keyboard.press("Escape")
                expect(site).to_have_count(0)
            expect(page.locator("#academy-tierlist")).to_have_attribute("target", "_blank")
            expect(page.locator("#app-title")).to_have_text("Choose a goal comp")
            expect(page.locator(".comp-suggestion h3")).to_have_text(["High Tower Fast 9", "Moon Reroll"])
            icons = page.locator(".comp-suggestion .comp-icon")
            expect(icons).to_have_count(2)
            expect(icons.first.locator(".comp-portrait")).to_have_css("background-color", "rgb(168, 85, 247)")
            expect(icons.first.get_by_role("img", name="Rising")).to_be_visible()
            expect(icons.first.locator(".comp-feature img").last).to_have_attribute("src", "/item-icons/DA_KDA19_Emblem")
            expect(icons.last.locator(".comp-portrait")).to_have_css("background-color", "rgb(172, 172, 172)")
            expect(icons.last.get_by_role("img", name="B Tier")).to_be_visible()
            expect(icons.last.locator(".comp-feature img")).to_have_attribute("src", "/augment-icons/" + implants)
            page.locator(".comp-suggestion h3").first.click()
            flags["round"] = "2-1"
            expect(page.locator("#captured-augment-verdict")).to_have_text("REROLL Fortune Reserve first")
            expect(page.locator("#augment-recommendation-basis")).to_have_text("Goal: High Tower Fast 9")
            expect(page.locator("#app-title")).to_have_text("Goal: High Tower Fast 9")
            expect(page.locator("#capture-augments .offer-tier")).to_have_text(["B", "A", "C"])
            dialog = page.locator("#augment-popup:modal")
            expect(dialog).to_be_visible()
            box = dialog.bounding_box()
            assert abs(box["x"] + box["width"] / 2 - 680) < 1 and abs(box["y"] + box["height"] / 2 - 525) < 1, box
            assert dialog.evaluate("el => getComputedStyle(el).maxWidth") == page.locator("#anvil-dialog").evaluate("el => getComputedStyle(el).maxWidth")
            expect(page.get_by_text("Don’t take this one", exact=True)).to_have_count(0)
            flags.pop("offers")
            flags.pop("buttons")
            flags["round"] = "2-2"
            expect(dialog).to_have_count(0)
            expect(page.locator("#app-title")).to_have_text("Goal: High Tower Fast 9")
            explorer_results = {"data": [
                {"unit_items": f"DA_Mel19&{CLASSICAL}", "placement_count": [2641, 2043, 2146, 2219, 2315, 2178, 2023, 1742]},
                {"unit_items": f"DA_19_Ahri&{CLASSICAL}", "placement_count": [0, 0, 0, 0, 200, 0, 0, 0]},
                {"unit_items": f"DA_Annie19&{UNUSED_EMBLEM}", "placement_count": [200, 0, 0, 0, 0, 0, 0, 0]},
                {"unit_items": f"DA_Zeri19&{CLASSICAL}&{EMBLEM}", "placement_count": [300, 0, 0, 0, 0, 0, 0, 0]},
                {"unit_items": f"DA_Zeri19&{EMBLEM}", "placement_count": [99, 0, 0, 0, 0, 0, 0, 0]},
            ]}
            explorer = page.locator("#emblem-explorer")
            with patch("companion.service.get_json", return_value=explorer_results) as meta:
                page.get_by_role("button", name="Explore emblems", exact=True).click()
                for emblem, holders in ((CLASSICAL, ["Mel", "Ahri"]), (UNUSED_EMBLEM, ["Annie"]), (EMBLEM, [])):
                    explorer.locator(f'[data-explore-emblem="{emblem}"]').click()
                    results = explorer.locator("#emblem-meta-results")
                    expect(results).to_contain_text("Patch 19.1b")
                    expect(results.locator(".emblem-holder strong")).to_have_text(holders)
                    if emblem == CLASSICAL:
                        expect(results.locator(".emblem-holder").first).to_contain_text(re.compile(r"17.?307 samples"))
                    if not holders:
                        expect(results).to_contain_text("Too few MetaTFT samples to rank holders for this emblem.")
                    explorer.get_by_role("button", name="All emblems", exact=True).click()
                explorer.get_by_role("button", name="Close emblem explorer").click()
            assert [call.kwargs["item"] for call in meta.call_args_list] == [CLASSICAL, UNUSED_EMBLEM, EMBLEM]
            assert all(call.kwargs["patch"] == "19.1" and call.kwargs["b_patch"] == "b" for call in meta.call_args_list)
            expect(page.locator("#pinned-comp-icon .comp-sticker")).to_have_attribute("aria-label", "Rising")
            expect(page.locator(".brand > svg")).to_be_hidden()
            guide_panel = page.get_by_role("region", name="Academy build")
            expect(guide_panel).to_be_visible()
            normal_viewport = page.viewport_size
            page.set_viewport_size({"width": 3440, "height": 1440})
            strip = page.locator("#owned-items-strip")
            queue = page.get_by_role("region", name="Build Queue for High Tower Fast 9")
            expect(page.locator("#owned-items-strip + .build-queue")).to_have_count(1)
            strip_box = strip.bounding_box()
            queue_box = queue.bounding_box()
            guide_box = guide_panel.bounding_box()
            assert strip_box["x"] == queue_box["x"] and strip_box["width"] == queue_box["width"]
            assert queue_box["y"] >= strip_box["y"] + strip_box["height"]
            assert queue_box["x"] > guide_box["x"] + guide_box["width"]
            for panel in (strip, queue.locator(".qcard").first, page.locator(".shopping")):
                expect(panel).to_be_in_viewport(ratio=1)

            rows = queue.locator(".qcard h3")
            initial_order = ["Rabadon's Deathcap", "Jeweled Gauntlet"]
            expect(rows).to_have_text(initial_order)
            grip = queue.get_by_role("button", name="Reorder Rabadon's Deathcap")
            for key in ("Space", "ArrowDown", "Enter"):
                grip.press(key)
            expect(rows).to_have_text(initial_order[::-1])
            queue.get_by_role("button", name="Reset order").click()
            expect(rows).to_have_text(initial_order)

            expect(guide_panel.get_by_role("heading", name="High Tower Fast 9 · Fast 9 (Medium)", exact=True)).to_be_visible()
            traits = guide_panel.get_by_role("group", name="Final comp traits")
            expect(traits.get_by_role("img")).to_have_count(2)
            arcanist = traits.get_by_role("img", name="Arcanist 2", exact=True)
            expect(arcanist.locator("img")).to_have_attribute("src", "/trait-icons/DA_Arcanist19")
            expect(arcanist.locator("img")).to_be_visible()
            expect(arcanist).to_have_attribute("title", "Arcanist 2")
            fallback = traits.get_by_role("img", name="Unbundled trait 1", exact=True)
            expect(fallback.locator(".academy-trait-name")).to_be_visible()
            expect(fallback.locator("img")).to_be_hidden()
            expect(traits.get_by_role("img", name=re.compile("Ionic Spark|Swiftstriker"))).to_have_count(0)
            augment_icons = guide_panel.locator(".academy-build-augment")
            expect(augment_icons).to_have_count(8)

            def check_panel_entry(entry, image, name):
                label = entry.locator(".academy-build-label")
                expect(label).to_have_text(name)
                expect(label).to_be_visible()
                expect(label).to_have_css("font-size", "16px")
                expect(image).to_be_visible()
                expect(image).to_have_css("width", "60px")
                expect(image).to_have_css("height", "60px")
                bounds = image.bounding_box()
                assert label.bounding_box()["x"] >= bounds["x"] + bounds["width"], name

            for index, (ident, name) in enumerate(ordered_augments[:8]):
                entry = augment_icons.nth(index)
                image = entry.locator("img")
                expect(image).to_have_attribute("src", "/augment-icons/" + ident)
                check_panel_entry(entry, image, name)
            tooltip = guide_panel.get_by_role("tooltip")
            first_augment = augment_icons.first
            first_augment.hover()
            expect(tooltip.locator("strong")).to_have_text(ordered_augments[0][1])
            expect(tooltip.locator("p")).to_have_text(academy_description)
            tooltip.hover()
            expect(tooltip).to_be_visible()
            page.keyboard.press("Escape")
            expect(tooltip).to_have_count(0)
            first_augment.tap()
            expect(tooltip.locator("p")).to_have_text(academy_description)
            guide_panel.locator("#academy-build-title").tap()
            expect(tooltip).to_have_count(0)
            nearby_augment = augment_icons.nth(2)
            nearby_augment.hover()
            expect(tooltip.locator("strong")).to_have_text(ordered_augments[2][1])
            augment_icons.nth(1).focus()
            # Popup geometry can fire boundary events without a mouse move.
            nearby_augment.dispatch_event("pointerover", {"pointerType": "mouse"})
            expect(tooltip).to_have_text(ordered_augments[1][1])
            expect(tooltip.locator("p")).to_be_hidden()
            page.keyboard.press("Escape")
            expect(tooltip).to_have_count(0)
            expect(guide_panel.locator("#academy-augment-types")).to_have_text("Items › Econ › Combat")
            expected_units = [
                ("early", "Ahri", "Rabadon's Deathcap"), ("flex", "Zeri", "Needlessly Large Rod"),
                ("flex", "Annie", "Sparring Gloves"), ("alternate", "Ahri", "Rabadon's Deathcap"),
                ("alternate", "Annie", "Sparring Gloves"),
            ]
            groups = guide_panel.locator("[data-guide-group] > h3")
            expect(groups).to_have_text(["Augments", "Early units", "Flex units", "Alt builds"])
            expect(guide_panel.locator('[data-guide-group="augments"] #academy-augment-types')).to_be_visible()
            expect(guide_panel.locator(".academy-build-roster [data-guide-group]")).to_have_count(2)
            for group, champion, item in expected_units:
                portrait = page.locator(f'img.academy-champion[title="{champion}"]')
                unit = guide_panel.locator(f"[data-guide-group='{group}'] li", has=portrait)
                check_panel_entry(unit, unit.locator("img.academy-champion"), champion)
                item_icon = unit.locator(f'img[title="{item}"]')
                expect(item_icon).to_be_visible()
                expect(item_icon).to_have_css("width", "19px")
                expect(unit).not_to_contain_text(item)
            expect(guide_panel.locator('[data-guide-group="flex"] li', has_text="Zeri")).to_contain_text("Lv. 9")
            page.set_viewport_size(normal_viewport)
            page.get_by_role("button", name="Explore builds", exact=True).click()
            expect(guide_panel).to_be_visible()
            expect(queue).to_be_hidden()
            page.get_by_role("button", name="Back to plan", exact=True).click()
            expect(queue).to_be_visible()
            expect(page.locator("#position-board .hex-row")).to_have_count(4)
            expect(page.locator("#position-board .hex-row > .board-cell")).to_have_count(28)
            expect(page.locator("#position-board .hex-row").nth(3).locator(".board-cell").nth(3)).to_contain_text("Ahri")
            expect(page.locator("#position-board .board-stars")).to_have_count(0)
            expect(page.locator("#position-board .board-item").first).to_be_visible()
            expect(page.locator("#position-board .unplaced-units")).to_contain_text("Position not supplied by Academy")
            expect(page.locator("#position-board .unplaced-units")).to_contain_text("Annie")
            expect(page.locator("#shop-slots [data-call='buy']").first).to_be_visible()
            page.wait_for_function("""() => JSON.parse(localStorage.getItem('carousel-metatft-v2') || '[]')
              .some(row => row.unit === 'DA_19_Ahri' && row.patch === '19.1b' && row.builds.length)""")

            for name in ("Export backup", "Import backup", "Import a game", "Mark made", "Reset all saved data",
                         "Run checks", "How it works", "Data & keys", "Diagnostics"):
                expect(page.get_by_role("button", name=name, exact=True)).to_have_count(0)
            expect(page.locator('a[href="/status"], #settings-dialog, #help, #utility-menu')).to_have_count(0)
            expect(page.get_by_role("button", name="New game", exact=True)).to_be_visible()
            expect(page.locator(".footer #refresh-live-data")).to_be_visible()
            paste = """code => {
              const data = new DataTransfer();
              data.setData('text/plain', code);
              document.body.dispatchEvent(new ClipboardEvent('paste', {clipboardData:data, bubbles:true, cancelable:true}));
            }"""
            page.evaluate(paste, PARITY["codes"]["loop01"].replace("TFTSet18", "TFTSet19"))
            expect(page.locator("#app-title")).to_have_text("Goal: Moon Reroll")
            expect(page.locator("#position-board .board-stars").last).to_have_text("★★★")
            page.evaluate(paste, PARITY["codes"]["fast02"].replace("TFTSet18", "TFTSet19"))
            expect(page.locator("#app-title")).to_have_text("Goal: High Tower Fast 9")

            rod = page.locator('#owned-items [data-item="DA_Component_NeedlesslyLargeRod"]')
            expect(rod).to_have_text("×2")
            strip = page.locator("#owned-items-strip")
            expect(strip).to_be_visible()
            expect(page.locator("#next-build")).to_have_count(0)
            badge = page.locator(".shopping .panelhead #next-item-badge")
            expect(badge).to_contain_text("Next: Rabadon's Deathcap")
            assert badge.bounding_box()["height"] < 40
            expect(page.locator("#component-rail, #bench, #receive-open, #receive-dialog, [data-action='gain']")).to_have_count(0)
            expect(page.locator('#capture-craftable img[title="Rabadon\'s Deathcap"]')).to_be_visible()

            selectors = ("#position-board", "#shopping", "#owned-items", "#queue", "#shop-slots", "#capture-augments")
            stop.set()
            frames.join()
            flags["round"] = "2-1"
            observe()
            fresh = feed.read()
            expect(dialog).to_be_visible()
            bounds = [page.locator(selector).bounding_box() for selector in selectors]
            first_verdict = fresh["augment"]["popup"]["verdict"]
            with patch("companion.service.perf_counter", return_value=perf_counter() + 3):
                expired = feed.read()
            modes = []
            selected = [fresh]

            def serve_poll(route):
                current = selected[0]
                modes.append(current["status"])
                route.fulfill(json=current)

            page.route("**/state", serve_poll)
            for attempt in range(12):
                selected[0] = expired if attempt % 2 == 0 else fresh
                with page.expect_response("**/state"):
                    pass
                expect(rod).to_contain_text("×2")
                expect(page.locator("#augment-popup")).to_be_visible()
                expect(page.locator("#captured-augment-verdict")).to_have_text("TAKE " + first_verdict["name"])
                expect(page.locator("#capture-augments article")).to_have_count(3)
                expect(page.locator("#shop-slots h4").first).to_have_text("Ahri")
                if attempt % 2 == 0:
                    expect(page.locator("#shop-slots [data-call='buy'][data-stale='true']").first).to_be_visible()
                else:
                    expect(page.locator("#shop-slots [data-call='buy']").first).to_be_visible()
                actual = [page.locator(selector).bounding_box() for selector in selectors]
                assert actual == bounds, list(zip(selectors, bounds, actual))
            assert "stale" in modes and "live" in modes

            flags["round"] = "2-4"
            observe()
            selected[0] = feed.read()
            expect(page.locator("#carousel-map .pick")).to_have_count(1)
            expect(page.locator("#carousel-pick strong")).to_have_text("Take Sparring Gloves")
            expect(page.locator("#carousel-map .pick")).to_contain_text("Sparring Gloves")

            carousel = selected[0]["carousel"]
            trace = json.loads(Path(__file__).with_name("fixtures").joinpath("carousel_motion.json").read_text())
            samples = trace["samples"]
            priority = [{"id": item["itemId"], "name": item["item"]} for item in reversed(samples[0]["candidates"])]
            priority.sort(key=lambda item: 0 if item["id"] == "DA_Component_TearOfTheGoddess" else 1)
            reason = "Negatron Cloak hasn’t dropped yet and has more chances in later rounds."
            priority[0]["oddsReason"] = reason

            def ring_frame(index):
                captured = samples[index]
                selected[0] = {**selected[0], "carousel": {
                    **carousel, "sample": carousel["sample"] + captured["sampleMs"] / 1000,
                    "sampleAgeMs": captured["ageMs"], "priority": priority, "candidates": captured["candidates"],
                }}
                with page.expect_response("**/state"):
                    pass

            ring_frame(0)
            expect(page.locator("#carousel-map .ring-marker")).to_have_count(4)
            expect(page.locator("#carousel-pick strong")).to_have_text("Take Tear of the Goddess")
            expect(page.locator("#carousel-pick")).to_contain_text(reason)
            expect(page.locator("#shopping [data-action='pin']").first).to_have_attribute("data-id", "TearOfTheGoddess")
            page.evaluate("""() => {
              const map = document.querySelector('#carousel-map');
              window.originalRing = [...map.children];
              window.ringChanges = [];
              new MutationObserver(events => {
                for (const event of events) window.ringChanges.push([event.addedNodes.length, event.removedNodes.length]);
              }).observe(map, {childList: true});
            }""")
            ring_frame(1)
            ring_frame(2)
            page.wait_for_timeout(820)
            neutral = [{k: v for k, v in row.items() if k != "oddsReason"} for row in priority]
            neutral.sort(key=lambda row: row["id"] != ROD)
            selected[0] = {**selected[0], "carousel": {**selected[0]["carousel"], "fresh": False, "priority": neutral}}
            expect(page.locator("#carousel-ring")).to_have_attribute("data-stale", "true")
            expect(page.locator("#carousel-pick strong")).to_have_text("Take Needlessly Large Rod")
            expect(page.locator("#carousel-pick")).not_to_contain_text(reason)
            expect(page.locator("#shopping [data-action='pin']").first).to_have_attribute("data-id", "NeedlesslyLargeRod")
            assert page.evaluate("ringChanges.length === 0"), page.evaluate("ringChanges")
            page.evaluate("window.lateRingPosition = originalRing[0].style.transform")
            page.wait_for_function("() => originalRing[0].style.transform !== lateRingPosition", timeout=500)
            ring_frame(3)
            ring_frame(4)
            expect(page.locator("#carousel-pick strong")).to_have_text("Take Needlessly Large Rod")
            expect(page.locator("#carousel-pick")).to_contain_text("Tear of the Goddess is gone")
            expect(page.locator("#carousel-pick")).not_to_contain_text(reason)
            expect(page.locator("#carousel-map .ring-marker")).to_have_count(3)
            assert page.evaluate("""() => {
              const map = document.querySelector('#carousel-map');
              return [...map.children].every(marker => originalRing.includes(marker))
                && originalRing.find(marker => marker.textContent === 'Needlessly Large Rod').classList.contains('pick')
                && ringChanges.length === 1 && ringChanges[0][0] === 0 && ringChanges[0][1] === 1;
            }"""), page.evaluate("ringChanges")
            flags.update({"round": "2-5", "board": True, "benchCompleted": True, "rod": 0})
            observe()
            selected[0] = feed.read()
            board_count = page.locator('#completed [aria-label="Jeweled Gauntlet ×2 on board"]')
            bench_count = page.locator('#completed [aria-label="Jeweled Gauntlet ×1 on bench"]')
            expect(board_count).to_be_visible()
            expect(bench_count).to_be_visible()
            expect(page.locator("#completed-total")).to_have_text("3")
            expect(rod).to_have_count(0)
            expect(page.locator('#owned-items [data-item="DA_JeweledGauntlet"]')).to_have_text("×3")
            expect(page.locator("#queue .qcard", has_text="Jeweled Gauntlet")).to_have_count(0)
            flags["crafted"] = True
            observe()
            selected[0] = feed.read()
            expect(page.locator("#owned-items [data-item='DA_RabadonsDeathcap']")).to_have_text("×1")
            expect(badge).to_have_text("Queue complete")
            expect(page.locator("#queue .qcard")).to_have_count(0)
            flags["board"] = False
            flags["hiddenBench"] = True
            observe()
            selected[0] = feed.read()
            expect(board_count).to_be_visible()
            expect(bench_count).to_be_visible()
            assert not selected[0]["inventory"]["observedCompleted"]
            flags.update({"round": "4-5", "rod": 2, "hiddenBench": False})
            observe()
            selected[0] = feed.read()
            expect(rod).to_contain_text("×2")
            flags.update({"round": "4-6", "rod": 0, "unread": 1})
            observe()
            selected[0] = feed.read()
            flags.update({"round": "2-1", "offers": (implants, "trade", "gold")})
            observe()
            selected[0] = feed.read()
            cybernetic = page.locator("#capture-augments article").filter(has_text="Cybernetic Implants")
            expect(cybernetic).to_have_attribute("data-call", "never")
            expect(cybernetic).to_contain_text("Attack Damage is a poor fit for High Tower Fast 9 (AP).")
            flags["offers"] = ("transform", "trade", "gold")
            observe()
            selected[0] = feed.read()
            board_swap = page.locator("#capture-augments article").filter(has_text="Board Swap")
            expect(board_swap).to_have_attribute("data-call", "never")
            expect(board_swap).to_contain_text("Replaces your board")
            expect(board_swap.locator(".offer-tier")).to_be_visible()
            flags["offers"] = ("transform", "new-troops", "full-replacement")
            observe()
            selected[0] = feed.read()
            expect(page.locator("#captured-augment-verdict")).to_have_text("None of these fit High Tower Fast 9")
            expect(page.locator("#capture-augments [data-call='take']")).to_have_count(0)
            flags["round"] = "2-2"
            observe()
            selected[0] = feed.read()
            expect(dialog).to_have_count(0)
            flags.update({"round": "2-1", "offers": ("level", "trade", "gold")})
            observe()
            selected[0] = feed.read()
            expect(cybernetic).to_have_count(0)
            expect(page.locator("#capture-augments [data-call='take']")).to_contain_text("Level Up!")
            expect(page.locator("#captured-augment-verdict")).to_have_text("TAKE Level Up!")
            first_card = page.locator("#capture-augments article").first
            first_card.evaluate("card => { card.dataset.identityCheck = 'stable'; }")
            flags["offers"] = (None, "trade", "gold")
            observe()
            selected[0] = feed.read()
            expect(first_card).to_contain_text("Level Up!")
            expect(first_card).to_have_attribute("data-identity-check", "stable")
            expect(page.locator("#captured-augment-verdict")).to_have_text("TAKE Level Up!")
            expect(page.locator("#augment-recommendation-basis")).to_have_text("Goal: High Tower Fast 9")

            flags["offers"] = ("level", "trade", "gold")
            observe()
            selected[0] = feed.read()
            expect(page.locator("#captured-augment-verdict")).to_have_text("TAKE Level Up!")
            old_popup = selected[0]["augment"]["popup"]
            assert feed.set_comp("loop")
            new_plan = feed.read()
            selected[0] = {**new_plan, "augment": {**new_plan["augment"], "popup": old_popup}}
            expect(page.locator("#app-title")).to_have_text("Goal: Moon Reroll")
            expect(dialog).to_be_visible()
            expect(page.locator("#augment-recommendation-basis")).to_be_visible()
            expect(page.locator("#captured-augment-verdict")).to_have_text("Waiting for advice for Moon Reroll")
            selected[0] = new_plan
            expect(page.locator("#augment-recommendation-basis")).to_have_text("Goal: Moon Reroll")
            expect(page.locator("#captured-augment-verdict")).to_have_text("TAKE Trade Sector")
            page.get_by_role("button", name="Close captured augment choices").click()
            page.goto(base + "/status")
            expect(page.locator("summary", has_text="Capture and OCR diagnostics")).to_be_visible()
            assert not errors, errors

            feed.clear_plan()
            flags.update({"overlay": "fast", "rod": 2, "unread": 0, "round": "2-2"})
            observe()
            observe()
            overlay_page = browser.new_page(viewport={"width": 1360, "height": 1050})
            overlay_page.on("pageerror", lambda error: errors.append(str(error)))
            overlay_page.route("**/meta/**", serve_meta)
            overlay_page.goto(base)
            title = overlay_page.locator("#app-title")
            detected = overlay_page.locator("#academy-comp-suggestion")
            expect(title).to_have_text("Choose a goal comp")
            expect(overlay_page.locator("#queue .qcard")).to_have_count(0)
            expect(detected).to_have_text("Detected: High Tower Fast 9")
            expect(detected).to_be_visible()
            flags["overlay"] = "loop"
            observe()
            observe()
            expect(detected).to_have_text("Detected: Moon Reroll")
            overlay_page.reload()
            expect(detected).to_have_text("Detected: Moon Reroll")
            expect(title).to_have_text("Choose a goal comp")
            assert feed.read()["pin"] == {"id": None, "source": None}
            flags["overlay"] = "fast"
            observe()
            observe()
            expect(detected).to_have_text("Detected: High Tower Fast 9")
            detected.click()
            expect(title).to_have_text("Goal: High Tower Fast 9")
            expect(overlay_page.locator('#position-board [aria-label="Ahri, Academy target 2 stars"]')).to_be_visible()
            expect(overlay_page.locator("#queue .qcard").first).to_be_visible()
            overlay_page.wait_for_function("""async () => {
              const {pin} = await (await fetch('/state')).json();
              return pin.id === 'fast' && pin.source === 'manual';
            }""")
            flags["overlay"] = "loop"
            observe()
            observe()
            assert feed.read()["pin"] == {"id": "fast", "source": "manual"}
            expect(title).to_have_text("Goal: High Tower Fast 9")

            overlay_page.get_by_role("button", name="New game", exact=True).click()
            overlay_page.wait_for_function("""async () => {
              const state = await (await fetch('/state')).json();
              return state.pin.id === null && state.pin.source === null && state.match === 1 && state.game === null;
            }""")
            expect(title).to_have_text("Choose a goal comp")
            expect(overlay_page.locator("#hud-gold")).to_have_text("?")
            expect(overlay_page.locator("#undo")).to_be_disabled()
            expect(overlay_page.locator("#owned-empty")).to_have_text("No items detected yet.")
            expect(overlay_page.locator(".comp-suggestion .finder-fit-score")).to_have_count(2)
            observe()
            observe()
            expect(detected).to_have_text("Detected: Moon Reroll")
            expect(title).to_have_text("Choose a goal comp")
            expect(overlay_page.locator(".comp-suggestion .finder-fit-score")).to_have_count(2)
            assert feed.read()["pin"] == {"id": None, "source": None}
            detected.click()
            expect(title).to_have_text("Goal: Moon Reroll")
            flags["advisorItems"] = (EMBLEM, UNUSED_EMBLEM, ARTIFACT, CROSS_ITEM, UNUSED_ITEM)
            observe()
            cards = overlay_page.locator("#goal-item-cards")
            emblem = cards.locator(f'[data-advice-item="{EMBLEM}"]')
            expect(emblem).to_contain_text("Ahri · High Tower Fast 9")
            expect(emblem.locator('.holder-build img[title="Arcanist Emblem"]')).to_be_visible()
            expect(emblem).not_to_contain_text("Arcanist Emblem")
            expect(cards.locator(f'[data-advice-item="{UNUSED_EMBLEM}"]')).to_have_text("No matching build.")
            artifact = cards.locator(f'[data-advice-item="{ARTIFACT}"]')
            expect(artifact).to_contain_text("Annie · Moon Reroll")
            expect(artifact).to_contain_text("MetaTFT across comps")
            expect(artifact.locator(".meta-tier b")).to_have_text(list("SABCD"))
            expect(artifact.locator('[data-recommended="true"] b')).to_have_text(list("SA"))
            expect(artifact.locator('[data-recommended="false"] b')).to_have_text(list("BCD"))
            fallback = cards.locator(f'[data-advice-item="{CROSS_ITEM}"]')
            expect(fallback).to_have_text("Try Annie, the Academy guide’s main carry for Moon Reroll.")
            expect(fallback.locator(".holder-build, .meta-tier")).to_have_count(0)
            below = cards.locator(f'[data-advice-item="{UNUSED_ITEM}"]')
            expect(below.locator('.holder-build img[title="Forbidden Idol"]')).to_be_visible()
            expect(below.locator('.meta-tier[data-recommended="false"] b')).to_have_text("B")
            expect(title).to_have_text("Goal: Moon Reroll")
            for ident, label in (("shopping-title", "Carousel priorities"), ("queue-title", "Build Queue"),
                                 ("capture-shop-title", "Shop"), ("goal-item-title", "Item advice")):
                expect(overlay_page.locator(f"#{ident}")).to_have_text(f"{label} for Moon Reroll")
            overlay_page.get_by_role("button", name="Anvil choices", exact=True).click()
            expect(overlay_page.locator("#anvil-dialog-title")).to_have_text("Anvil choices for Moon Reroll")
            overlay_page.keyboard.press("Escape")
            emblem.get_by_role("button", name="Pivot to High Tower Fast 9", exact=True).click()
            expect(title).to_have_text("Goal: High Tower Fast 9")
            overlay_page.wait_for_function("""async () => {
              const {goal} = await (await fetch('/state')).json();
              return goal?.id === 'fast' && goal?.source === 'manual';
            }""")

            assert feed.set_comp("loop")
            flags.update(round="4-6", board=True, equipped=(), tray=[(VEST, 1), (CLOAK, 1)])
            observe()
            expect(title).to_have_text("Goal: Moon Reroll")
            strips = overlay_page.locator("#owned-items .owned-column")
            expect(strips).to_have_count(2)
            expect(strips.first.locator(".owned-item")).to_have_text(["×1", "×1"])
            expect(strips.first.locator("img")).to_have_count(2)
            assert strips.first.bounding_box()["x"] < strips.last.bounding_box()["x"]
            assert strips.first.bounding_box()["y"] == strips.last.bounding_box()["y"]
            flags.update(heroTaken=True, hiddenBench=True, equipped=[(STONEPLATE, 1)])
            observe()
            expect(title).to_have_text("Goal: High Tower Fast 9")
            expect(overlay_page.locator("#comp-alternative-title")).to_have_text("Locked in by Lifeguard on Duty")
            taken = overlay_page.get_by_role("region", name="Taken augments")
            expect(taken.get_by_role("img", name="Lifeguard on Duty")).to_be_visible()
            expect(overlay_page.locator(".comp-pivot-button")).to_be_hidden()
            expect(strips.first).to_be_empty()
            expect(strips.last.locator(f'[data-item="{STONEPLATE}"]')).to_have_text("×1")
            expect(strips.last.locator("img")).to_have_count(1)
            expect(overlay_page.get_by_text("location unknown", exact=False)).to_have_count(0)

            # No bench contents are recorded. The queue still completes the
            # selected copy and Restore returns it without adding components.
            queued = overlay_page.locator("#queue .qcard").first
            expect(queued).to_be_visible()
            marked = queued.locator("h3").inner_text()
            queued.get_by_role("button", name="Mark as built", exact=True).click()
            restore = overlay_page.locator("#completed [data-action='restore']").first
            expect(restore).to_be_visible()
            expect(overlay_page.locator("#completed .completeitem").first).to_have_attribute("title", re.compile(re.escape(marked)))
            holder = overlay_page.locator("#completed .completed-holder").first
            viewport = overlay_page.viewport_size
            for width, height in ((1440, 900), (3440, 1440)):
                overlay_page.set_viewport_size({"width": width, "height": height})
                holder.click()
                holder_dialog = overlay_page.get_by_role("dialog", name="Item holder")
                select = holder_dialog.locator("#holder-select")
                choice = select.input_value() or "Unassigned"
                # A full final lineup must scroll; the pinned fixture only has two units.
                select.evaluate("""el => {
                  for (let i = 0; i < 9; i++) el.add(new Option('Fixture champion ' + i), 1);
                }""")
                holder_dialog.get_by_role("button", name="Item holder", exact=True).press("ArrowDown")
                search = holder_dialog.get_by_role("searchbox", name="Search item holder")
                expect(search).to_be_focused()
                popup = holder_dialog.locator(".icon-select-popup")
                assign = holder_dialog.get_by_role("button", name="Assign item")
                bounds = holder_dialog.bounding_box()
                for box in (popup.bounding_box(), assign.bounding_box()):
                    assert bounds["y"] <= box["y"] and box["y"] + box["height"] <= bounds["y"] + bounds["height"]
                expect(search).to_be_in_viewport(ratio=1)
                expect(assign).to_be_in_viewport(ratio=1)
                options = holder_dialog.get_by_role("group", name="Item holder options")
                last_option = options.get_by_role("button").last
                search.press("End")
                expect(last_option).to_be_focused()
                expect(last_option).to_be_in_viewport(ratio=1)
                assert options.evaluate("el => el.scrollTop") > 0
                search.fill(choice)
                expect(options.get_by_role("button")).to_have_count(1)
                search.press("Enter")
                assign.click()
                expect(holder_dialog).to_have_count(0)
            overlay_page.set_viewport_size(viewport)
            overlay_page.locator("#position-board .board-champion").first.click()
            reference = overlay_page.locator("#meta-reference")
            expect(reference).to_be_visible()
            for label in ("Champion", "Containing item"):
                reference.get_by_role("button", name=label, exact=True).click()
                search = reference.get_by_role("searchbox", name=f"Search {label.lower()}")
                expect(search).to_be_in_viewport(ratio=1)
                popup = reference.locator(".icon-select-popup:visible").bounding_box()
                box = reference.bounding_box()
                assert box["y"] <= popup["y"] and popup["y"] + popup["height"] <= box["y"] + box["height"]
                search.press("Escape")
            reference.get_by_role("button", name="Close builds").click()
            restore.click()
            expect(overlay_page.locator("#queue .qcard h3", has_text=marked).first).to_be_visible()
            expect(strips.first).to_be_empty()
            queued.locator(".pivot-trigger").click()
            replacement = overlay_page.locator("#pivot-dialog")
            replacement.locator("#pivot-search").fill("Giant Slayer")
            off_list = replacement.locator('.pivot-option', has=overlay_page.locator('img[title="Giant Slayer"]'))
            off_list.get_by_role("button", name="Mark as built", exact=True).click()
            expect(overlay_page.locator('#completed .completeitem[title^="Giant Slayer"] [data-action="restore"]')).to_be_visible()

            scan = overlay_page.get_by_role("button", name="Analyze items now")
            flags["scanFailure"] = "Return to your board to scan items."
            with overlay_page.expect_response(lambda response: response.url.endswith("/analyze-items")):
                scan.click()
            observe()
            expect(overlay_page.locator("#item-scan-note")).to_have_text("Return to your board to scan items.")
            expect(strips.last.locator(f'[data-item="{STONEPLATE}"]')).to_have_text("×1")
            flags.pop("scanFailure")
            flags["equipped"] = [(STONEPLATE, 2)]
            with overlay_page.expect_response(lambda response: response.url.endswith("/analyze-items")):
                scan.click()
            observe()
            expect(strips.last.locator(f'[data-item="{STONEPLATE}"]')).to_have_text("×2")
            expect(overlay_page.locator("#item-scan-note")).to_be_empty()
            overlay_page.evaluate(paste, PARITY["codes"]["loop01"].replace("TFTSet18", "TFTSet19"))
            expect(title).to_have_text("Goal: High Tower Fast 9")
            expect(overlay_page.get_by_role("region", name="Academy build")).to_be_visible()
            unavailable = feed.read()
            unavailable["inputs"]["catalogRevision"] = None
            unavailable["augment"]["dataStatus"] = "unavailable"
            overlay_page.route("**/state", lambda route: route.fulfill(json=unavailable))
            expect(overlay_page.get_by_role("region", name="Academy build")).to_be_visible()
            expect(overlay_page.locator("#academy-build-content")).to_have_text("Academy guide unavailable.")
            expect(overlay_page.locator("#live-data-warning")).to_have_text(
                "Live data unavailable — showing bundled recipes (Patch 18.7)")
            expect(overlay_page.get_by_role("group", name="Final comp traits")).to_have_count(0)

            def serve_mixed_board(route):
                response = route.fetch()
                snapshot = response.json()
                guide = next(guide for guide in snapshot["guides"] if guide["id"] == "fast")
                guide["finalComp"][1]["boardIndex"] = 1
                guide["finalComp"].extend({"apiName": "DA_Zeri19", "stars": stars, "boardIndex": position,
                                           "items": [UNUSED_EMBLEM]} for stars, position in ((3, 22), (2, 23)))
                emblem = next(item for item in snapshot["items"] if item["apiName"] == UNUSED_EMBLEM)
                emblem["targetRules"] = {"grantsTrait": "DA_KDA19"}
                route.fulfill(response=response, json=snapshot)

            mixed_page = browser.new_page()
            mixed_page.route("**/catalog", serve_mixed_board)
            mixed_page.route("**/meta/**", serve_meta)
            mixed_page.goto(base)
            board = mixed_page.locator("#position-board")
            mixed_traits = mixed_page.get_by_role("group", name="Final comp traits")
            expect(mixed_traits.get_by_role("img")).to_have_count(4)
            expect(mixed_traits.get_by_role("img", name="K/DA 1", exact=True)).to_be_visible()
            expect(mixed_traits.get_by_role("img", name="Swiftstriker 1", exact=True)).to_be_visible()
            for label, stars in (("Annie, Academy target 1 star", 1), ("Ahri, Academy target 2 stars", 2),
                                 ("Zeri, Academy target 3 stars", 3)):
                cell = board.locator(f'.hex-row .unit-cell[aria-label="{label}"]')
                expect(cell).to_be_visible()
                banner = cell.locator(".board-stars")
                if stars == 3:
                    expect(banner).to_be_visible()
                    expect(banner).to_have_text("★★★")
                else:
                    expect(banner).to_have_count(0)
            expect(board.locator(".board-stars")).to_have_count(1)
            assert not errors, errors
            print("Goal-scoped decisions, item holder cards, and explicit emblem pivot passed")
            check_set19_openers(browser)
            check_smeech_and_augment_marks(browser)
            check_manual_pivots(browser)
            check_assign_items(browser)
            check_anvil_priority(browser)
            with TemporaryDirectory() as directory:
                check_seraphine_reminder(browser, Path(directory) / "catalog.json")
        finally:
            stop.set()
            frames.join()
            browser.close()
            server.shutdown()
            server_thread.join()


if __name__ == "__main__":
    main()

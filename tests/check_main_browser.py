"""Verify the vendored Carousel view and its local capture bridge in Chromium."""
import json
from pathlib import Path
from threading import Event, Thread
from time import perf_counter
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from carousel_fixture import CYBERNETIC_IMPLANTS, PARITY, b_patch_source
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


def main():
    data = b_patch_source()
    implants = CYBERNETIC_IMPLANTS["apiName"]
    data["/api/assets/augments"]["augments"].append(CYBERNETIC_IMPLANTS)
    fast, reroll = data["/api/tierlist/comps"]["guides"]
    fast.update(sticker=2, mainItem={"apiName": "DA_KDA19_Emblem"}, augments=[{"apiName": implants}])
    reroll.update(sticker=10, mainAugment={"apiName": implants}, augments=[{"apiName": "trade"}], style="1-Cost Reroll")
    reroll["mainChampion"]["cost"] = 1
    data["/api/tierlist/augments"] = {"augments_tierlists": [
        {"set": 19, "stage": "2-1", "augmenttier": 3, "tier": {"B": ["gold"], "A": ["combat"], "C": ["reserve"]}},
    ]}
    live = load_catalog(lambda host, path, **query: data[path])
    source = LiveCatalog(lambda: live)
    source.refresh()
    feed = Feed(source)
    feed.set_capture("fixture")
    flags = {"round": "2-1", "rod": 2, "offers": ("gold", "combat", "reserve")}
    shop = ShopReading(live.patch, tuple(ShopSlot(live.champions[i % 3], .98) for i in range(5)))
    stop = Event()

    def observe():
        stage = flags["round"]
        hud = {"gold": Reading(20, .98), "hp": Reading(), "level": Reading(4, .98),
               "stage": Reading(stage, .98), "xp": Reading("4/6", .98)}
        offer = OfferReading(stage, live.patch, flags.get("offers", ("level", "trade", "gold"))) if stage == "2-1" else None
        tray = [(ROD, flags["rod"])] if flags["rod"] else []
        if flags.get("benchCompleted"):
            tray.append(("DA_JeweledGauntlet", 1))
        bench = BenchReading(live.patch, tuple(tray), .98, flags.get("unread", 0)) if not flags.get("hiddenBench") else None
        draft = CarouselReading(live.patch, stage, (Candidate(GLOVES, None, .58, .43),)) if stage == "2-4" else None
        equipped = [("DA_JeweledGauntlet", 2), (ROD, 1)]
        if flags.get("crafted"):
            equipped.append(("DA_RabadonsDeathcap", 1))
        board = BoardReading(live.patch, tuple(equipped), .98, 1) if flags.get("board") else None
        overlay = next((comp for comp in live.comps if comp.id == flags.get("overlay")), None)
        feed.update(hud, perf_counter(), offer=offer, shop=shop, bench=bench, carousel=draft, board=board,
                    academy_pin=(live, overlay) if overlay else None)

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
            page = browser.new_page(viewport={"width": 1360, "height": 1050})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda event: errors.append(event.text) if event.text.startswith("Carousel could not start") else None)

            def serve_meta(route):
                url = urlsplit(route.request.url)
                endpoint = url.path.removeprefix("/meta/")
                if endpoint not in ("overall", "items"):
                    route.fulfill(status=404)
                    return
                unit = parse_qs(url.query)["id"][0]
                route.fulfill(json={**data[f"/tft-stat-api/unit_detail_{endpoint}"], "unit": unit})

            page.route("**/meta/**", serve_meta)
            base = f"http://127.0.0.1:{server.server_port}"
            page.goto(base)
            expect(page.locator(".hud-badge svg")).to_have_count(5)
            expect(page.locator("#hud-hp")).to_have_text("?")
            expect(page.locator("#hud-xp")).to_have_text("4/6")
            expect(page.locator("#captured-augment-verdict")).to_have_text("Reroll — Level Up! is in the pool")
            expect(page.locator("#augment-recommendation-basis")).to_have_text("No comp selected — best by Academy tier and general fit")
            expect(page.locator("#capture-augments .offer-tier")).to_have_text(["B", "A", "C"])
            dialog = page.locator("#augment-popup:modal")
            expect(dialog).to_be_visible()
            box = dialog.bounding_box()
            assert abs(box["x"] + box["width"] / 2 - 680) < 1 and abs(box["y"] + box["height"] / 2 - 525) < 1, box
            assert dialog.evaluate("el => getComputedStyle(el).maxWidth") == page.locator("#anvil-dialog").evaluate("el => getComputedStyle(el).maxWidth")
            expect(page.get_by_text("Don’t take this one", exact=True)).to_have_count(0)
            flags.pop("offers")
            flags["round"] = "2-2"
            expect(dialog).to_have_count(0)
            expect(page.locator("#comp-select")).to_have_count(0)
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
            expect(page.locator("#app-title")).to_have_text("High Tower Fast 9")
            expect(page.locator("#pinned-comp-icon .comp-sticker")).to_have_attribute("aria-label", "Rising")
            expect(page.locator(".brand > svg")).to_be_hidden()
            expect(page.locator("#position-board .hex-row")).to_have_count(4)
            expect(page.locator("#position-board .hex-row > .board-cell")).to_have_count(28)
            expect(page.locator("#position-board .hex-row").nth(3).locator(".board-cell").nth(3)).to_contain_text("Ahri")
            expect(page.locator("#position-board .board-stars").first).to_have_text("★★")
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
            expect(page.locator("#app-title")).to_have_text("Moon Reroll")
            expect(page.locator("#position-board .board-stars").last).to_have_text("★★★")
            page.evaluate(paste, PARITY["codes"]["fast02"].replace("TFTSet18", "TFTSet19"))
            expect(page.locator("#app-title")).to_have_text("High Tower Fast 9")

            rod = page.locator('#owned-items [data-item="DA_Component_NeedlesslyLargeRod"]')
            expect(rod).to_contain_text("×2 · 2 loose")
            strip = page.locator("#owned-items-strip")
            expect(strip).to_be_visible()
            assert strip.bounding_box()["y"] < page.locator("#shopping-title").bounding_box()["y"]
            assert strip.bounding_box()["y"] < page.locator("#queue-title").bounding_box()["y"]
            expect(page.locator("#next-build")).to_have_count(0)
            badge = page.locator(".shopping .panelhead #next-item-badge")
            expect(badge).to_contain_text("Next: Rabadon's Deathcap")
            assert badge.bounding_box()["height"] < 40
            expect(page.locator("#component-rail, #bench, #receive-open, #receive-dialog, [data-action='gain']")).to_have_count(0)
            expect(page.locator("#capture-craftable")).to_contain_text("Rabadon's Deathcap")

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
                expect(page.locator("#captured-augment-verdict")).to_have_text("Take " + first_verdict["name"])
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
            selected[0] = {**selected[0], "carousel": {**selected[0]["carousel"], "fresh": False}}
            expect(page.locator("#carousel-ring")).to_have_attribute("data-stale", "true")
            assert page.evaluate("ringChanges.length === 0"), page.evaluate("ringChanges")
            page.evaluate("window.lateRingPosition = originalRing[0].style.transform")
            page.wait_for_function("() => originalRing[0].style.transform !== lateRingPosition", timeout=500)
            ring_frame(3)
            ring_frame(4)
            expect(page.locator("#carousel-pick strong")).to_have_text("Take Needlessly Large Rod")
            expect(page.locator("#carousel-pick")).to_contain_text("Tear of the Goddess is gone")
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
            expect(rod).to_contain_text("×2 · 1 equipped")
            expect(page.locator("#queue .qcard", has_text="Jeweled Gauntlet")).to_have_count(0)
            flags["crafted"] = True
            observe()
            selected[0] = feed.read()
            expect(page.locator("#owned-items [data-item='DA_RabadonsDeathcap']")).to_contain_text("×1 · 1 equipped")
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
            expect(cybernetic).to_have_attribute("data-call", "skip")
            expect(cybernetic).to_contain_text("Attack Damage is a poor fit for High Tower Fast 9 (AP).")
            flags["offers"] = ("level", "trade", "gold")
            observe()
            selected[0] = feed.read()
            expect(cybernetic).to_have_count(0)
            expect(page.locator("#capture-augments [data-call='take']")).to_contain_text("Level Up!")
            expect(page.locator("#captured-augment-verdict")).to_have_text("Take Level Up!")
            expect(page.get_by_text("Don’t take this one", exact=True)).to_have_count(2)
            flags["offers"] = (None, "trade", "gold")
            observe()
            selected[0] = feed.read()
            expect(page.locator("#capture-augments .held-offer h4")).to_contain_text("Level Up!")
            expect(page.locator("#capture-augments article").first).to_contain_text("Couldn’t read this one")
            expect(page.locator("#captured-augment-verdict")).not_to_be_empty()
            expect(page.locator("#augment-recommendation-basis")).to_contain_text("No comp selected")

            flags["offers"] = ("level", "trade", "gold")
            observe()
            selected[0] = feed.read()
            expect(page.locator("#captured-augment-verdict")).to_have_text("Take Level Up!")
            old_popup = selected[0]["augment"]["popup"]
            assert feed.set_comp("loop")
            new_plan = feed.read()
            selected[0] = {**new_plan, "augment": {**new_plan["augment"], "popup": old_popup}}
            expect(page.locator("#app-title")).to_have_text("Moon Reroll")
            expect(dialog).to_be_visible()
            expect(page.locator("#augment-recommendation-basis")).to_be_visible()
            general = old_popup["generalVerdict"]
            assert general["action"] == "take", general
            expect(page.locator("#captured-augment-verdict")).to_have_text("Take " + general["name"])
            selected[0] = new_plan
            expect(page.locator("#augment-recommendation-basis")).to_be_hidden()
            expect(page.locator("#captured-augment-verdict")).to_have_text("Take Trade Sector")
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
            expect(title).to_have_text("High Tower Fast 9")
            expect(overlay_page.locator("#position-board .board-stars").first).to_be_visible()
            expect(overlay_page.locator("#queue .qcard").first).to_be_visible()
            flags["overlay"] = "loop"
            observe()
            observe()
            expect(title).to_have_text("Moon Reroll")
            overlay_page.reload()
            expect(title).to_have_text("Moon Reroll")
            assert feed.read()["pin"] == {"id": "loop", "source": "overlay"}
            flags["overlay"] = "fast"
            observe()
            observe()
            expect(title).to_have_text("High Tower Fast 9")

            overlay_page.get_by_role("button", name="Explore builds", exact=True).click()
            overlay_page.locator(".comp-suggestion h3", has_text="High Tower Fast 9").click()
            overlay_page.wait_for_function("""async () => {
              const {pin} = await (await fetch('/state')).json();
              return pin.id === 'fast' && pin.source === 'manual';
            }""")
            flags["overlay"] = "loop"
            observe()
            observe()
            assert feed.read()["pin"] == {"id": "fast", "source": "manual"}
            expect(title).to_have_text("High Tower Fast 9")

            overlay_page.get_by_role("button", name="New game", exact=True).click()
            overlay_page.wait_for_function("""async () => {
              const state = await (await fetch('/state')).json();
              return state.pin.id === null && state.pin.source === null && state.match === 1 && state.game === null;
            }""")
            expect(title).to_have_text("Carousel")
            expect(overlay_page.locator("#hud-gold")).to_have_text("?")
            expect(overlay_page.locator("#undo")).to_be_disabled()
            observe()
            observe()
            expect(title).to_have_text("Moon Reroll")
            assert feed.read()["pin"] == {"id": "loop", "source": "overlay"}
            assert not errors, errors
            print("19.1b, team codes, carousel, equipped queue, owned strip, and augment pin changes passed")
        finally:
            stop.set()
            frames.join()
            browser.close()
            server.shutdown()
            server_thread.join()


if __name__ == "__main__":
    main()

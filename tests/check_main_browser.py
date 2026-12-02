"""Exercise the main loopback view in Chromium through repeated OCR expiry."""
from pathlib import Path
from threading import Thread
from time import perf_counter
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from companion.augment_capture import OfferReading
from companion.carousel_advice import Candidate, CarouselReading
from companion.item_bench import BenchReading
from companion.live_data import LiveCatalog
from companion.service import Feed, make_server
from companion.shop import ShopReading, ShopSlot
from companion.state import Reading
from test_decision_layer import KEY, SWORD, TEAR, catalog


def main():
    live = catalog()
    source = LiveCatalog(lambda: live)
    source.refresh()
    feed = Feed(source)
    feed.set_capture("fixture")
    hud = {
        "gold": Reading(25, .98), "hp": Reading(), "level": Reading(7, .98),
        "stage": Reading("4-2", .98), "xp": Reading("4/6", .98),
    }
    shop = ShopReading(live.patch, tuple(ShopSlot(live.champions[i % 3], .98) for i in range(5)))
    bench = BenchReading(live.patch, ((TEAR, 1),), .98, 0)
    offer = OfferReading("4-2", live.patch, (KEY, None, None))
    assert feed.set_comp("fast")
    now = perf_counter()
    feed.update(hud, now, offer=offer, shop=shop, bench=bench)
    fresh = feed.read()
    with patch("companion.service.perf_counter", return_value=now + 3):
        expired = feed.read()
    assert expired["status"] == "stale" and not expired["shop"]["slots"][0]["fresh"]

    feed.update({**hud, "stage": Reading("4-4", .98)}, perf_counter(), bench=bench,
                carousel=CarouselReading(live.patch, "4-4", (Candidate(SWORD, None, .58, .43),)))
    draft = feed.read()
    assert draft["carousel"]["pick"]["champion"] is None

    with make_server(feed, port=0) as server, sync_playwright() as playwright:
        thread = Thread(target=server.serve_forever)
        thread.start()
        chromium = Path("/usr/bin/chromium")
        browser = playwright.chromium.launch(executable_path=str(chromium) if chromium.is_file() else None,
                                             args=["--no-sandbox"])
        try:
            page = browser.new_page(viewport={"width": 1360, "height": 1000})
            page_errors = []
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            reads = []
            selected = [fresh]

            def replay(route):
                snapshot = selected[0]
                route.fulfill(json=snapshot)
                reads.append(snapshot["status"])

            page.route("**/state", replay)
            base = f"http://127.0.0.1:{server.server_port}"
            page.goto(base)
            expect(page.locator("#app-title")).to_have_text(live.comps[0].name)
            expect(page.locator("#hud-hp")).to_have_text("?")
            expect(page.locator("#hud-xp")).to_have_text("4/6")
            expect(page.locator("#build-queue")).to_be_visible()
            expect(page.locator("#explore")).to_be_hidden()
            expect(page.locator("#shop-slots .shop-card")).to_have_count(5)
            expect(page.locator("#augment-offers .offer")).to_have_count(3)
            selectors = ("#pin-plan", "#shopping", "#shop-slots", "#build-queue", "#bench", "#augment-offers")
            baseline = [page.locator(selector).bounding_box() for selector in selectors]

            for i in range(12):
                selected[0] = expired if i % 2 == 0 else fresh
                with page.expect_response("**/state"):
                    pass
                expect(page.locator("#shop-slots .shop-card h4").first).to_have_text(live.champions[0].name)
                expect(page.locator("#hud-gold")).to_have_text("25")
                if i % 2 == 0:
                    expect(page.locator("#shop-slots [data-call='buy']")).to_have_count(0)
                else:
                    expect(page.locator("#shop-slots [data-call='buy']").first).to_be_visible()
                bounds = [page.locator(selector).bounding_box() for selector in selectors]
                assert bounds == baseline, list(zip(selectors, baseline, bounds))
            assert "stale" in reads and "live" in reads
            assert not any(word in page.locator("body").inner_text().lower()
                           for word in ("ocr confidence", "waiting for", "stale", "last confirmed"))

            selected[0] = draft
            expect(page.locator("#carousel-map .pick")).to_have_count(1)
            expect(page.locator("#carousel-pick")).to_have_text("Take B.F. Sword")
            page.locator('a[href="/status"]').click()
            expect(page.locator("summary", has_text="Capture and OCR diagnostics")).to_be_visible()
            expect(page.locator("summary", has_text="Side-by-side inputs")).to_be_visible()
            assert not page_errors, page_errors
            print("12 live/expired polls kept all six panel bounds, and the carousel picked by position")
        finally:
            browser.close()
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()

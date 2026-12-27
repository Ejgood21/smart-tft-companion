from dataclasses import replace
from email.message import Message
from http.client import HTTPConnection, IncompleteRead, RemoteDisconnected
import json
from threading import Event, Thread
from time import perf_counter
import unittest
from unittest.mock import patch

from carousel_fixture import carousel_catalog
from companion.augment_capture import OfferReading
from companion.board_items import BoardReading
from companion.carousel_advice import Candidate, CarouselReading
from companion.item_bench import BenchReading
from companion.live_data import METATFT, RANKS, Item, LiveCatalog
from companion.service import Feed, make_server
from companion.shop import ShopReading, ShopSlot
from companion.site_preview import allows_framing
from companion.state import FIELDS, Reading

READINGS = {field: Reading(value, 0.95) for field, value in zip(FIELDS, (42, 86, 6, "3-2"))}
CAROUSEL_ORIGIN = "https://ejgood21.github.io"


class FeedServerTests(unittest.TestCase):
    def setUp(self):
        self.feed = Feed()
        self.server = make_server(self.feed, port=0)
        worker = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01})
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method="GET", path="/state", headers=None, body=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        try:
            connection.request(method, path, headers=headers or {}, body=body)
            response = connection.getresponse()
            return response.status, response.headers, response.read()
        finally:
            connection.close()

    def test_client_disconnects_during_response_do_not_reach_server_error_handler(self):
        source = LiveCatalog(carousel_catalog)
        source.refresh()
        self.feed._catalog = source
        unit = source.read()[0].champions[0].id
        origin = {"Origin": f"http://127.0.0.1:{self.server.server_port}"}
        handler = self.server.RequestHandlerClass
        setup = handler.setup
        cases = (
            ("GET", f"/meta/items?id={unit}", {}, ConnectionAbortedError, 2),
            ("HEAD", "/main.js", {}, BrokenPipeError, 1),
            ("POST", "/analyze-items", origin, ConnectionResetError, 2),
            ("TRACE", "/state", {}, BrokenPipeError, 2),
        )
        for method, path, headers, error, failed_write in cases:
            with self.subTest(method=method, path=path):
                def disconnect_during_write(request):
                    setup(request)
                    write = request.wfile.write
                    writes = 0

                    def disconnect(data):
                        nonlocal writes
                        writes += 1
                        if writes == failed_write:
                            raise error("Client disconnected")
                        return write(data)

                    request.wfile.write = disconnect

                with (patch.object(handler, "setup", disconnect_during_write),
                      patch.object(self.server, "handle_error") as handle_error,
                      patch("companion.service.get_json", return_value={"unit": unit})):
                    with self.assertRaises((IncompleteRead, RemoteDisconnected)):
                        self.request(method, path, headers)
                    handle_error.assert_not_called()
                status, _, body = self.request()
                self.assertEqual((status, json.loads(body)["status"]), (200, "idle"))

    def test_feed_transitions_idle_live_stale_and_recovers(self):
        idle = json.loads(self.request()[2])
        self.assertEqual((idle["status"], idle["updatedAt"], idle["game"]), ("idle", None, None))
        self.assertIsNone(idle["fields"]["hp"]["lastKnown"])

        self.feed.set_capture("capturing")
        self.feed.update(READINGS, perf_counter())
        live = json.loads(self.request()[2])
        self.assertEqual(live["status"], "live")
        self.assertTrue(live["updatedAt"].endswith("Z"))
        self.assertEqual(live["game"]["gold"], 42)
        self.assertEqual(live["game"]["stage"], "3-2")
        self.assertEqual(live["game"]["stageEstimate"], "3-2")
        self.assertTrue(live["fields"]["hp"]["fresh"])

        self.feed.update(dict.fromkeys(FIELDS, Reading()), perf_counter())
        stale = json.loads(self.request()[2])
        self.assertEqual((stale["status"], stale["game"]), ("stale", live["game"]))
        self.assertFalse(stale["fields"]["hp"]["fresh"])

        self.feed.update({**READINGS, "gold": Reading(0, 0.95), "hp": Reading()}, perf_counter())
        recovered = json.loads(self.request()[2])
        self.assertEqual(recovered["status"], "live")
        self.assertEqual(recovered["game"]["gold"], 0)
        self.assertIsNone(recovered["game"]["hp"])
        self.assertFalse(recovered["fields"]["hp"]["fresh"])
        self.assertEqual(recovered["fields"]["hp"]["lastKnown"], {"value": 86, "observedAt": live["updatedAt"]})

    def test_decline_stays_idle(self):
        self.feed.set_capture("declined")
        state = json.loads(self.request()[2])
        self.assertEqual((state["status"], state["capture"], state["game"]), ("idle", "declined", None))

    def test_item_scan_requires_matching_local_origin(self):
        self.feed.set_capture("fixture")
        self.assertEqual(self.request("POST", "/analyze-items")[0], 403)
        self.assertEqual(self.request("POST", "/analyze-items", {"Origin": CAROUSEL_ORIGIN})[0], 403)
        status, _, body = self.request("POST", "/analyze-items", {"Origin": f"http://127.0.0.1:{self.server.server_port}"})
        self.assertEqual(status, 202)
        self.assertEqual(self.feed.read()["itemScan"], {**json.loads(body), "status": "pending"})

    def test_analyze_request_waits_for_frame_after_a_slow_worker(self):
        self.feed.set_capture("fixture")
        with patch("companion.service.perf_counter", return_value=100):
            token = self.feed.request_item_scan()
        with patch("companion.service.perf_counter", return_value=110):
            self.assertEqual(self.feed.request_item_scan(), token)
            self.assertIsNone(self.feed.pending_item_scan(99))
            self.assertEqual(self.feed.pending_item_scan(109), token)
        with patch("companion.service.perf_counter", return_value=131):
            self.assertEqual(self.feed.read()["itemScan"], {
                "id": token, "status": "empty", "message": "Still waiting for a fresh game frame. Try Analyze again.",
            })

    def test_ranked_comps_stay_unselected_until_manual_aim(self):
        live = carousel_catalog()
        source = LiveCatalog(lambda: live)
        source.refresh()
        self.feed._catalog = source
        self.feed.set_capture("fixture")
        rod = "DA_Component_NeedlesslyLargeRod"
        shop = ShopReading(live.patch, (ShopSlot(live.champions[0], .99),))
        self.feed.update(READINGS, perf_counter(), offer=OfferReading("3-2", live.patch, ("trade", "level", "gold")),
                         bench=BenchReading(live.patch, ((rod, 2),), .99, 0), shop=shop)
        first = json.loads(self.request()[2])
        self.assertIsNone(first["goal"])
        self.assertEqual(first["pin"], {"id": None, "source": None})
        self.assertEqual(first["compRecommendation"]["top"][0]["id"], "fast")
        self.assertIsNone(first["compRecommendation"]["pinned"])
        self.assertIsNone(first["shop"]["comp"])
        self.assertIsNone(first["itemBench"]["comp"])
        self.assertTrue(self.feed.set_comp("fast"))
        aimed = json.loads(self.request()[2])
        goal = aimed["goal"]
        self.assertEqual(goal, {"id": "fast", "name": "High Tower Fast 9", "source": "manual"})
        self.assertEqual(aimed["shop"]["comp"]["id"], goal["id"])
        self.assertEqual(aimed["carousel"]["comp"]["id"], goal["id"])
        self.assertEqual(aimed["augment"]["popup"]["selectedComp"], goal["id"])
        self.assertEqual(aimed["itemBench"]["comp"]["id"], goal["id"])
        self.feed.update(READINGS, perf_counter(), bench=BenchReading(live.patch, (), .99, 0))
        self.assertEqual(json.loads(self.request()[2])["goal"], goal)

    def test_site_framing_probe_only_accepts_known_sites(self):
        with patch("companion.service.framing_status", return_value="blocked") as probe:
            self.assertEqual(self.request(path="/site-framing?site=https://example.com")[0], 404)
            probe.assert_not_called()
            status, _, raw = self.request(path="/site-framing?site=academy")
            self.assertEqual((status, json.loads(raw)), (200, {"status": "blocked"}))
            probe.assert_called_once_with("academy", f"http://127.0.0.1:{self.server.server_port}")
            page_headers = self.request(path="/")[1]
            self.assertIn("frame-src https://tftacademy.com https://www.metatft.com;", page_headers["Content-Security-Policy"])

    def test_site_framing_policy_checks_enforced_headers(self):
        origin = "http://127.0.0.1:8765"
        csp, xfo = "Content-Security-Policy", "X-Frame-Options"
        cases = (
            ((), True),
            (((xfo, "SAMEORIGIN"),), False),
            (((xfo, "DENY"),), False),
            (((csp, "frame-ancestors 'none'"),), False),
            (((csp, "default-src 'self'; frame-ancestors 'self' https://tftacademy.com"),), False),
            (((csp, "frame-ancestors http://127.0.0.1:*"),), True),
            (((csp, "frame-ancestors *"), (csp, "frame-ancestors 'self'")), False),
            (((csp, "frame-ancestors *"), (xfo, "DENY")), True),
            ((("Content-Security-Policy-Report-Only", "frame-ancestors 'none'"),), True),
        )
        for entries, expected in cases:
            with self.subTest(headers=entries):
                headers = Message()
                for name, value in entries:
                    headers[name] = value
                self.assertEqual(allows_framing(headers, origin), expected)

    def test_item_advisor_requests_keep_exact_ranked_filters(self):
        source = LiveCatalog(carousel_catalog)
        source.refresh()
        self.feed._catalog = source
        unit = source.read()[0].champions[0].id
        with patch("companion.service.get_json", return_value={"unit": unit}) as lookup:
            status, _, _ = self.request(path=f"/meta/items?id={unit}&strict=1")
        self.assertEqual(status, 200)
        self.assertEqual(lookup.call_args.args[1], "/tft-stat-api/unit_detail_items")
        options = lookup.call_args.kwargs
        self.assertEqual(options["permit_filter_adjustment"], "false")
        self.assertEqual((options["queue"], options["days"], options["patch"], options["num_items"]),
                         (1100, 3, "current", 3))

    def test_emblem_explorer_splits_only_letter_revisions_on_the_live_request(self):
        emblem = "DA_Virtuosos19_Emblem"
        live = carousel_catalog()
        for label, revision in (("19.1c", {"b_patch": "c"}), ("19.1", {})):
            with self.subTest(label=label):
                catalog = replace(live, patch=label, items=(*live.items, Item(emblem, "Classical Emblem", "emblems")))
                source = LiveCatalog(lambda: catalog)
                source.refresh()
                self.feed._catalog = source
                with patch("companion.service.get_json", return_value={"data": []}) as lookup:
                    status, _, raw = self.request(path=f"/meta/emblem?id={emblem}")
                self.assertEqual((status, json.loads(raw)), (200, {"data": []}))
                lookup.assert_called_once_with(METATFT, "/tft-explorer-api/unit_items",
                                               queue=1100, days=3, rank=RANKS, item=emblem, patch="19.1",
                                               formatnoarray="true", compact="true", **revision)
                self.assertEqual(source.read()[0].patch, label)

    def test_new_game_rejects_in_flight_frames_and_refreshes_catalog(self):
        live = carousel_catalog()
        refreshed, proceed = Event(), Event()
        source = LiveCatalog(lambda: live)
        source.refresh()

        def reload_catalog():
            refreshed.set()
            proceed.wait(2)
            return live

        source._load = reload_catalog
        self.addCleanup(proceed.set)
        self.feed._catalog = source
        self.feed.set_capture("capturing")
        rod = "DA_Component_NeedlesslyLargeRod"
        item = "DA_RabadonsDeathcap"
        self.assertTrue(self.feed.set_plan({"id": "fast", "match": 0, "components": {rod: 2}, "queue": [], "completed": [item]}))
        stamp = perf_counter()
        self.feed.frame_received((3440, 1440), stamp)
        bench = BenchReading(live.patch, ((rod, 2),), .99, 0)
        board = BoardReading(live.patch, ((item, 1),), .99)
        shop = ShopReading(live.patch, (ShopSlot(live.champions[0], .99),))
        offer = OfferReading("3-2", live.patch, ("trade", "level", "gold"))
        carousel = CarouselReading(live.patch, "3-4", (Candidate(rod, None, .4, .5),))
        self.feed.update(READINGS, stamp, {"itemBench": {"agreement": "Confirmed"}}, offer=offer,
                         bench=bench, board=board, shop=shop, carousel=carousel, held=(live.patch, (("2-1", "trade"),)))
        self.assertEqual(self.request("POST", "/new-game")[0], 403)
        origin = {"Origin": f"http://127.0.0.1:{self.server.server_port}"}
        self.assertEqual(json.loads(self.request("POST", "/new-game", origin)[2]), {"match": 1})
        self.assertTrue(refreshed.wait(1))
        self.feed.update(READINGS, stamp, bench=bench, board=board, offer=offer, shop=shop, carousel=carousel)
        cleared = self.feed.read()
        self.assertIsNone(cleared["game"])
        self.assertTrue(all(row["lastKnown"] is None for row in cleared["fields"].values()))
        self.assertEqual(cleared["pin"], {"id": None, "source": None})
        self.assertFalse(cleared["augment"]["popup"]["open"])
        self.assertEqual(cleared["augment"]["dataStatus"], "loading")
        self.assertEqual(cleared["inventory"]["itemTotals"], [])
        self.assertEqual(cleared["inventory"]["entered"], {})
        self.assertEqual(cleared["inventory"]["completed"], [])
        self.assertEqual(cleared["inputs"]["held"], [])
        self.assertEqual(cleared["augment"]["taken"], [])
        self.assertEqual(cleared["carousel"]["candidates"], [])
        self.assertIsNone(self.feed.diagnostics()["lastAttempt"])
        self.assertEqual(self.feed.diagnostics()["itemHistory"], [])
        self.assertEqual(self.feed.diagnostics()["framesReceived"], 0)
        self.feed.update({**READINGS, "gold": Reading(5, .98), "stage": Reading("1-2", .98)}, perf_counter())
        self.assertEqual(self.feed.read()["game"]["gold"], 5)

    def test_snapshot_expires_even_if_the_capture_thread_stops(self):
        from unittest.mock import patch

        self.feed.set_capture("capturing")
        now = perf_counter()
        self.feed.update(READINGS, now)
        with patch("companion.service.perf_counter", return_value=now + 3):
            state = json.loads(self.request()[2])
        self.assertEqual(state["status"], "stale")
        self.assertFalse(state["fields"]["gold"]["fresh"])
        self.assertEqual(state["ageMs"], 3000)

    def test_status_page_and_same_origin_feed(self):
        status, headers, body = self.request(path="/")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
        self.assertIn(b'src="/carousel.js"', body)
        self.assertIn(b"Carousel priorities", self.request(path="/carousel.js")[2])
        self.assertNotIn(b"OCR", body)
        self.assertIn(b"Windows capture picker", self.request(path="/status")[2])

        origin = {"Origin": CAROUSEL_ORIGIN}
        status, headers, body = self.request("HEAD")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        self.assertIsNone(headers["Access-Control-Allow-Origin"])
        self.assertEqual(headers["Cross-Origin-Resource-Policy"], "same-origin")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(self.request(headers=origin)[0], 403)
        status, headers, _ = self.request("OPTIONS", headers={
            **origin, "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Private-Network": "true",
        })
        self.assertEqual(status, 403)
        self.assertIsNone(headers["Access-Control-Allow-Private-Network"])

    def test_admitted_slow_pass_stays_current_only_while_frames_and_analysis_progress(self):
        from unittest.mock import patch

        self.feed.set_capture("capturing")
        with patch("companion.service.perf_counter", return_value=100.1):
            self.feed.frame_received((3440, 1440))
        with patch("companion.service.perf_counter", return_value=101.765):
            self.feed.update(READINGS, 100)
        with patch("companion.service.perf_counter", return_value=102.4):
            self.feed.frame_received((3440, 1440))
        with patch("companion.service.perf_counter", return_value=103.3):
            self.assertEqual(self.feed.read()["status"], "live")
        with patch("companion.service.perf_counter", return_value=104.3):
            self.assertEqual(self.feed.read()["status"], "stale")

    def test_slow_analysis_can_publish_while_capture_is_still_receiving(self):
        self.feed.set_capture("capturing")
        with patch("companion.service.perf_counter", return_value=102.9):
            self.feed.frame_received((3440, 1440))
        with patch("companion.service.perf_counter", return_value=103.1):
            self.feed.update(READINGS, 100)
            self.assertEqual(self.feed.read()["game"]["gold"], 42)
            self.assertEqual(self.feed.read()["status"], "live")
        with patch("companion.service.perf_counter", return_value=104.1):
            self.assertEqual(self.feed.read()["status"], "stale")

    def test_other_origins_cannot_read_the_feed_in_a_browser(self):
        origin = {"Origin": "https://example.org"}
        self.assertIsNone(self.request(headers=origin)[1]["Access-Control-Allow-Origin"])
        self.assertEqual(self.request(headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
        status, _, _ = self.request("OPTIONS", headers={
            **origin, "Access-Control-Request-Method": "GET"
        })
        self.assertEqual(status, 403)

    def test_reject_unexpected_host(self):
        self.assertEqual(self.request(headers={"Host": "example.org"})[0], 403)

    def test_manual_plan_overrides_capture_and_is_scoped_to_the_match(self):
        live = carousel_catalog()
        source = LiveCatalog(lambda: live)
        source.refresh()
        self.feed._catalog = source
        self.feed.set_capture("fixture")
        rod = "DA_Component_NeedlesslyLargeRod"
        item = "DA_RabadonsDeathcap"
        ahri = live.champions[0]
        bench = BenchReading(live.patch, ((rod, 1),), .97, 0)
        shop = ShopReading(live.patch, (ShopSlot(ahri, .97),))
        self.feed.update(READINGS, perf_counter(), bench=bench, shop=shop)
        status, _, raw = self.request(path="/catalog")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["guides"][0]["finalComp"][0]["boardIndex"], 24)
        origin = f"http://127.0.0.1:{self.server.server_port}"
        plan = {"id": "fast", "match": 0, "components": {rod: 2}, "queue": [[item, ahri.id]], "completed": []}
        headers = {"Origin": origin, "Content-Type": "application/json"}
        self.assertEqual(self.request("POST", "/plan-context", {"Content-Type": "application/json"}, json.dumps(plan))[0], 403)
        self.assertEqual(self.request("POST", "/plan-context", headers, json.dumps(plan))[0], 204)
        state = self.feed.read()
        self.assertEqual(state["itemBench"]["components"][0]["count"], 1)
        self.assertEqual(state["inventory"]["components"][0]["count"], 2)
        self.assertEqual(state["inventory"]["suggestions"][0]["id"], item)
        self.assertEqual(state["shop"]["slots"][0]["action"], "buy")
        self.assertEqual(self.request("POST", "/plan-context", headers, json.dumps({**plan, "match": -1}))[0], 409)
        self.assertEqual(self.feed.read()["inventory"]["entered"], {rod: 2})
        self.feed.set_capture("ended")
        self.assertEqual(self.feed.read()["inventory"]["entered"], {})

    def test_raw_ocr_diagnostics_are_local_and_separate_from_feed(self):
        self.feed.set_capture("capturing")
        before = json.loads(self.request(path="/diagnostics")[2])
        self.assertEqual((before["capture"], before["framesReceived"], before["lastAttempt"]),
                         ("capturing", 0, None))
        self.feed.frame_received((1600, 1000))
        self.feed.frame_skipped("Frame timestamp did not advance")
        attempt = {"attempts": {"stage": [{"region": [10, 20, 30, 40],
                                          "words": [{"text": "read locally", "confidence": 0.53}]}]}}
        self.feed.update({}, perf_counter(), attempt)
        status, headers, raw = self.request(path="/diagnostics")
        diagnostics = json.loads(raw)
        self.assertEqual(status, 200)
        self.assertEqual(diagnostics["frameSize"], [1600, 1000])
        self.assertEqual((diagnostics["framesReceived"], diagnostics["framesAnalyzed"], diagnostics["framesSkipped"]),
                         (1, 1, 1))
        self.assertEqual(diagnostics["lastAttempt"]["attempts"], attempt["attempts"])
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIsNone(headers["Access-Control-Allow-Origin"])
        self.assertEqual(self.request(path="/diagnostics", headers={"Origin": CAROUSEL_ORIGIN})[0], 403)
        self.assertEqual(self.request(path="/diagnostics", headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertNotIn(b"read locally", self.request()[2])

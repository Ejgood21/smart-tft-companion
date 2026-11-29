from http.client import HTTPConnection
import json
from pathlib import Path
from threading import Thread
import unittest

from companion.service import Feed, WEB_COMPANION_ORIGIN, make_server
from companion.state import parse_game

FIXTURE = Path(__file__).with_name("fixtures") / "allgamedata.tft.json"


class FeedServerTests(unittest.TestCase):
    def setUp(self):
        self.feed = Feed()
        self.server = make_server(self.feed, port=0)
        worker = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01})
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method="GET", path="/state", headers=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        try:
            connection.request(method, path, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.headers, response.read()
        finally:
            connection.close()

    def test_feed_transitions_idle_live_stale_and_recovers(self):
        idle = {"status": "idle", "updatedAt": None, "game": None}
        self.feed.update(None)
        self.assertEqual(json.loads(self.request()[2]), idle)

        game = parse_game(json.loads(FIXTURE.read_bytes()))
        self.feed.update(game)
        live = json.loads(self.request()[2])
        self.assertEqual(live["status"], "live")
        self.assertTrue(live["updatedAt"].endswith("Z"))
        self.assertEqual(live["game"], game)

        self.feed.update(None)
        self.feed.update(None)
        self.assertEqual(json.loads(self.request()[2]), {**live, "status": "stale"})

        self.feed.update({**game, "gold": 0})
        recovered = json.loads(self.request()[2])
        self.assertEqual(recovered["status"], "live")
        self.assertEqual(recovered["game"]["gold"], 0)

    def test_status_page_and_cors_preflight(self):
        status, headers, body = self.request(path="/")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
        self.assertIn(b"Estimated stage", body)

        origin = {"Origin": WEB_COMPANION_ORIGIN}
        status, headers, body = self.request("HEAD", headers=origin)
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        self.assertEqual(headers["Access-Control-Allow-Origin"], WEB_COMPANION_ORIGIN)
        self.assertEqual(headers["Cache-Control"], "no-store")

        status, headers, _ = self.request("OPTIONS", headers={
            **origin, "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Private-Network": "true",
        })
        self.assertEqual(status, 204)
        self.assertEqual(headers["Access-Control-Allow-Private-Network"], "true")

    def test_other_origins_cannot_read_the_feed_in_a_browser(self):
        origin = {"Origin": "https://example.org"}
        self.assertIsNone(self.request(headers=origin)[1]["Access-Control-Allow-Origin"])
        status, _, _ = self.request("OPTIONS", headers={
            **origin, "Access-Control-Request-Method": "GET"
        })
        self.assertEqual(status, 403)

    def test_reject_unexpected_host(self):
        self.assertEqual(self.request(headers={"Host": "example.org"})[0], 403)

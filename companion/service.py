"""Poll the Riot game client and serve a read-only loopback feed."""

from contextlib import closing
from datetime import UTC, datetime
from http.client import HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import ssl
from threading import Event, Lock
from time import monotonic
from typing import Literal, TypedDict

from .state import GameState, parse_game

LOOPBACK = "127.0.0.1"
RIOT_PORT = 2999
RIOT_PATH = "/liveclientdata/allgamedata"
FEED_PORT = 8765
POLL_INTERVAL_SECONDS = 0.5
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
WEB_COMPANION_ORIGIN = "https://ejgood21.github.io"
STATUS_PAGE = Path(__file__).with_name("status.html")


class Snapshot(TypedDict):
    status: Literal["idle", "live", "stale"]
    updatedAt: str | None
    game: GameState | None


class Feed:
    def __init__(self) -> None:
        self._lock = Lock()
        self._snapshot: Snapshot = {"status": "idle", "updatedAt": None, "game": None}

    def update(self, game: GameState | None) -> None:
        with self._lock:
            if game is not None:
                timestamp = datetime.now(UTC).isoformat(timespec="milliseconds")
                self._snapshot = {
                    "status": "live",
                    "updatedAt": timestamp.replace("+00:00", "Z"),
                    "game": game,
                }
            elif self._snapshot["status"] == "live":
                self._snapshot = {**self._snapshot, "status": "stale"}

    def read(self) -> Snapshot:
        with self._lock:
            return self._snapshot


def fetch_game(tls: ssl.SSLContext) -> GameState | None:
    try:
        # A direct connection to the literal loopback address uses no proxy
        # settings. HTTPConnection never follows redirects.
        with closing(HTTPSConnection(LOOPBACK, RIOT_PORT, timeout=0.4, context=tls)) as connection:
            connection.request("GET", RIOT_PATH, headers={"Accept": "application/json"})
            with connection.getresponse() as response:
                if response.status != 200:
                    return None
                body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            return None
        return parse_game(json.loads(body))
    except (OSError, HTTPException, ValueError, RecursionError):
        return None


def poll(feed: Feed, stop: Event) -> None:
    # Riot uses a self-signed certificate. This context belongs only to the
    # hard-coded loopback client above and is never installed as a global default.
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.check_hostname = False
    tls.verify_mode = ssl.CERT_NONE
    while not stop.is_set():
        started = monotonic()
        feed.update(fetch_game(tls))
        stop.wait(max(0, POLL_INTERVAL_SECONDS - (monotonic() - started)))


def make_server(feed: Feed, port: int = FEED_PORT) -> ThreadingHTTPServer:
    status_page = STATUS_PAGE.read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.serve_route()

        def do_HEAD(self) -> None:
            self.serve_route()

        def do_OPTIONS(self) -> None:
            self.serve_route()

        def serve_route(self) -> None:
            actual_port = self.server.server_port
            if self.headers.get("Host") not in (
                f"{LOOPBACK}:{actual_port}", f"localhost:{actual_port}"
            ):
                self.respond(403, "text/plain", b"Forbidden")
                return
            if self.path == "/state":
                self.serve_state()
            elif self.path == "/" and self.command != "OPTIONS":
                self.respond(200, "text/html; charset=utf-8", status_page)
            else:
                self.respond(404, "text/plain", b"Not found")

        def serve_state(self) -> None:
            origin = self.headers.get("Origin")
            allowed_origin = origin == WEB_COMPANION_ORIGIN
            headers = {"Vary": "Origin"}
            if allowed_origin:
                headers["Access-Control-Allow-Origin"] = WEB_COMPANION_ORIGIN
            if self.command == "OPTIONS":
                requested_method = self.headers.get("Access-Control-Request-Method")
                if not allowed_origin or requested_method not in ("GET", "HEAD"):
                    self.respond(403, "text/plain", b"Forbidden", headers)
                    return
                headers["Access-Control-Allow-Methods"] = "GET, HEAD"
                if self.headers.get("Access-Control-Request-Private-Network") == "true":
                    headers["Access-Control-Allow-Private-Network"] = "true"
                self.respond(204, "text/plain", b"", headers)
                return
            data = json.dumps(feed.read(), allow_nan=False, separators=(",", ":")).encode()
            self.respond(200, "application/json", data, headers)

        def respond(
            self, status: int, content_type: str, body: bytes, headers: dict | None = None
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            if status != 204:
                self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD" and body:
                self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            # Polling and browser refreshes are routine and need no console log.
            pass

    return ThreadingHTTPServer((LOOPBACK, port), Handler)

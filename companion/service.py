"""Serve the most recent ranked HUD observation on loopback."""

from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Literal

from .state import FIELDS, Field, Reading, game_state

LOOPBACK = "127.0.0.1"
FEED_PORT = 8765
WEB_COMPANION_ORIGIN = "https://ejgood21.github.io"
STATUS_PAGE = Path(__file__).with_name("status.html")
FRESH_SECONDS = 2.5

type CaptureStatus = Literal["picking", "capturing", "declined", "ended", "error", "unsupported", "fixture"]


class Feed:
    def __init__(self) -> None:
        self._lock = Lock()
        self._capture: CaptureStatus = "picking"
        self._captured: float | None = None
        self._updated_at: str | None = None
        self._readings: dict[Field, Reading] = {}
        self._game = None
        self._readable = False

    def set_capture(self, status: CaptureStatus) -> None:
        with self._lock:
            self._capture = status
            if status not in ("capturing", "fixture"):
                self._readable = False

    def update(self, readings: dict[Field, Reading], captured: float) -> None:
        with self._lock:
            self._readings = readings
            age = perf_counter() - captured
            self._readable = (
                0 <= age < FRESH_SECONDS
                and any(row.value is not None for row in readings.values())
            )
            if self._readable:
                self._captured = captured
                timestamp = datetime.now(UTC) - timedelta(seconds=age)
                self._updated_at = timestamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")
                self._game = game_state(readings)

    def read(self) -> dict:
        with self._lock:
            age = None if self._captured is None else perf_counter() - self._captured
            live = (
                self._capture in ("capturing", "fixture")
                and self._readable and age is not None and 0 <= age < FRESH_SECONDS
            )
            fields = {}
            for field in FIELDS:
                reading = self._readings.get(field, Reading())
                fresh = live and reading.value is not None
                fields[field] = {
                    "confidence": reading.confidence,
                    "fresh": fresh,
                    "observedAt": self._updated_at if fresh else None,
                }
            status = "live" if live else "stale" if self._game is not None else "idle"
            return {
                "status": status,
                "updatedAt": self._updated_at,
                "game": self._game,
                "source": "fixture" if self._capture == "fixture" else "screen-capture",
                "capture": self._capture,
                "ageMs": None if age is None else max(0, round(age * 1000)),
                "fields": fields,
            }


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

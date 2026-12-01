"""Serve the most recent ranked HUD observation on loopback."""

from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Literal

from .state import FIELDS, Field, Reading, Value, game_state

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
        self._last_known: dict[Field, tuple[Value, str]] = {}
        self._game = None
        self._readable = False
        self._received = 0
        self._analyzed = 0
        self._skipped = 0
        self._frame_size: tuple[int, int] | None = None
        self._received_at: float | None = None
        self._last_attempt: dict | None = None
        self._last_skip: str | None = None
        self._capture_error: str | None = None

    def set_capture(self, status: CaptureStatus, error: str | None = None) -> None:
        with self._lock:
            self._capture = status
            self._capture_error = error
            if status not in ("capturing", "fixture"):
                self._readable = False

    def frame_received(self, size: tuple[int, int]) -> None:
        with self._lock:
            self._received += 1
            self._frame_size = size
            self._received_at = perf_counter()

    def frame_skipped(self, reason: str) -> None:
        with self._lock:
            self._skipped += 1
            self._last_skip = reason

    def diagnostics(self) -> dict:
        with self._lock:
            now = perf_counter()
            return {
                "capture": self._capture,
                "captureError": self._capture_error,
                "framesReceived": self._received,
                "framesAnalyzed": self._analyzed,
                "framesSkipped": self._skipped,
                "frameSize": self._frame_size,
                "lastFrameReceivedAgeMs": None if self._received_at is None else round((now - self._received_at) * 1000),
                "lastSkip": self._last_skip,
                "lastAttempt": self._last_attempt,
            }

    def update(self, readings: dict[Field, Reading], captured: float, attempt: dict | None = None) -> None:
        with self._lock:
            self._readings = readings
            age = perf_counter() - captured
            if attempt is not None:
                self._analyzed += 1
                self._last_attempt = {**attempt, "frameAgeAtCompletionMs": round(age * 1000)}
            self._readable = (
                self._capture in ("capturing", "fixture") and 0 <= age < FRESH_SECONDS
                and any(row.value is not None for row in readings.values())
            )
            if self._readable:
                self._captured = captured
                timestamp = datetime.now(UTC) - timedelta(seconds=age)
                self._updated_at = timestamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")
                self._game = game_state(readings)
                for field, reading in readings.items():
                    if reading.value is not None:
                        self._last_known[field] = (reading.value, self._updated_at)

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
                known = self._last_known.get(field)
                fields[field] = {
                    "confidence": reading.confidence,
                    "fresh": fresh,
                    "observedAt": self._updated_at if fresh else None,
                    "lastKnown": None if known is None else {"value": known[0], "observedAt": known[1]},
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
            elif self.path == "/diagnostics" and self.command != "OPTIONS":
                origin = self.headers.get("Origin")
                if (origin is not None and origin != f"http://{self.headers['Host']}") or self.headers.get(
                    "Sec-Fetch-Site"
                ) in ("cross-site", "same-site"):
                    self.respond(403, "text/plain", b"Forbidden")
                    return
                data = json.dumps(feed.diagnostics(), allow_nan=False, indent=2).encode()
                self.respond(200, "application/json", data, {"Cross-Origin-Resource-Policy": "same-origin"})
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

"""Serve the test fixture on Riot's HTTPS endpoint for a manual smoke test."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import ssl

FIXTURE = Path(__file__).with_name("fixtures") / "allgamedata.tft.json"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/liveclientdata/allgamedata":
            self.send_error(404)
            return
        # Read each time so a smoke test can change the state while running.
        body = self.server.fixture.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("certificate")
    parser.add_argument("key")
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    args = parser.parse_args()
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(args.certificate, args.key)
    with ThreadingHTTPServer(("127.0.0.1", 2999), Handler) as server:
        server.fixture = args.fixture
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

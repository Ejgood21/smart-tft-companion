import argparse
from pathlib import Path
import sys
import webbrowser

from companion.capture import CaptureWorker
from companion.live_data import LiveCatalog, catalog_cache_path
from companion.service import FEED_PORT, LOOPBACK, Feed, make_server


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve the visible TFT HUD on your own PC.")
    parser.add_argument("--fixture", type=Path, help="Replay a local screenshot for verification.")
    args = parser.parse_args()
    catalog = LiveCatalog(cache_path=catalog_cache_path()) if args.fixture is None else None
    feed = Feed(catalog)
    capture = CaptureWorker(feed, args.fixture)
    try:
        server = make_server(feed, restart_capture=capture.restart)
    except OSError as error:
        print(f"Could not start Smart TFT Companion on port {FEED_PORT}. {error}", file=sys.stderr)
        return 1

    url = f"http://{LOOPBACK}:{FEED_PORT}/"
    print(f"Smart TFT Companion is running at {url}", flush=True)
    print("Keep this window open while you play. Press Ctrl+C to stop.", flush=True)
    try:
        with server:
            if catalog is not None:
                catalog.thread.start()
            if sys.platform == "win32" and args.fixture is None:
                webbrowser.open(url)
            capture.thread.start()
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if catalog is not None:
            catalog.stop.set()
        capture.stop.set()
        if capture.thread.is_alive():
            capture.thread.join(timeout=3)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

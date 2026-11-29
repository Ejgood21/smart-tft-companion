import sys
from threading import Event, Thread
import webbrowser

from companion.service import FEED_PORT, LOOPBACK, Feed, make_server, poll


def main() -> int:
    feed = Feed()
    try:
        server = make_server(feed)
    except OSError as error:
        print(f"Could not start Smart TFT Companion on port {FEED_PORT}. {error}", file=sys.stderr)
        return 1

    stop = Event()
    worker = Thread(target=poll, args=(feed, stop), daemon=True)
    worker.start()
    url = f"http://{LOOPBACK}:{FEED_PORT}/"
    print(f"Smart TFT Companion is running at {url}", flush=True)
    print("Keep this window open while you play. Press Ctrl+C to stop.", flush=True)
    try:
        with server:
            if sys.platform == "win32":
                webbrowser.open(url)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        worker.join(timeout=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

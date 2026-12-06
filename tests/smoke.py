"""Verify the normal localhost entry point against the packaged OCR pipeline."""

import json
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep
from urllib.request import urlopen

ADDRESS = "http://127.0.0.1:8765"
FIXTURE = Path(__file__).with_name("fixtures") / "standard.png"


def main(command):
    app = subprocess.Popen([*command, "--fixture", str(FIXTURE.resolve())])
    try:
        deadline = monotonic() + 30
        state = None
        while monotonic() < deadline:
            if app.poll() is not None:
                raise RuntimeError(f"Companion exited with code {app.returncode}")
            try:
                with urlopen(ADDRESS + "/state", timeout=1) as response:
                    state = json.load(response)
                if state["status"] == "live":
                    break
            except OSError:
                pass
            sleep(0.2)
        assert state and state["status"] == "live", state
        assert state["source"] == "fixture", state
        assert state["augment"]["offers"] == [], state
        assert state["shop"]["status"] == "unavailable", state
        assert state["itemBench"]["status"] == "unavailable" and state["itemBench"]["suggestions"] == [], state
        assert state["compRecommendation"]["status"] == "unavailable", state
        assert state["carousel"]["status"] == "unavailable" and state["carousel"]["pick"] is None, state
        slots = state["shop"]["slots"]
        assert len(slots) == 5 and all(not slot["fresh"] and slot["name"] is None for slot in slots), state
        expected = {"gold": 42, "level": 6, "hp": 86, "stage": "3-2"}
        assert {field: state["game"][field] for field in expected} == expected, state
        assert all(state["fields"][field]["fresh"] for field in ("gold", "level", "hp", "stage")), state
        assert {field: state["fields"][field]["lastKnown"]["value"] for field in expected} == expected, state
        with urlopen(ADDRESS, timeout=2) as response:
            page = response.read()
            assert b'src="/carousel.js"' in page and b'href="/carousel.css"' in page
        for path in ("/main.js", "/main.css", "/carousel.css", "/ring.js", "/comp_icons.js", "/item_advisor.js"):
            with urlopen(ADDRESS + path, timeout=2) as response:
                assert response.read()
        with urlopen(ADDRESS + "/carousel.js", timeout=2) as response:
            tracker = response.read()
            assert all(label in tracker for label in (b"Carousel priorities", b"Build Queue", b"Paste a comp", b"position-board"))
        with urlopen(ADDRESS + "/catalog", timeout=2) as response:
            assert json.load(response) is None
        with urlopen(ADDRESS + "/status", timeout=2) as response:
            page = response.read()
            assert b"Capture and OCR diagnostics" in page and b"Augment offers" in page
            assert b'id="shop-slots"' in page
            assert b'id="item-bench"' in page
            assert b'id="comp-rank"' in page and b'id="carousel-panel"' in page
        with urlopen(ADDRESS + "/component-icons/DA_Component_RecurveBow", timeout=2) as response:
            image = response.read()
            assert response.headers.get_content_type() == "image/webp" and image[:4] == b"RIFF" and image[8:12] == b"WEBP"
        with urlopen(ADDRESS + "/diagnostics", timeout=2) as response:
            diagnostics = json.load(response)
        assert diagnostics["framesReceived"] >= diagnostics["framesAnalyzed"] >= 2, diagnostics
        assert diagnostics["frameSize"] == [1920, 1080], diagnostics
        assert all(diagnostics["lastAttempt"]["attempts"][field] for field in expected), diagnostics
        print(json.dumps(state, indent=2))
    finally:
        if app.poll() is None:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/PID", str(app.pid), "/T", "/F"], check=False)
            else:
                app.terminate()
        app.wait(timeout=10)


if __name__ == "__main__":
    main(sys.argv[1:])

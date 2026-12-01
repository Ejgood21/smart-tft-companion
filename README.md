# Smart TFT Companion

A standalone Windows companion that reads your Teamfight Tactics HUD and recommends which augment to take or reroll. It uses Windows Graphics Capture and local OCR. Its status page and JSON feed run on your PC. TFT Carousel in `Ejgood21/gaming-hub` is an independent app whose chooser informs this implementation.

## Test in a ranked match on Windows

1. Download the **Smart TFT Companion Windows x64** artifact from a successful **Windows executable** workflow on the Slice 3 PR and unzip it. The executable bundles its OCR engine and model.
2. Start a ranked match with the English HUD visible. Keep your usual resolution, window mode, and HUD scale for the first test. Double-click `smart-tft-companion.exe` once the game window is available. In the Windows picker, select the **TFT game window** if it appears. If you select a monitor, keep TFT visible on that monitor and open the status page on another display if possible.
3. Open the [local status page](http://127.0.0.1:8765/). Choose a **Planned comp** for the match or leave it on **Any comp**. The chooser is ready when the page says it is waiting for an augment choice. A failed live data check shows **Recommendations unavailable**.
4. Open the offer screen at **2-1**. A pass means the three displayed names match the three visible cards in order without typing, each readable card has a TAKE, REROLL, or SKIP call with an S/A/B/X fit tier, and associated comps are named where a fit exists. After an in-game reroll, check that the replacement appears in the same slot. When the chooser closes, the recommendations should disappear. Repeat at 3-2 and 4-2 if possible.
5. Compare gold, HP, level, and stage against the HUD. During carousel, last confirmed readings stay visible as **Stale** until the HUD is readable again.

The page leaves a field blank until it confirms a value. When a confirmed field becomes unreadable or expires, the page holds its last confirmed value and marks it **Stale**. The [JSON feed](http://127.0.0.1:8765/state) reports per-field confidence, freshness, and the last confirmed value and time. See [architecture](docs/architecture.md) for the feed contract and verification.

### If the page shows no readings

- Open **Capture and OCR diagnostics** during a match. `Capture capturing` means Windows opened the capture session. A rising **frames received** count confirms that images are reaching the companion. **Frames analyzed** counts OCR passes, and **Last skip** shows why a frame was dropped.
- If images arrive and OCR finds no values, check the frame size, viewport, crop coordinates, raw OCR text, and confidence in the diagnostics. If you chose a monitor, try reopening the companion and selecting the game window. Record the original picker selection before changing it.
- For a follow-up, send the TFT resolution and window mode, in-game HUD scale (if shown), Windows display scaling, whether you selected a window or monitor, and the diagnostics JSON (linked on the page). Include a screenshot showing the full HUD during a round if you’re comfortable sharing it. Review the screenshot and OCR text for personal details before sharing.

The app keeps game pixels and OCR on the machine. It reads public HTTPS data from TFT Academy and MetaTFT to verify the patch and build the recommendations. It needs no account, API key, Overwolf, paid service, or runtime LLM. It reads the four HUD fields and augment offers for personal use. Shop, board, bench, and items remain outside its capture scope.

## Develop and verify

Use Python 3.12 or later, Pillow, and Tesseract 5 with the English model. Source tests can run on Linux with a system Tesseract installation.

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python tests/smoke.py python -m companion
```

To run a specific screenshot through the normal feed, start the app with `python -m companion --fixture tests/fixtures/standard.png`. Fixture mode is marked in the JSON and status page. The Windows workflow builds the native picker helper with the Windows SDK, bundles Tesseract and its model, runs the fixture tests, and smoke-tests the one-file executable.

Slice 1’s retired local API implementation remains on the `slice-1/live-client-data-feed` branch. [Closed Slice 1 PR](https://github.com/Ejgood21/smart-tft-companion/pull/1)

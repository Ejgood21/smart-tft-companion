# Smart TFT Companion

A Windows companion that reads your visible Teamfight Tactics HUD and serves your gold, level, health, and stage to a local status page and JSON feed. It uses Windows Graphics Capture and offline OCR. The eventual web consumer is TFT Carousel in `Ejgood21/gaming-hub`.

## Test in a ranked match on Windows

1. Download the **Smart TFT Companion Windows x64** artifact from a successful **Windows executable** workflow and unzip it. The executable bundles its OCR engine and model.
2. Start a ranked match with the English HUD visible. Keep your usual resolution, window mode, and HUD scale for the first test. Double-click `smart-tft-companion.exe` once the game window is available. In the Windows picker, select the **TFT game window** if it appears. If you select a monitor, keep TFT visible on that monitor and open the status page on another display if possible.
3. Open the [local status page](http://127.0.0.1:8765/) and check the four values against the HUD at round 1-3. Compare gold after a buy, level after levelling, HP after taking damage, and stage after a round change. Allow two readable samples for a changed value to appear.
4. During carousel, check that the page keeps the last confirmed values and marks hidden readings **Stale**. When the HUD returns, check that current readings resume without reopening the companion. Close the game window to verify that readings stop updating. Reopen the companion and cancel the picker to verify the cancellation message.

The page leaves a field blank until it confirms a value. When a confirmed field becomes unreadable or expires, the page holds its last confirmed value and marks it **Stale**. The [JSON feed](http://127.0.0.1:8765/state) reports per-field confidence, freshness, and the last confirmed value and time. See [architecture](docs/architecture.md) for the feed contract and verification.

### If the page shows no readings

- Open **Capture and OCR diagnostics** during a match. `Capture capturing` means Windows opened the capture session. A rising **frames received** count confirms that images are reaching the companion. **Frames analyzed** counts OCR passes, and **Last skip** shows why a frame was dropped.
- If images arrive and OCR finds no values, check the frame size, viewport, crop coordinates, raw OCR text, and confidence in the diagnostics. If you chose a monitor, try reopening the companion and selecting the game window. Record the original picker selection before changing it.
- For a follow-up, send the TFT resolution and window mode, in-game HUD scale (if shown), Windows display scaling, whether you selected a window or monitor, and the diagnostics JSON (linked on the page). Include a screenshot showing the full HUD during a round if you’re comfortable sharing it. Review the screenshot and OCR text for personal details before sharing.

The app reads four HUD fields and needs no Riot API key, separate account, Overwolf, or paid service. It keeps screen frames in memory and does not access game memory, capture augment offers, or analyze the shop, board, bench, or items.

## Develop and verify

Use Python 3.12 or later, Pillow, and Tesseract 5 with the English model. Source tests can run on Linux with a system Tesseract installation.

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python tests/smoke.py python -m companion
```

To run a specific screenshot through the normal feed, start the app with `python -m companion --fixture tests/fixtures/standard.png`. Fixture mode is marked in the JSON and status page. The Windows workflow builds the native picker helper with the Windows SDK, bundles Tesseract and its model, runs the fixture tests, and smoke-tests the one-file executable.

Slice 1’s retired local API implementation remains on the `slice-1/live-client-data-feed` branch. [Closed Slice 1 PR](https://github.com/Ejgood21/smart-tft-companion/pull/1)

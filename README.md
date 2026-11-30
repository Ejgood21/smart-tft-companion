# Smart TFT Companion

A Windows companion that reads your visible Teamfight Tactics HUD and serves your gold, level, health, and stage to a local status page and JSON feed. It uses Windows Graphics Capture and offline OCR. The eventual web consumer is TFT Carousel in `Ejgood21/gaming-hub`.

## Test in a ranked match on Windows

1. Download the **Smart TFT Companion Windows x64** artifact from a successful **Windows executable** workflow and unzip it. Double-click `smart-tft-companion.exe`. The executable bundles its OCR engine and model.
2. Start a ranked match. Use 16:9 borderless windowed mode with the English HUD visible and start the companion once the game window is available. In the Windows picker, select the **TFT game window**. Windows can also list monitors in this picker. Selecting the game window keeps the capture focused on TFT.
3. Open the [local status page](http://127.0.0.1:8765/) and check the four values against the HUD at round 1-3. Compare gold after a buy, level after levelling, HP after taking damage, and stage after a round change. Allow two readable samples for a changed value to appear.
4. Close the game window and verify that the page stops showing current readings. Reopen the companion and cancel the picker to verify the cancellation message. Close the companion window when finished.

The page leaves a field blank when it cannot read it confidently or the last sample has expired. Use the [JSON feed](http://127.0.0.1:8765/state) to inspect per-field confidence and freshness. The capture heuristics have a small fixture benchmark and still need validation on current ranked Windows matches. See [architecture](docs/architecture.md) for the feed contract and evidence.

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

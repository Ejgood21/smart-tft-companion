# Smart TFT Companion

A standalone Windows companion that reads your Teamfight Tactics HUD, recommends which augment to take or reroll, and flags shop champions for your selected comp. It uses Windows Graphics Capture and local OCR. Its status page and JSON feed run on your PC. TFT Carousel in `Ejgood21/gaming-hub` is an independent app whose chooser informs this implementation.

## Test in a ranked match on Windows

1. In GitHub Actions, filter **Windows executable** runs to the `slice-5/board-bench-reading` branch. Open the successful run for the commit you are testing, download **Smart TFT Companion Windows x64**, and unzip it. The executable bundles its OCR engine and model. [Windows executable runs](https://github.com/Ejgood21/smart-tft-companion/actions/workflows/windows.yml?query=branch%3Aslice-5%2Fboard-bench-reading)
2. Start a ranked match with the English HUD visible. Keep your usual resolution, window mode, and HUD scale for the first test. Double-click `smart-tft-companion.exe` once the game window is available. In the Windows picker, select the **TFT game window** if it appears. If you select a monitor, keep TFT visible on that monitor and open the status page on another display if possible.
3. Open the local status page and leave **Planned comp** on **Any comp**. With a full shop visible, compare the five **Shop** cards against the game. A pass means the names and prices match all five slots from left to right and the cards show no buy flags. [Local status page](http://127.0.0.1:8765/)
4. Select a **Planned comp** and wait for a shop refresh or reroll in TFT. A pass means all five names and prices track the new shop once confirmed. Champions on the selected guide's final lineup show green **BUY** with the guide tier if you have enough gold, or **Unaffordable** if you don't. Other champions show muted **Ignore**. If the app can't confirm current gold, eligible slots show **Gold unread**. If the shop disappears, its reading becomes **Stale** and buy flags clear. A failed live data check leaves the slots unread and buy flags unavailable.
5. At **2-1**, check that the three augment names match the visible cards in order. Each readable card should have a TAKE, REROLL, or SKIP call with an S/A/B/X tier and comp names where a fit exists. When the chooser closes, the recommendations should disappear.
6. Compare gold, HP, level, and stage against the HUD. During carousel, last confirmed HUD readings stay visible as **Stale** until the HUD is readable again.

### Board and bench acceptance

Open **Board and bench** on the local status page during planning. Buy two copies of a champion, field one, then sell the bench copy. A pass means the matching board and bench slots fill after confirmation, the roster shows two copies and **1 to 2★**, and the sale reduces the count to one and clears the upgrade flag. A selected comp shows its tier and highlights an affordable copy that completes an upgrade. A bench-only unit contributes no active traits. During carousel the last roster should stay visible as **Stale**, with roster-based shop and augment advice suspended.

Normal TFT board and bench views show star badges and 3D models. In those views this build can report observed badges and unread slots. The label OCR, roster transitions, and advice have fixture coverage. Full ranked acceptance still requires a verified Set 19 identity source. [Riot’s champion inspect UI](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-13-12-notes/#ui-changes)

The page leaves a field blank until it confirms a value. When a confirmed field becomes unreadable or expires, the page holds its last confirmed value and marks it **Stale**. The [JSON feed](http://127.0.0.1:8765/state) reports per-field confidence, freshness, and the last confirmed value and time. See [architecture](docs/architecture.md) for the feed contract and verification.

### If the page shows no readings

- Open **Capture and OCR diagnostics** during a match. `Capture capturing` means Windows opened the capture session. A rising **frames received** count confirms that images are reaching the companion. **Frames analyzed** counts OCR passes, and **Last skip** shows why a frame was dropped.
- If images arrive and OCR finds no values, check the frame size, viewport, crop coordinates, raw OCR text, and confidence in the diagnostics. If you chose a monitor, try reopening the companion and selecting the game window. Record the original picker selection before changing it.
- For a follow-up, send the TFT resolution and window mode, in-game HUD scale (if shown), Windows display scaling, whether you selected a window or monitor, and the diagnostics JSON (linked on the page). Include a screenshot showing the full HUD during a round if you’re comfortable sharing it. Review the screenshot and OCR text for personal details before sharing.

The app keeps game pixels and OCR on the machine. It reads public HTTPS data from TFT Academy and MetaTFT to verify the patch and build the recommendations. It needs no account, API key, Overwolf, paid service, or runtime LLM. It reads the HUD, augment offers, shop footers, and visible board and bench badges for personal use. Equipped and spare items are outside this slice.

## Develop and verify

Use Python 3.12 or later, Pillow, and Tesseract 5 with the English model. Source tests can run on Linux with a system Tesseract installation.

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python tests/smoke.py python -m companion
```

To run a specific screenshot through the normal feed, start the app with `python -m companion --fixture tests/fixtures/standard.png`. Fixture mode is marked in the JSON and status page. The Windows workflow builds the native picker helper with the Windows SDK, bundles Tesseract and its model, runs the fixture tests, and smoke-tests the one-file executable.

Slice 1’s retired local API implementation remains on the `slice-1/live-client-data-feed` branch. [Closed Slice 1 PR](https://github.com/Ejgood21/smart-tft-companion/pull/1)

# Smart TFT Companion

A standalone Windows companion that reads your Teamfight Tactics HUD, augment offers, shop, and loose item components. It uses Windows Graphics Capture, local OCR, and icon matching. Its status page and JSON feed run on your PC. TFT Carousel in `Ejgood21/gaming-hub` is an independent app whose advice logic informs this implementation.

## Test in a ranked match on Windows

1. On the Slice 7 PR, open the successful **Windows executable** check for the commit you want to test. Download **Smart TFT Companion Windows x64** and unzip it. The executable bundles its OCR engine and icon references.
2. Start a ranked match with the English HUD visible. Keep your usual resolution, window mode, and HUD scale for the first test. Double-click `smart-tft-companion.exe` once the game window is available. In the Windows picker, select the **TFT game window** if it appears. If you select a monitor, keep TFT visible on that monitor and open the status page on another display if possible.
3. Open the local status page and leave **Planned comp** on **Any comp**. With a full shop visible, compare the five **Shop** cards against the game. A pass means the names and prices match all five slots from left to right and the cards show no buy flags. [Local status page](http://127.0.0.1:8765/)
4. Select a **Planned comp** and wait for a shop refresh or reroll in TFT. A pass means all five names and prices track the new shop once confirmed. Champions on the selected guide's final lineup show green **BUY** with the guide tier if you have enough gold, or **Unaffordable** if you don't. Other champions show muted **Ignore**. If the app can't confirm current gold, eligible slots show **Gold unread**. If the shop disappears, its reading becomes **Stale** and buy flags clear. When live data is unavailable, confirmed shop names and prices remain visible in read-only mode.
5. At **2-1**, check that the three augment names match the visible cards in order. Each readable card should have a TAKE, REROLL, or SKIP call with an S/A/B/X tier and comp names where a fit exists. When the chooser closes, the recommendations should disappear.
6. Compare gold, HP, level, and stage against the HUD. During carousel, last confirmed HUD readings stay visible as **Stale** until the HUD is readable again.

### Test the item bench

1. Keep **Planned comp** on **Any comp** and check **Item bench**. Compare each icon, name, and count against the loose components on the left side of TFT. Duplicate loose components should increase the count. This view should have no craft suggestions.
2. Choose your **Planned comp**. Open a loot orb, or check just after returning from a carousel pick. A pass means the new component appears after two agreeing reads and the craftable list reflects the guide's item order. A recipe with two identical components should only appear once both are present.
3. Use components in game and check that the spent copies leave the count and any recipe they no longer cover disappears. When the player tray cannot be verified, the section should show **Stale** and clear craft suggestions. An unread slot contributes no ingredients. If the live data check fails, confirmed component counts continue updating and item suggestions show as unavailable.

### Test the comp ranking and carousel

1. Leave **Planned comp** on **Any comp**. Compare **Comp recommendations** before and after a shop refresh, loot orb, or augment choice. A pass means the ranked lines and their one-line drivers follow the visible evidence. A champion mentioned in a driver should be in the current shop. Pin a comp and verify that its standing and the best alternative appear.
2. Check the level or roll call against current gold, HP, level, and stage. When a HUD number becomes stale, the call should show as unavailable. A call to buy XP is for one purchase toward the target level.
3. Compare **Carousel** with the planned comp's component needs before entering a shared draft. In the carousel, check the green marker against the matching item icon on screen. A pass means it identifies the highest-priority confirmed component available, clears when the choice disappears, and leaves an unread champion portrait unnamed. When inventory is unread, the guide order is prep only. The live ranked carousel layout still needs verification on Windows.

The page leaves a field blank until it confirms a value. When a confirmed field becomes unreadable or expires, the page holds its last confirmed value and marks it **Stale**. The [JSON feed](http://127.0.0.1:8765/state) reports per-field confidence, freshness, and the last confirmed value and time. See [architecture](docs/architecture.md) for the feed contract and verification.

### If the page shows no readings

- Open **Capture and OCR diagnostics** during a match. `Capture capturing` means Windows opened the capture session. A rising **frames received** count confirms that images are reaching the companion. **Frames analyzed** counts OCR passes, and **Last skip** shows why a frame was dropped.
- If images arrive and OCR finds no values, check the frame size, viewport, crop coordinates, raw OCR text, and confidence in the diagnostics. If you chose a monitor, try reopening the companion and selecting the game window. Record the original picker selection before changing it.
- For a follow-up, send the TFT resolution and window mode, in-game HUD scale (if shown), Windows display scaling, whether you selected a window or monitor, and the diagnostics JSON (linked on the page). Include a screenshot showing the full HUD during a round if you’re comfortable sharing it. Review the screenshot and OCR text for personal details before sharing.

The app keeps game pixels and OCR on the machine. It reads public HTTPS data from TFT Academy and MetaTFT to verify the patch and build the recommendations. It needs no account, API key, Overwolf, paid service, or runtime LLM. Its item recognition covers loose components. Champion placement and equipped items are outside this slice.

## Develop and verify

Use Python 3.12 or later, Pillow, and Tesseract 5 with the English model. Source tests can run on Linux with a system Tesseract installation.

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python tests/smoke.py python -m companion
```

To run a specific screenshot through the normal feed, start the app with `python -m companion --fixture tests/fixtures/standard.png`. Fixture mode is marked in the JSON and status page. The Windows workflow builds the native picker helper with the Windows SDK, bundles Tesseract and its model, runs the fixture tests, and smoke-tests the one-file executable.

Slice 1’s retired local API implementation remains on the `slice-1/live-client-data-feed` branch. [Closed Slice 1 PR](https://github.com/Ejgood21/smart-tft-companion/pull/1)

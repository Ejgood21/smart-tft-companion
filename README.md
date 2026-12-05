# Smart TFT Companion

A standalone Windows companion that reads your Teamfight Tactics HUD, augment offers, shop, and items. It uses Windows Graphics Capture, local OCR, and icon matching. Its status page and JSON feed run on your PC. TFT Carousel in `Ejgood21/gaming-hub` is an independent app whose advice logic informs this implementation.

## Test in a ranked match on Windows

1. On the PR for the build you are testing, open the successful **Windows executable** run for its head commit. Download **Smart TFT Companion Windows x64**, unzip it, and double-click `smart-tft-companion.exe` once a ranked match is running. Select the **TFT game window** in the Windows picker. [Local Carousel view](http://127.0.0.1:8765/)
2. Open **Explore builds**. Its ranked cards show the same fit details and **Aim here** action as Carousel. Click a card to pin its guide. Then press **Ctrl+V** while focused on the page to switch to a current TFT Academy team code. The queue, selected guide, and Final board should switch together. Invalid codes leave the current plan intact.
3. Compare the five corner badges. Gold, HP, Level, Round, and XP should agree with the game HUD when readable. Unknown values are `?`. Compare the Final board with Academy, including hex positions, stars, planned items, and the unplaced units list.
4. Check **Components** against your loose item tray. Use its **+** and **−** controls to enter a count. **Entered** marks the count you supplied. Use **Use capture** to return that component to the detected count. To record an equipped item, use **+ Received item** and choose its holder. A manual count must affect crafting and carousel priorities. A completed item should move to **Completed** and appear on its assigned holder.
5. Reroll the shop in game. Compare the five names and prices, then check green **BUY** flags against the pinned lineup and your gold. At **2-1**, compare all three offers in the **Augment choices** popup. Reroll an offer in TFT and check that the new name and verdict appear without input in the companion. At carousel, follow the highlighted pick and its map position.
6. For a side-by-side trust test, open [the direct status URL](http://127.0.0.1:8765/status) and expand **Side-by-side inputs** and choose **Freeze inputs**. Compare both apps with the same guide, components, completed items, and held augments. Keep any manually entered champions consistent across both views. Visible shop offers are recorded separately from owned champions.

### Follow the Academy desktop pin

1. Pin a comp in the TFTAcademy desktop app. Leave its name and **All Comps** button visible over the game. In the companion's Windows picker, select the **monitor** that shows TFT. A game-window capture excludes the desktop overlay.
2. Check that the companion loads the same comp, Build Queue, and Final board. Change the pin in Academy and check that the companion follows. Briefly hiding the overlay should leave the current plan in place.
3. Pick a comp in the companion or paste a team code. Changes in Academy should leave that choice in place. **New game** enables following again. If the comp is missing, check **Academy Overlay** at the direct status URL.

### Check items on your board

1. Start capture before the next round begins. Stay on your own board with the shop open. During planning, put a component on a unit and leave a completed item loose on the bench. Give the companion two clear frames. Check **Components** for the loose component counts and **Completed** for the equipped items and loose completed item. Try placing a second copy of a component to check that both are counted. Holder assignments are entered separately.
2. Leave a loose component that completes one of the equipped components. Check **Game decisions** for **Finish on board** and confirm the carousel priority updates. Change a component count manually or record a completed item and confirm that the entered value takes precedence. **Use capture** returns that item to the captured count.
3. Scout an opponent with different items, return home, then watch the transition to combat. The last confirmed board counts should stay visible. The opponent’s items should never appear, and an expired board read should stop driving craft suggestions. Repeat when another player appears on your board. The next clear planning round should pick up any changes.
4. Repeat later in the match, including around **4-6**. Equip another completed item, then spend or move a loose component. After two clear home planning frames, check that **Completed** counts both loose and equipped completed items and **Components** drops the old loose count. **Mark made** is a manual action.
5. For a missed read, open [the direct status URL](http://127.0.0.1:8765/status) and expand **Capture and OCR diagnostics**. Copy **ITEM BENCH**, **BOARD ITEMS**, and **RECENT INVENTORY CHANGES**, or download the linked diagnostics JSON. Note the round, resolution, and HUD scale. Use manual entry while a board read is unavailable.

### Check the carousel and equipped counts

1. Pin a comp before **2-4**. At carousel, check the large **Take** call, its highlighted icon on the map, and the **Next best** choices. Watch another player take the top item. It should disappear from the map and the next available choice should become the call.
2. During home planning, equip a loose component. Its loose count should drop and its **Owned** total should stay steady. A confirmed board match adds the **equipped** count. Check that equipped completed items stay in **Completed** during combat and scouting.

### If the page shows no readings

- Open **Diagnostics**, then **Capture and OCR diagnostics** during a match. `Capture capturing` means Windows opened the capture session. A rising **frames received** count confirms that images are reaching the companion. **Frames analyzed** counts OCR passes, and **Last skip** shows why a frame was dropped.
- If images arrive and OCR finds no values, check the frame size, viewport, crop coordinates, raw OCR text, and confidence in the diagnostics. The text crop percentage is a recognition profile. TFT does not report the HUD setting to this app. If you chose a monitor, try reopening the companion and selecting the game window. Record the original picker selection before changing it.
- For XP, check the **XP** entry for the level-label gate, crop, and ratio text. At the augment chooser, check **AUGMENT CHOOSER** for the round, heading or reroll-button row, and matched slots. During home planning, check **BOARD ITEMS** for the countdown and shop evidence, then **ITEM BENCH** for the grid attempts and scale. The tray grid is only tested once the home-board checks pass.
- For a follow-up, send the TFT resolution and window mode, in-game HUD scale (if shown), Windows display scaling, whether you selected a window or monitor, and the diagnostics JSON (linked on the page). Include a screenshot showing the full HUD during a round if you’re comfortable sharing it. Review the screenshot and OCR text for personal details before sharing.

The app keeps game pixels and OCR on the machine. It reads public HTTPS data from TFT Academy and MetaTFT to verify the patch and build the recommendations. It needs no account, API key, Overwolf, paid service, or runtime LLM. Item recognition covers loose and equipped components and completed items during confirmed home planning. An unread equipped item leaves the other confirmed counts visible.

## Develop and verify

Use Python 3.12 or later, Pillow, and Tesseract 5 with the English model. Source tests can run on Linux with a system Tesseract installation.

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python tests/smoke.py python -m companion
```

To run a specific screenshot through the normal feed, start the app with `python -m companion --fixture tests/fixtures/standard.png`. Fixture mode is marked in the JSON and diagnostics page. The Windows workflow builds the native picker helper with the Windows SDK, bundles Tesseract and its model, runs the fixture tests, and smoke-tests the one-file executable.

The browser parity check uses Playwright and Chromium. Run `PYTHONPATH=. python tests/check_main_browser.py` after installing them. Regenerate the bundled v1 view with `python scripts/sync_carousel.py /path/to/gaming-hub` from the revision recorded in the generated files. To regenerate the ranking reference, run `node tests/check_v1_ranking.cjs /path/to/gaming-hub`.

Slice 1’s retired local API implementation remains on the `slice-1/live-client-data-feed` branch. [Closed Slice 1 PR](https://github.com/Ejgood21/smart-tft-companion/pull/1)

Use **New game** in the header between matches. It clears tracker and capture data, starts a fresh catalogue check, and opens the capture picker if the previous capture has ended.

# Smart TFT Companion

A standalone Windows companion that reads your Teamfight Tactics HUD, augment offers, shop, and items. It uses Windows Graphics Capture, local OCR, and icon matching. Its status page and JSON feed run on your PC. TFT Carousel in `Ejgood21/gaming-hub` is an independent app whose advice logic informs this implementation.

## Test in a ranked match on Windows

1. On the PR for the build you are testing, open the successful **Windows executable** run for its head commit. Download **Smart TFT Companion Windows x64**, unzip it, and double-click `smart-tft-companion.exe` once a ranked match is running. Select the **TFT game window** in the Windows picker. [Local Carousel view](http://127.0.0.1:8765/)
2. A new game opens **Explore builds** without a goal comp. Its ranked cards show the same fit details and **Aim here** action as Carousel. Click a card to pin its guide. Then press **Ctrl+V** while focused on the page to switch to a current TFT Academy team code. The queue, selected guide, and Final board should switch together. Invalid codes leave the current plan intact.
3. Compare the five corner badges. Gold, HP, Level, Round, and XP should agree with the game HUD when readable. Unknown values are `?`. Compare the Final board with Academy, including hex positions, stars, planned items, and the unplaced units list.
4. Check the item strip above the queue against your loose components and completed items. Hover over an icon for its name. Check the **Next** badge in **Carousel priorities** against the first remaining queue card. Both should react as you pick up, equip, and combine items.
5. Reroll the shop in game. Compare the five names and prices, then check green **BUY** flags against the pinned lineup and your gold. At **2-1**, compare all three offers in the **Augment choices** popup. Reroll an offer in TFT and check that the new name and verdict appear without input in the companion. At carousel, follow the highlighted pick and its map position.
6. For a side-by-side trust test, open [the direct status URL](http://127.0.0.1:8765/status) and expand **Side-by-side inputs** and choose **Freeze inputs**. Compare both apps with the same guide, components, completed items, and held augments. Keep any manually entered champions consistent across both views. Visible shop offers are recorded separately from owned champions.

### Check the goal and item advice

Start a match and compare the fit scores in the ranked list. Choose **Aim here** or paste an Academy team code to set a goal. Check that the shop, queue, carousel priorities, anvil, and augment chooser refer to that goal.

When you receive an off-plan item, check **Item advice** for a holder, three item icons, a tier, average place, and game count. S and A are marked **Recommended**. B, C, and D are marked **Below threshold**. For an emblem absent from the ranked Academy guides, check for an exact MetaTFT build and a named comp. If a pivot is offered, the current goal stays selected until you tap **Pivot to**.

### Check the augment chooser

At **2-1**, **3-2**, or **4-2**, compare the popup with the three cards in TFT. Follow the named **REROLL** instruction using that card's game button. Each reroll should update the popup, and it should never ask you to use an already-spent button. After choosing an augment, check for its symbol in **Taken augments** during normal play. Start a **New game** and check that the symbols clear. For a missed read, the direct status page shows the chooser titles, button states, and taken-icon matches under **Capture and OCR diagnostics**.

Click an offer card to record it as taken. Click it again or use **Undo** in **Taken augments** to remove your mark. Clicking a different card in the same round replaces the mark.

### Use Smeech’s three emblems

Open **Smeech** and click your three emblems. Search is optional. Read **Best overall** for the goal comp, holders, and any emblem to leave out. Close alternatives appear below it. **Aim here** sets the goal and records the three emblems in your inventory. The finder needs the live catalog to recommend a comp.

### Check carousel picks against the queue

For Hyperpop Reroll, with Gargoyle Stoneplate first and a Chain Vest already owned, check that the carousel leads with Negatron Cloak when it is present. The list and the live ring use the same queue order. An early pick can prioritize a later component if the companion observed it drop and the first item's component still has enough chances to drop. The ring gives the reason on that pick.

### Compare comp icons with Academy

Open **Explore builds** and compare the same guides with [the live Academy tierlist](https://tftacademy.com/tierlist/comps). Check the outline, the badge at the top, and any featured item or augment at the bottom. The same icon should appear when the guide is pinned or shown as the next best comp.

### Try the Academy desktop suggestion

1. Pin a comp in the TFTAcademy desktop app. Leave its name and **All Comps** button visible over the game. In the companion's Windows picker, select the **monitor** that shows TFT. A game-window capture excludes the desktop overlay.
2. Check that the ranked list shows a **Detected** button for the Academy comp. Change the pin in Academy and check that the button follows. Tap it to load the Build Queue and Final board.
3. Pick a comp in the companion or paste a team code. Changing the Academy overlay updates the suggestion. **New game** returns to the unselected list. If the suggestion is missing, check **Academy Overlay** at the direct status URL.

### Compare the selected build with Academy

Pin a comp and find **Academy build** above the plan. Compare the eight augment icons and type order, then the Early Units, Flex Units, and Alt Builds. Hover over a champion or item icon for its name. **TFTAcademy** and **MetaTFT** in the topbar open the sites’ search pages, including before you aim. Use **Open in new tab** if a site cannot open inside the dialog.

### Check items on your board

1. On your board during planning, leave the shop and on-board unit count visible. Combine a queued item and click **Analyze items now**. Check that the used components disappear, the completed item appears, and the queue advances. Start capture midway through planning and try again. One click scans the next frame without waiting for a round change.
2. Leave a loose component that completes an equipped component. Check **Game decisions** for **Finish on board** and confirm the carousel priority updates.
3. Try **Analyze items now** while scouting and during combat. The app should leave the last confirmed counts visible and show why the scan was blocked. Return home during planning and try again.
4. Click **Mark as built** on a queue item without recording its components. Check that the item moves to **Completed**. Click **Restore** to return it to the queue. For an off-list item, open the item's replacement choices and mark the replacement as built there.
5. For a missed read, open [the direct status URL](http://127.0.0.1:8765/status) and expand **Capture and OCR diagnostics**. Copy **ITEM BENCH**, **BOARD ITEMS**, **MANUAL ITEM SCAN**, and **RECENT INVENTORY CHANGES**, or download the linked diagnostics JSON. Note the round, resolution, and HUD scale.

### Check the carousel and equipped counts

1. Pin a comp before **2-4**. At carousel, check that the named item icons keep rotating smoothly between reads and the large **Take** call follows the highlighted position. Watch another player take the top item. It should leave the map as soon as the next ring read detects it, and the next available choice should become the call.
2. During home planning, equip a loose component. Its loose count should drop after confirmation. Check that confirmed completed items stay visible during combat and scouting.

### If the page shows no readings

- Open [the direct status URL](http://127.0.0.1:8765/status), then expand **Capture and OCR diagnostics** during a match. `Capture capturing` means Windows opened the capture session. A rising **frames received** count confirms that images are reaching the companion. **Frames analyzed** counts OCR passes, and **Last skip** shows why a frame was dropped.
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

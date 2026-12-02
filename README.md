# Smart TFT Companion

A standalone Windows companion that reads your Teamfight Tactics HUD, augment offers, shop, and loose item components. It uses Windows Graphics Capture, local OCR, and icon matching. Its status page and JSON feed run on your PC. TFT Carousel in `Ejgood21/gaming-hub` is an independent app whose advice logic informs this implementation.

## Test in a ranked match on Windows

1. On the Slice 8 PR, open the successful **Windows executable** run for its head commit. Download **Smart TFT Companion Windows x64**, unzip it, and double-click `smart-tft-companion.exe` once a ranked match is running. Select the **TFT game window** in the Windows picker. Keep your usual resolution, window mode, and HUD scale. [Local Carousel view](http://127.0.0.1:8765/)
2. Start with **Any comp** to see **Explore builds**. Select a **Planned comp** and check that its title, **Next item**, **Build Queue**, and **Best alternative** take over. Use **Explore builds** to return to the rankings. **Pivot** shows the guide's alternate items for that queue holder.
3. Compare the corner badge against your HUD. Gold, HP, Level, Round, and XP should agree when readable. A question mark means the app has no reading for that field. Check especially HP on ultrawide and XP in the format shown in-game, such as **4/6**.
4. Reroll the shop in game, then check all five names and prices from left to right. With a comp selected, eligible slots show **BUY** when you can afford them or **Unaffordable** when you cannot. At **2-1**, compare the three **Augment choices** and their TAKE, REROLL, or SKIP calls.
5. Compare **Components** with your loose item tray, then open a loot orb or use an item. The counts and **Craftable for your comp** should follow the change. At carousel, compare **Carousel priorities** and use the green marker to locate the suggested component on the ring.
6. For a side-by-side trust test, open [Diagnostics](http://127.0.0.1:8765/status), expand **Side-by-side inputs**, and choose **Freeze inputs**. Enter the comparable component and augment inputs in v1 and compare the pinned comp, augment calls, and carousel order. Shop offers are opportunities in v2 and must not be entered as owned champions in v1. The diagnostic snapshot records the other inputs v2 used.

### If the page shows no readings

- Open **Diagnostics**, then **Capture and OCR diagnostics** during a match. `Capture capturing` means Windows opened the capture session. A rising **frames received** count confirms that images are reaching the companion. **Frames analyzed** counts OCR passes, and **Last skip** shows why a frame was dropped.
- If images arrive and OCR finds no values, check the frame size, viewport, crop coordinates, raw OCR text, and confidence in the diagnostics. The text crop percentage is a recognition profile. TFT does not report the HUD setting to this app. If you chose a monitor, try reopening the companion and selecting the game window. Record the original picker selection before changing it.
- For a follow-up, send the TFT resolution and window mode, in-game HUD scale (if shown), Windows display scaling, whether you selected a window or monitor, and the diagnostics JSON (linked on the page). Include a screenshot showing the full HUD during a round if you’re comfortable sharing it. Review the screenshot and OCR text for personal details before sharing.

The app keeps game pixels and OCR on the machine. It reads public HTTPS data from TFT Academy and MetaTFT to verify the patch and build the recommendations. It needs no account, API key, Overwolf, paid service, or runtime LLM. Its item recognition covers loose components. Champion placement and equipped items are outside this slice.

## Develop and verify

Use Python 3.12 or later, Pillow, and Tesseract 5 with the English model. Source tests can run on Linux with a system Tesseract installation.

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python tests/smoke.py python -m companion
```

To run a specific screenshot through the normal feed, start the app with `python -m companion --fixture tests/fixtures/standard.png`. Fixture mode is marked in the JSON and diagnostics page. The Windows workflow builds the native picker helper with the Windows SDK, bundles Tesseract and its model, runs the fixture tests, and smoke-tests the one-file executable.

The browser layout check uses Playwright and Chromium. Run `PYTHONPATH=. python tests/check_main_browser.py` after installing them. To regenerate the ranking reference, run `node tests/check_v1_ranking.cjs /path/to/gaming-hub`.

Slice 1’s retired local API implementation remains on the `slice-1/live-client-data-feed` branch. [Closed Slice 1 PR](https://github.com/Ejgood21/smart-tft-companion/pull/1)

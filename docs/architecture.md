# Architecture

## Stack

Use **Python 3.13 with PyInstaller one-file builds** for 64-bit Windows. The feed uses the Python standard library and an HTML page opened in the system browser. PyInstaller bundles the interpreter, modules, and status page into one executable. The player double-clicks the executable and has nothing else to install. Build it on Windows because PyInstaller targets the operating system it runs on. The source and tests also run on Linux under Python 3.12 or later.

A native Rust binary could be smaller and avoid PyInstaller's temporary extraction on startup. Tauri 2 would also need a WebView2 runtime strategy for a desktop UI, while this app already needs an HTTP feed and can use the browser for its small status page. Python gives the feed a dependency-free runtime at the source level and lets Slice 2 use the same language for capture, image processing, and fixture-based tests. Accept PyInstaller's larger executable and extraction step in exchange for a single file that includes native extensions if Slice 2 needs them.

## Live client and state lifecycle

The app requests Riot's `https://127.0.0.1:2999/liveclientdata/allgamedata` approximately every 500 ms using a single worker with a 400 ms socket timeout. The client directly connects to the fixed loopback address and ignores redirects. Riot serves this endpoint with a self-signed certificate. The TLS verification exception applies only to this connection's private context. The app makes no outbound Internet requests.

The parser accepts `gameData.gameMode` values of `TFT` and `TFT_*`. It reads `activePlayer.currentGold`, `level`, `currentXp` or `experience`, and health. It prefers `activePlayer.championStats.currentHealth` for the local player. Lobby health comes from `scores.health`, `health`, or `championStats.currentHealth`, and lobby level comes from `allPlayers[].level`. An identity match can fill missing local HP and level in either direction. Identities are used only during parsing. The output contains lobby slots in client order and overwrites the previous sample in memory on each successful poll.

The feed starts **idle** and goes **live** after the first sample. The next failed poll, incomplete response, response from a different game, or Riot `GameEnd` event changes a previously live feed to **stale**. The feed retains the last good values and their timestamp. Polling continues so the next valid match returns the feed to live. A partially populated TFT response can still be live. A missing metric is represented by `null`, and a reported zero is preserved.

For `TFT`, the estimator looks up the latest nominal round start at or before `gameData.gameTime`. Stage 2 starts at about 140 seconds in the lookup, and stage 3 at about 445. The published Synapse schedule supplies the initial round timing estimates. These timings are approximate and can drift with combat length, pacing changes, and queue rules. The estimate holds at the last table entry, `7-1`, for games that run beyond it. Alternate `TFT_*` modes receive `null` because this project has no timing model for them. [Riot Live Client Data API](https://developer.riotgames.com/docs/lol#game-client-api_live-client-data-api) · [TFT Synapse capture source](https://docs.rs/crate/tft-synapse-capture/0.7.1/source/src/live_api.rs)

## Local feed contract

The service binds IPv4 loopback at `127.0.0.1:8765`. `GET /` serves the status page. `GET /state` serves a fresh read of the latest in-memory snapshot as JSON with `Cache-Control: no-store`.

| Field | Meaning |
| --- | --- |
| `status` | `idle`, `live`, or `stale` |
| `updatedAt` | UTC timestamp for the last good poll, or `null` |
| `game` | Last accepted TFT sample, or `null` while idle |
| `game.gold`, `game.hp`, `game.level`, `game.xp` | Direct client values or `null` if unavailable |
| `game.gameTimeSeconds` | Riot's game clock in seconds |
| `game.stageEstimate` | A string like `3-2`, or `null` when no estimate applies |
| `game.players` | Lobby records with one-based `slot`, `hp`, and `level` |

The server checks the Host header against the loopback address and localhost. CORS is enabled on `/state` for `https://ejgood21.github.io`, the documented GitHub Pages origin for `gaming-hub`. It serves credential-free GET and HEAD requests and responds to preflights for those methods from that origin. Browser permissions for a public page to access the local network still apply. Consumers must check `status` before using a sample as current. [Gaming Hub hosting documentation](https://github.com/Ejgood21/gaming-hub#github-pages-hosting)

## Test fixtures

`tests/fixtures/allgamedata.tft.json` is a synthetic TFT playback fixture based on Riot's Live Client Data shape and the TFT field paths documented in TFT Synapse's implementation. The cloud environment has no running TFT client or current match capture. `allgamedata.riot-sample.json` retains the feed-relevant fields from Riot's published League of Legends example, which exercises the mode guard. A Windows TFT capture is still needed to confirm availability and meaning of all the TFT fields on the current client and to tune the round timing table. [Riot's published sample](https://static.developer.riotgames.com/docs/lol/liveclientdata_sample.json) · [TFT Synapse capture source](https://docs.rs/crate/tft-synapse-capture/0.7.1/source/src/live_api.rs)

## Slice 2

Capture the visible TFT window using Windows Graphics Capture with player consent. Keep frames in memory and crop the shop, bench, board, and item regions. Use Python with OpenCV template matching for champion portraits and item icons, then benchmark on manually labeled screenshots at different resolutions, display scales, and UI settings. Add confidence and freshness to the recognition results so the feed can represent uncertainty. Test a Windows one-file build early with the capture binding, OpenCV dependencies, and packaged templates.

The capture path will use pixels drawn to the player's screen. It requires no game process access, Vanguard changes, or Overwolf. Augment offers are excluded. Any future picked-augment feature requires a separate policy review. TFT Carousel's feed integration is a later slice.

# Smart TFT Companion architecture

## Slice 1 outcome

The original implementation polled League of Legends’ Live Client Data endpoint at `127.0.0.1:2999`. The executable and stub feed passed CI. During both a real ranked match and Tocker’s Trials on standalone TFT, the endpoint refused connections. The investigation found no verified replacement local feed suitable for this project. PR #1 was closed without merging and its branch was retained. Slice 2 starts from `main` and carries forward the loopback server, status page, feed contract, and applicable feed tests. [Slice 1 closure](https://github.com/Ejgood21/smart-tft-companion/pull/1#issuecomment-7289493925) · [Riot’s 18.6 standalone launch](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-18-6/)

## Capture and recognition

The Windows x64 distribution is one PyInstaller file with Python, Pillow, a native C++/WinRT helper, and Tesseract with its English model. At startup, the helper opens the Windows Graphics Capture picker. The player chooses a window and can decline. Declining leaves the server available with a cancellation status. The helper starts a Direct3D capture session after a selection and emits in-memory frames and timestamps to the Python process over an anonymous pipe. Frames and OCR text stay on the machine.

The target is ranked TFT with the English HUD. The four HUD fields do not identify the queue. A live test of the first Slice 2 build started the capture session but returned zero values. The original aspect-ratio gate reproduced that failure on a padded fixture. A capture session can also start before any frame arrives. The player's capture dimensions and OCR output were unavailable for that build.

The recognizer derives its crop coordinates from each capture viewport. It tries the whole frame, a viewport inside dark padding when found, and a centered 16:9 viewport when the frame is a different shape. It can retry HUD groups at nearby scales around their screen anchors. It keeps the successful layout and tries alternative geometry as needed. A monitor capture mixes the game and anything visible around or over it. The viewport heuristics cover full-frame and padded captures. Select the game window when the game occupies only part of a monitor.

The reader locates the level badge by its label and uses a separate digits-only crop for the value. It also uses the label to locate gold as the bottom bar moves. On ultrawide captures, it locates gold horizontally from the viewport center and reads the original pixels through a white-text mask to separate the digits from the coin. For HP it searches the viewport’s right edge for the gold rim around the local player’s portrait and runs OCR on the badge beside that portrait. On supported unmarked layouts, pixel geometry can locate the unique larger badge. An ambiguous row leaves HP unread. Gold, HP, and level use a digits-only whitelist. Stage uses digits and a hyphen. The reader validates each format again before frame agreement. TFTSense's patch 18.7 release documents a real bottom-bar shift and a screen-based fix for gold and level. [Windows Graphics Capture](https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/screen-capture) · [TFTSense release notes](https://senseos.gg/apps/tft/releases/)

The reader applies field-specific format and geometry checks, requires the stage and level anchors, and accepts OCR scores of at least 0.72. New values require two successive matching observations on the same layout. After a single unreadable frame, a matching read within 2.5 seconds can restore an already confirmed value. The status still marks the value stale during the miss. Confidence is the lower of the two engine scores. The reader gives a known layout a second look after an isolated miss before probing alternatives. An observation expires after 2.5 seconds based on the Windows frame timestamp and the monotonic clock. The pipe reader receives frames while OCR is running, keeping the newest pending frame.

## Loopback contract

The server listens on `127.0.0.1:8765`. `GET /` renders the status page and `GET /state` returns JSON with `Cache-Control: no-store`. Loopback Host validation and same-origin enforcement protect both. `POST /comp` accepts `{ "id": "<live guide id>" }` or `{ "id": null }` from the local page and keeps the choice in memory for the capture session.

| Field | Meaning |
| --- | --- |
| `status` | `idle`, `live`, or `stale`. Live means at least one field is current. |
| `updatedAt` | UTC capture time of the last published HUD sample, or `null`. |
| `game` | `gold`, `hp`, `level`, and `stage`. Unconfirmed fields in a partial live sample are `null`. |
| `game.stageEstimate` | Compatibility alias of the displayed `stage`. |
| `game.xp`, `game.gameTimeSeconds`, `game.players` | Reserved Slice 1 fields. They are `null`, `null`, and `[]` in this slice. |
| `capture` | `picking`, `capturing`, `declined`, `ended`, `error`, `unsupported`, or `fixture`. |
| `source` | `screen-capture` or explicit developer `fixture` playback. |
| `ageMs` | Age of the last published sample, or `null`. |
| `fields.<name>` | OCR `confidence` from 0 to 1, `fresh`, and the field’s `observedAt` timestamp when fresh. `lastKnown` is the last confirmed `{value, observedAt}` for that field or `null` if none was confirmed. |
| `augment` | Live data status, verified patch, current offer stage, selected comp, comp options, and one row per visible offer slot. Each readable row carries a name, S/A/B/X fit tier, action, named comp fits, and explanation. |

Treat a value as current only when `status` is `live` and that field’s `fresh` is true. As in Slice 1, a stale snapshot retains the last published game object for inspection. The status page labels last-confirmed values **Stale** while the HUD is hidden, including during carousel. Each field retains its last confirmed timestamp until a new reading is confirmed.

`GET /diagnostics` includes frame receipt and analysis counts, the last skip reason, the last attempted viewport, source-frame HUD crop rectangles, and raw HUD OCR words with their confidence. The diagnostics keep only the latest attempt in memory. Frame pixels and OCR stay on the machine.

## Slice 3 augment recommendations

TFT Carousel is the manual-entry web product in `Ejgood21/gaming-hub`. Smart TFT Companion is the standalone Windows product. Its Python scoring ports the observable parts of Carousel’s `augment-advisor.js` and `augment-fit.js`. The apps keep separate UIs, state, repos, and runtime data access. The Windows feed has no CORS grant for the web app. [v1 augment chooser](https://github.com/Ejgood21/gaming-hub/blob/main/apps/tft/src/augment-advisor.js) · [v1 fit rules](https://github.com/Ejgood21/gaming-hub/blob/main/apps/tft/src/augment-fit.js)

The app preloads and refreshes current data on a background thread. Its outbound requests are read-only HTTPS to `tftacademy.com` and `api-hc.metatft.com`, with redirects refused. Academy supplies the current patch, that set’s public comp guides, and its augment catalog. MetaTFT’s current ranked overall and item endpoints verify the set and patch using a representative champion from the guide list. Only the verification metadata is retained from MetaTFT. A successful refresh is held in memory for up to five minutes and refreshed every two minutes. A failed refresh clears it immediately. The page shows recommendations as unavailable until both sources verify again. The optional bundled BunnyMuffins opener routes apply only to their matching set and patch at 2-1. Missing or mismatched opener rules are silently skipped.

At 2-1, 3-2, and 4-2, the OCR reader looks for the choice heading, then for aligned names in the three card columns. It uses the current stage or its recent verified reading while the choice heading remains visible. Name matching requires an eligible Academy effect. It tolerates punctuation and spacing differences and a limited set of characteristic OCR substitutions when they resolve uniquely. Conflicting variants or unread titles leave the slot unread. A new readable frame replaces the offers immediately and removing the heading clears them. If the capture stalls, the offer observations expire in 2.5 seconds.

Academy’s featured and listed fits lead with the v1 scores of 18 and 14. The v1 leveling and reroll rules add evidence for the appropriate comp styles. The player’s confirmed gold adds weight to immediate economy when short of gold, level adds weight to XP when behind the round target, and HP and round favor immediate combat and penalize delayed payoff when health is low. Unread or stale HUD fields contribute no weight. Future unit and item rules can be added alongside those contextual checks when the capture can supply their inputs. The selected comp controls the score. In Any comp mode the chooser looks for Academy or contextual support across live comps. The row lists actual Academy comp tiers next to the names. Its S/A/B/X fit tier means featured, listed, contextual, or limited evidence. A weak offer can suggest a reroll when there is an unseen Academy match in the same round and rarity. The player handles the choice and reroll in game.

## Fixture benchmark

The checked-in HUD fixtures cover 720p through 4K, display scale profiles, shifted and occluded HUDs, and expected abstentions. Synthetic offer fixtures at 1920×1080 and 3440×1440 verify header detection, three titles, and unread slots. Catalog fixtures verify patch agreement, name matching, scoring, unavailable data, and loopback isolation. Both CI platforms run the fixture suite. The packaged Windows smoke test verifies the status page, feed, and diagnostics. The README describes the ranked Windows acceptance test.

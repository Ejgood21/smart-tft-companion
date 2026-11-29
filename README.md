# Smart TFT Companion

Smart TFT Companion runs on the same Windows PC as Teamfight Tactics. While you play, it reads gold, health, level, XP, game time, and lobby health and levels from Riot's local game client. It estimates the current stage and round from the clock. The browser status page shows which values the client has supplied.

The app makes those values available on your PC for TFT Carousel, the web companion in `Ejgood21/gaming-hub`. Connecting TFT Carousel to the feed is planned for a later slice. Smart TFT Companion needs no separate account, API key, paid service, or Overwolf. It reads Riot's local HTTP API without accessing game memory, modifying the game process, or changing Vanguard. Augments, the shop, board, bench, and items are outside this feed.

## Run on Windows

1. Download the **Smart TFT Companion Windows x64** artifact from a successful **Windows executable** workflow run and unzip it.
2. Double-click `smart-tft-companion.exe`. It opens the status page in your default browser. The executable includes its runtime, so you can run it without installing Python.
3. Start a TFT game and keep the companion window open. Close that window or press Ctrl+C to stop.

The [status page](http://127.0.0.1:8765/) refreshes automatically. It waits when no TFT game has been seen and marks values as stale when the game ends or the client stops responding. The [JSON feed](http://127.0.0.1:8765/state) offers the same state for software. The other site allowed to read it from a browser is the GitHub Pages origin for TFT Carousel.

## Develop and verify

Use Python 3.12 or later. Running and testing from source requires only the standard library.

```sh
python -m companion
python -m unittest discover -s tests -v
```

To build the x64 executable, run these commands with x64 Python on Windows. The **Windows executable** workflow runs the same build, starts the executable, and checks both local endpoints.

```powershell
py -3.13 -m pip install -r requirements-build.txt
py -3.13 -m PyInstaller --noconfirm --onefile --name smart-tft-companion --add-data "companion/status.html:companion" companion/__main__.py
```

The executable is written to `dist/smart-tft-companion.exe`.

On a development machine with OpenSSL and nothing listening on port 2999, start the included HTTPS stub in one terminal and run `python -m companion` in another. Use a temporary directory for the certificate and key.

```sh
stub_dir=$(mktemp -d)
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=localhost \
  -keyout "$stub_dir/key.pem" -out "$stub_dir/cert.pem"
python tests/riot_stub.py "$stub_dir/cert.pem" "$stub_dir/key.pem"
```

Open the status page or fetch `/state` to see the stub's values. Stop the stub to check that the feed becomes stale.

See the [architecture and feed contract](docs/architecture.md).

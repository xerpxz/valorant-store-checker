# Valorant Store Checker

A desktop viewer for your Riot accounts' **daily store**, **bundles**, **Night Market** and **balance** (VP, RP, KC), with skin art and prices.

## How to use

1. Download `ValorantStoreChecker.exe` from the [latest release](https://github.com/xerpxz/valorant-store-checker-releases/releases/latest).
2. Open the `.exe`. The app window opens.
3. Click **+ CONNECT ACCOUNT**.
4. Click **SIGN IN WITH RIOT** (login inside the app) or **OPEN LOGIN IN BROWSER** (login in your browser, then copy the final URL and paste it in the TOKEN tab).

Your Riot password **never goes through the app**: the login happens on Riot's official site.

## About accounts and sessions

- The **account list** and the last saved store are kept in `%APPDATA%\ValorantStoreChecker\accounts.json`.
- **Session tokens** live only in the app's memory. After closing and reopening, an account shows as **expired**: click **RECONNECT**.
- Riot tokens last about 1 hour.

## Automatic updates

When a newer release exists, an **UPDATE TO vX.Y.Z** button appears in the sidebar. Clicking it downloads the new `.exe`, swaps the file and reopens the app. Your saved accounts are kept.

No GitHub account or GitHub CLI is needed: updates are downloaded from the public releases repository.

Updates only work when running the `.exe` (not `launcher.py` directly).

## For developers

Structure:
- `launcher.py`: local server (127.0.0.1) that bridges to the Riot API, handles login and updates, and opens the UI with `pywebview`.
- `index.html`: the whole UI (no build step, no framework).

Run in development:

```bash
pip install pywebview pyinstaller
python launcher.py
```

Build the exe:

```bash
python -m PyInstaller --noconfirm --onefile --windowed --name ValorantStoreChecker --add-data "index.html;." launcher.py
```

Publishing a new version: see [CLAUDE.md](CLAUDE.md).

## License

MIT. See [LICENSE](LICENSE).

## Disclaimer

Unofficial project, not affiliated with Riot Games. It uses Riot's internal endpoints, which can change at any time. Use at your own risk.

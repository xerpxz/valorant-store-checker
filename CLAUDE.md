# Instructions for Claude in this repository

This is **Valorant Store Checker**: `launcher.py` (Python, local server + pywebview + Riot API bridge) and `index.html` (single UI file, no build step).

Write all code, comments, UI text, docs and commit messages in **English**.

## Rules that must not break

1. **Never ask for, receive, store or log the Riot password.** Login happens on Riot's official site. The app only receives the final URL with the token. Do not add a username/password tab.
2. **Never put tokens, cookies (ssid) or URLs containing `access_token` in a file, commit, log or message.** `login.log` (if present) only records host, path and parameter names.
3. **Do not commit the `.exe` or the `dist*/` / `build/` folders** (they are in `.gitignore`). Executables go out as release assets.
4. **The source repo (`valorant-store-checker`) is public under the MIT license, with no extra collaborators.** Do not add collaborators or change visibility. The `valorant-store-checker-releases` repo holds only release `.exe` files, never source code.
5. **Account data lives in `%APPDATA%\ValorantStoreChecker\accounts.json`.** Format changes must still read older files.

## How the app works

- `launcher.py` starts a server on `127.0.0.1` (random port). Routes: `/api/connect` (takes the final URL and creates a session), `/api/store` (store), `/api/wallet` (balance).
- Sessions (tokens) live **only in memory**. After a restart the account shows as expired and the user reconnects.
- Store: `pd.<shard>.a.pvp.net/store/v3/storefront/<puuid>` via **POST** with an empty body. Balance: `/store/v1/wallet/<puuid>` (GET).
- The `br` and `latam` shards map to `na` (that's what Riot uses for these hosts).
- Riot requests need a `User-Agent` header (without it you get 403).
- Skin, bundle, tier and weapon catalogs come from `valorant-api.com`.

## Automatic updates

- `APP_VERSION` in `launcher.py` must match the release tag. E.g. `APP_VERSION = "1.0.1"` ↔ tag `v1.0.1`.
- The app checks `https://api.github.com/repos/xerpxz/valorant-store-checker-releases/releases/latest` (public, no token) and looks for an asset named exactly `ValorantStoreChecker.exe`.
- To publish a new version:
  1. Bump `APP_VERSION` in `launcher.py`.
  2. Build: `python -m PyInstaller --noconfirm --onefile --windowed --name ValorantStoreChecker --add-data "index.html;." launcher.py`
  3. Commit and push the source to this repo.
  4. Create the release in the **public releases repo** with the asset named exactly `ValorantStoreChecker.exe`:
     `gh release create vX.Y.Z dist/ValorantStoreChecker.exe --repo xerpxz/valorant-store-checker-releases --title "vX.Y.Z" --notes "..."`
- Updates replace the exe with `os.replace` (the old one is kept as `.old` and removed on next start). They only work when running the `.exe`.

## Changing the UI (`index.html`)

- Everything is rendered by `render()`, which replaces the contents of `#app`. Don't keep references to elements across renders.
- Events use delegation with `data-act` / `data-id` on `#app`. When adding an action, add a `case` to the `switch`.
- **Watch the catalog:** `cat` loads asynchronously. Functions such as `item()` and `parseStore()` must tolerate `cat == null` (they use `?.`).
- Skin images use `width:100%;height:100%;object-fit:contain` inside a fixed-height box. Don't use `max-height:100%` (it breaks sizing).
- Before handing off, check syntax: `node -e "const h=require('fs').readFileSync('index.html','utf8');new Function(h.split('<script>')[1].split('</script>')[0])"`.
- Test in the browser with sample data in `localStorage` (key `accounts2`) before building the exe. The real Riot login can only be confirmed by the user.

## Before saying something works

- JS and Python syntax (`py_compile`).
- For layout changes, open the page in the browser and look at it, not only check syntax.
- Real login and store can only be confirmed by the user. Say so explicitly.

## Open items

- Night Market and bundles: field names (`BonusStore`, `DiscountCosts`, `TotalBaseCost`, `BasePrice`) are not yet confirmed against a real store.
- Riot endpoints are internal and undocumented. If something breaks (403, 404, 405), the error names the step (entitlements, userinfo, region, store, balance).

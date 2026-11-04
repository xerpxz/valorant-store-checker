"""Valorant Store Checker: local server (127.0.0.1) that opens the UI and bridges to the Riot API.

Login: the user signs in on Riot's official site and the final URL is handed to this app.
No password ever goes through this program. Tokens stay only in this process's memory.
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import urllib.parse
import urllib.request
import webbrowser
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

VERSION_API = "https://valorant-api.com/v1/version"
CLIENT_PLATFORM = base64.b64encode(json.dumps({
    "platformType": "PC", "platformOS": "Windows",
    "platformOSVersion": "10.0.19042.1.256.64bit", "platformChipset": "Unknown",
}).encode()).decode()

SESSIONS = {}   # id -> {"name", "access", "id_token", "ent", "puuid", "affinity", "expires"}
LOCK = threading.Lock()


def base_dir():
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def http_json(url, headers=None, body=None, method=None):
    # Python urllib without a User-Agent gets blocked (403) by Riot's servers
    h = {"User-Agent": "RiotClient/Windows", **(headers or {})}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


def connect(url_final, name):
    """Takes the final Riot login URL (with #access_token) and creates a session."""
    frag = urllib.parse.parse_qs(urllib.parse.urlparse(url_final).fragment)
    access = frag.get("access_token", [None])[0]
    id_token = frag.get("id_token", [None])[0]
    expires_in = int(frag.get("expires_in", ["3600"])[0])
    if not access or not id_token:
        raise ValueError("URL has no access_token/id_token. Paste the full URL after signing in.")
    auth = {"Authorization": f"Bearer {access}"}
    try:
        ent = http_json("https://entitlements.auth.riotgames.com/api/token/v1", auth, body={}, method="POST")
    except Exception as e:
        raise RuntimeError(f"entitlements step: {e}")
    try:
        user = http_json("https://auth.riotgames.com/userinfo", auth)
    except Exception as e:
        raise RuntimeError(f"userinfo step: {e}")
    try:
        geo = http_json("https://riot-geo.pas.si.riotgames.com/pas/v1/product/valorant", auth,
                        body={"id_token": id_token}, method="PUT")
    except Exception as e:
        raise RuntimeError(f"region step: {e}")
    # PAS returns {"affinities": {"live": "na"}, ...}; "affinity" is a fallback
    affinity = (geo.get("affinities") or {}).get("live") or geo.get("affinity")
    if not affinity:
        raise RuntimeError(f"region step: response has no affinity: {list(geo.keys())}")
    # br and latam use the "na" shard on pd.*.a.pvp.net hosts (there is no pd.br)
    region = affinity.upper()  # what the UI shows (BR, NA, EU...)
    affinity = {"br": "na", "latam": "na"}.get(affinity, affinity)
    acct = user.get("acct") or {}
    game_name = acct.get("game_name") or name or "Conta"
    tag = acct.get("tag_line") or ""
    sid = uuid.uuid4().hex[:12]
    with LOCK:
        SESSIONS[sid] = {
            "name": game_name, "tag": tag, "region": region, "access": access, "id_token": id_token,
            "ent": ent["entitlements_token"], "puuid": user["sub"], "affinity": affinity,
            "expires": time.time() + expires_in - 60,
        }
    return {"id": sid, "name": game_name, "tag": tag, "region": region}


def storefront(sid):
    with LOCK:
        s = SESSIONS.get(sid)
    if not s:
        raise KeyError("Account not connected in this run. Connect it again.")
    if time.time() > s["expires"]:
        with LOCK:
            SESSIONS.pop(sid, None)
        raise PermissionError("Login expired. Connect the account again.")
    version = http_json(VERSION_API)["data"]["riotClientVersion"]
    headers = {
        "Authorization": f"Bearer {s['access']}",
        "X-Riot-Entitlements-JWT": s["ent"],
        "X-Riot-ClientPlatform": CLIENT_PLATFORM,
        "X-Riot-ClientVersion": version,
    }
    # v3 answers on the "na" shard (v2 returned 404); the earlier 404 was pd.br, which doesn't exist
    url = f"https://pd.{s['affinity']}.a.pvp.net/store/v3/storefront/{s['puuid']}"
    try:
        # storefront v3 returns 405 to GET: it's POST with an empty body
        return http_json(url, headers, body={}, method="POST")
    except Exception as e:
        raise RuntimeError(f"store step (pd.{s['affinity']}): {e}")


def wallet(sid):
    """Account balance (VP, RP, KC...): {currencyUuid: amount}."""
    with LOCK:
        s = SESSIONS.get(sid)
    if not s or time.time() > s["expires"]:
        raise KeyError("Account not connected or login expired.")
    headers = {
        "Authorization": f"Bearer {s['access']}",
        "X-Riot-Entitlements-JWT": s["ent"],
        "X-Riot-ClientPlatform": CLIENT_PLATFORM,
        "X-Riot-ClientVersion": http_json(VERSION_API)["data"]["riotClientVersion"],
    }
    url = f"https://pd.{s['affinity']}.a.pvp.net/store/v1/wallet/{s['puuid']}"
    return http_json(url, headers).get("Balances", {})


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/api/wallet":
            sid = urllib.parse.parse_qs(query).get("id", [""])[0]
            try:
                return self._send(200, wallet(sid))
            except Exception as e:
                return self._send(502, {"error": f"Failed to fetch balance: {e}"})
        if path == "/api/store":
            sid = urllib.parse.parse_qs(query).get("id", [""])[0]
            try:
                return self._send(200, storefront(sid))
            except KeyError as e:
                return self._send(404, {"error": str(e)})
            except PermissionError as e:
                return self._send(401, {"error": str(e)})
            except Exception as e:
                return self._send(502, {"error": f"Failed to fetch store: {e}"})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/connect":
            return self._send(404, {"error": "not found"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            data = json.loads(self.rfile.read(size) or b"{}")
            return self._send(200, connect(data.get("url", ""), data.get("name", "")))
        except Exception as e:
            return self._send(400, {"error": str(e)})


AUTH_URL = "https://auth.riotgames.com/authorize?" + urllib.parse.urlencode({
    "client_id": "play-valorant-web-prod", "redirect_uri": "https://playvalorant.com/opt_in",
    "response_type": "token id_token", "scope": "account openid", "nonce": "1",
})


def log(msg):
    """Diagnostics in login.log next to the exe. Never writes tokens."""
    try:
        d = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else base_dir()
        with open(os.path.join(d, "login.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def describe(url):
    p = urllib.parse.urlparse(url)
    frag = urllib.parse.parse_qs(p.fragment)
    query = urllib.parse.parse_qs(p.query)
    return f"{p.scheme}://{p.netloc}{p.path} query={sorted(query)} fragment={sorted(frag)}"


APP_VERSION = "1.0.1"
RELEASES_REPO = "xerpxz/valorant-store-checker-releases"  # public: only the .exe files, no code


def data_dir():
    """Fixed accounts folder (outside the exe, so it survives updates)."""
    d = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "ValorantStoreChecker")
    os.makedirs(d, exist_ok=True)
    return d


def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ValorantStoreChecker"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def latest_release():
    """Latest public release: (tag, ValorantStoreChecker.exe url). No token needed."""
    data = json.loads(http_get(f"https://api.github.com/repos/{RELEASES_REPO}/releases/latest"))
    asset = next(a for a in data["assets"] if a["name"] == "ValorantStoreChecker.exe")
    return data["tag_name"], asset["browser_download_url"]


def is_newer(tag, current):
    t = [int(x) for x in re.findall(r"\d+", tag)]
    c = [int(x) for x in re.findall(r"\d+", current)]
    return t > c


class Api:
    """Exposed to the UI via pywebview.api."""

    def load_accounts(self):
        try:
            with open(os.path.join(data_dir(), "accounts.json"), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return "[]"

    def save_accounts(self, text):
        path = os.path.join(data_dir(), "accounts.json")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(path + ".tmp", path)
        return True

    def check_update(self):
        if not getattr(sys, "frozen", False):
            return {"available": False}
        try:
            tag, _ = latest_release()
        except Exception:
            return {"available": False}
        return {"available": is_newer(tag, APP_VERSION), "version": tag}

    def apply_update(self):
        """Downloads the latest release exe, swaps the file and reopens the app."""
        if not getattr(sys, "frozen", False):
            return {"error": "updates only work from the .exe"}
        tag, url = latest_release()
        new_file = os.path.join(tempfile.mkdtemp(), "ValorantStoreChecker.exe")
        with open(new_file, "wb") as f:
            f.write(http_get(url))
        exe = sys.executable
        staged = exe + ".new"
        shutil.move(new_file, staged)
        os.replace(exe, exe + ".old")  # the running exe can be renamed on Windows
        os.replace(staged, exe)
        subprocess.Popen([exe], creationflags=0x00000008)  # new process, detached from this one
        threading.Timer(1.0, lambda: os._exit(0)).start()
        return {"ok": True, "version": tag}

    def open_login(self):
        webbrowser.open(AUTH_URL)
        return True

    def login_riot(self, name):
        """Opens Riot's login/consent screen in an app window and closes it as soon as the token arrives,
        before the redirect page (playvalorant.com) shows up."""
        import webview
        win = webview.create_window("Entrar com Riot", AUTH_URL, width=480, height=720)
        last = None
        try:
            deadline = time.time() + 300
            while time.time() < deadline:
                try:
                    cur = win.get_current_url() or ""
                except Exception:
                    return {"error": "login window closed before finishing"}
                shape = describe(cur)  # only host/path/parameter names, never values
                if shape != last:
                    log(shape)
                    last = shape
                q = urllib.parse.parse_qs(urllib.parse.urlparse(cur).query)
                if q.get("error"):
                    return {"error": f"Riot refused the login: {q['error'][0]}"}
                if "access_token=" in cur:
                    try:
                        return connect(cur, name)
                    except Exception as e:
                        return {"error": str(e)}
                time.sleep(0.2)
            return {"error": "login timed out"}
        finally:
            try:
                win.destroy()
            except Exception:
                pass


def main():
    # remove the old exe left by the last update
    if getattr(sys, "frozen", False):
        try:
            os.remove(sys.executable + ".old")
        except OSError:
            pass
    handler = partial(Handler, directory=base_dir())
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    url = f"http://127.0.0.1:{server.server_address[1]}/index.html"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        import webview
    except ImportError:  # pywebview ausente: cai no navegador
        webview = None
    if webview is None:
        # no pywebview: opens in the browser, with manual login (copy the URL)
        print(f"Valorant Store Checker running at {url}")
        webbrowser.open(url)
        threading.Event().wait()
    else:
        webview.create_window("Valorant Store Checker", url, js_api=Api(), width=1200, height=860)
        webview.start()
    server.shutdown()


if __name__ == "__main__":
    main()

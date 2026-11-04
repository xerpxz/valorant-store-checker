"""Valorant Store Checker: servidor local (127.0.0.1) que abre a interface e faz a ponte com a API da Riot.

Login: o usuário entra no site oficial da Riot no navegador e cola a URL final aqui.
Nenhuma senha passa por este programa. Os tokens ficam só na memória deste processo.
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
    # Python-urllib sem User-Agent é bloqueado (403) pelos servidores da Riot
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
    """Recebe a URL final do login da Riot (com #access_token) e cria uma sessão."""
    frag = urllib.parse.parse_qs(urllib.parse.urlparse(url_final).fragment)
    access = frag.get("access_token", [None])[0]
    id_token = frag.get("id_token", [None])[0]
    expires_in = int(frag.get("expires_in", ["3600"])[0])
    if not access or not id_token:
        raise ValueError("URL não tem access_token/id_token. Cole a URL inteira após o login.")
    auth = {"Authorization": f"Bearer {access}"}
    try:
        ent = http_json("https://entitlements.auth.riotgames.com/api/token/v1", auth, body={}, method="POST")
    except Exception as e:
        raise RuntimeError(f"etapa entitlements: {e}")
    try:
        user = http_json("https://auth.riotgames.com/userinfo", auth)
    except Exception as e:
        raise RuntimeError(f"etapa userinfo: {e}")
    try:
        geo = http_json("https://riot-geo.pas.si.riotgames.com/pas/v1/product/valorant", auth,
                        body={"id_token": id_token}, method="PUT")
    except Exception as e:
        raise RuntimeError(f"etapa região: {e}")
    # a PAS devolve {"affinities": {"live": "na"}, ...}; "affinity" fica como reserva
    affinity = (geo.get("affinities") or {}).get("live") or geo.get("affinity")
    if not affinity:
        raise RuntimeError(f"etapa região: resposta sem affinity: {list(geo.keys())}")
    # br e latam usam o shard "na" nos hosts pd.*.a.pvp.net (não existe pd.br)
    region = affinity.upper()  # o que aparece na interface (BR, NA, EU...)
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
        raise KeyError("Conta não conectada nesta execução. Conecte de novo.")
    if time.time() > s["expires"]:
        with LOCK:
            SESSIONS.pop(sid, None)
        raise PermissionError("Login expirou. Conecte a conta de novo.")
    version = http_json(VERSION_API)["data"]["riotClientVersion"]
    headers = {
        "Authorization": f"Bearer {s['access']}",
        "X-Riot-Entitlements-JWT": s["ent"],
        "X-Riot-ClientPlatform": CLIENT_PLATFORM,
        "X-Riot-ClientVersion": version,
    }
    # v3 responde no shard "na" (a v2 deu 404); o 404 anterior era o pd.br que não existe
    url = f"https://pd.{s['affinity']}.a.pvp.net/store/v3/storefront/{s['puuid']}"
    try:
        # a v3 da storefront responde 405 a GET: é POST com corpo vazio
        return http_json(url, headers, body={}, method="POST")
    except Exception as e:
        raise RuntimeError(f"etapa loja (pd.{s['affinity']}): {e}")


def wallet(sid):
    """Saldo (VP, RP, KC...) da conta: {currencyUuid: quantidade}."""
    with LOCK:
        s = SESSIONS.get(sid)
    if not s or time.time() > s["expires"]:
        raise KeyError("Conta não conectada ou login expirou.")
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
                return self._send(502, {"error": f"Falha ao buscar saldo: {e}"})
        if path == "/api/store":
            sid = urllib.parse.parse_qs(query).get("id", [""])[0]
            try:
                return self._send(200, storefront(sid))
            except KeyError as e:
                return self._send(404, {"error": str(e)})
            except PermissionError as e:
                return self._send(401, {"error": str(e)})
            except Exception as e:
                return self._send(502, {"error": f"Falha ao buscar loja: {e}"})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/connect":
            return self._send(404, {"error": "não encontrado"})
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
    """Diagnóstico em login.log, ao lado do exe. Nunca grava tokens."""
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


APP_VERSION = "1.0.0"
REPO = "xerpxz/valorant-store-checker"


def data_dir():
    """Pasta fixa das contas (fora do exe, então sobrevive às atualizações)."""
    d = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "ValorantStoreChecker")
    os.makedirs(d, exist_ok=True)
    return d


def gh(*args):
    """Roda o GitHub CLI já logado nesta máquina. O repo é privado: não há token no código."""
    exe = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"
    if not os.path.exists(exe):
        raise RuntimeError("GitHub CLI (gh) não encontrado")
    r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=120,
                       creationflags=0x08000000)  # sem janela de console
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "falha no gh")
    return r.stdout


def latest_tag():
    return json.loads(gh("release", "view", "--repo", REPO, "--json", "tagName"))["tagName"]


def is_newer(tag, current):
    t = [int(x) for x in re.findall(r"\d+", tag)]
    c = [int(x) for x in re.findall(r"\d+", current)]
    return t > c


class Api:
    """Exposto para a interface via pywebview.api."""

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
            tag = latest_tag()
        except Exception:
            return {"available": False}
        return {"available": is_newer(tag, APP_VERSION), "version": tag}

    def apply_update(self):
        """Baixa o exe da última release, troca o arquivo e reabre o app."""
        if not getattr(sys, "frozen", False):
            return {"error": "atualização só funciona no .exe"}
        tag = latest_tag()
        tmp = tempfile.mkdtemp()
        gh("release", "download", tag, "--repo", REPO, "--pattern", "ValorantStoreChecker.exe",
           "--dir", tmp, "--clobber")
        exe = sys.executable
        staged = exe + ".new"
        shutil.move(os.path.join(tmp, "ValorantStoreChecker.exe"), staged)
        os.replace(exe, exe + ".old")  # o exe em uso pode ser renomeado no Windows
        os.replace(staged, exe)
        subprocess.Popen([exe], creationflags=0x00000008)  # processo novo, solto deste
        threading.Timer(1.0, lambda: os._exit(0)).start()
        return {"ok": True, "version": tag}

    def open_login(self):
        webbrowser.open(AUTH_URL)
        return True

    def login_riot(self, name):
        """Abre a tela de login/permissão da Riot numa janela do app e fecha assim que o token chega,
        antes da página de redirect (playvalorant.com) aparecer."""
        import webview
        win = webview.create_window("Entrar com Riot", AUTH_URL, width=480, height=720)
        last = None
        try:
            deadline = time.time() + 300
            while time.time() < deadline:
                try:
                    cur = win.get_current_url() or ""
                except Exception:
                    return {"error": "janela de login fechada antes de terminar"}
                shape = describe(cur)  # só host/caminho/nomes de parâmetros, sem valores
                if shape != last:
                    log(shape)
                    last = shape
                q = urllib.parse.parse_qs(urllib.parse.urlparse(cur).query)
                if q.get("error"):
                    return {"error": f"Riot recusou o login: {q['error'][0]}"}
                if "access_token=" in cur:
                    try:
                        return connect(cur, name)
                    except Exception as e:
                        return {"error": str(e)}
                time.sleep(0.2)
            return {"error": "tempo esgotado no login"}
        finally:
            try:
                win.destroy()
            except Exception:
                pass


def main():
    # limpa o exe antigo deixado pela última atualização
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
        # sem pywebview: abre no navegador, com o login manual (copiar a URL)
        print(f"Valorant Store Checker rodando em {url}")
        webbrowser.open(url)
        threading.Event().wait()
    else:
        webview.create_window("Valorant Store Checker", url, js_api=Api(), width=1200, height=860)
        webview.start()
    server.shutdown()


if __name__ == "__main__":
    main()

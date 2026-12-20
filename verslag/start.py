"""Rozengracht Verslag - van gesproken behandeling naar SOEP-concept, volledig op deze pc.

Gebruikt alleen de standaardbibliotheek van Python (ondertekend), zodat Smart App
Control niets blokkeert. De spraakherkenning (Whisper) draait in het Edge-venster zelf,
met bestanden uit deze map en het model uit %APPDATA%\\RozengrachtVerslag\\model.

Wat er NIET gebeurt: geluid en tekst worden nergens opgeslagen en nergens naartoe gestuurd.
De pagina mag alleen met dit programma op deze pc praten (Content-Security-Policy). De enige
internetverbinding van dit programma is het eenmalig downloaden van het spraakmodel.
"""
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HIER = os.path.dirname(os.path.abspath(__file__))
MAP = os.path.join(os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config"),
                   "RozengrachtVerslag")
MODEL_MAP = os.environ.get("RV_MODEL_MAP") or os.path.join(MAP, "model")
SLOT = os.path.join(MAP, "slot.json")

MODEL_NAAM = "whisper-small"          # map onder MODEL_MAP en naam voor de browser
HF_REPO = os.environ.get("RV_HF_REPO", "Xenova/whisper-small")
HF_BASE = os.environ.get("RV_HF_BASE", "https://huggingface.co")
ONNX_NODIG = ("onnx/encoder_model_quantized.onnx", "onnx/decoder_model_merged_quantized.onnx")
KLAAR = "klaar.json"
VASTE_POORTEN = range(47831, 47841)   # vaste poort: Edge onthoudt dan de microfoon-toestemming

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".wasm": "application/wasm", ".woff2": "font/woff2", ".png": "image/png",
         ".ico": "image/x-icon", ".json": "application/json; charset=utf-8",
         ".onnx": "application/octet-stream", ".txt": "text/plain; charset=utf-8"}

CSP = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval' blob:; worker-src 'self' blob:; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self' blob: data:; media-src 'self' blob:; base-uri 'none'; form-action 'none'; "
       "frame-ancestors 'none'")


def _lees_versie():
    try:
        with open(os.path.join(os.path.dirname(HIER), "VERSIE"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "0.0.0"


VERSIE = _lees_versie()


# ---------- model ----------
def model_status():
    """Is het model compleet? (marker staat er en alle genoemde bestanden bestaan)"""
    try:
        with open(os.path.join(MODEL_MAP, MODEL_NAAM, KLAAR), encoding="utf-8") as f:
            lijst = json.load(f)["bestanden"]
        return all(os.path.exists(os.path.join(MODEL_MAP, MODEL_NAAM, *b.split("/"))) for b in lijst)
    except (OSError, ValueError, KeyError):
        return False


class Download:
    """Haalt het spraakmodel eenmalig op. Er gaat niets van de gebruiker mee, alleen openbare bestanden."""

    def __init__(self):
        self.lock = threading.Lock()
        self.staat = "stil"      # stil | bezig | klaar | fout
        self.fout = ""
        self.gedaan = 0
        self.totaal = 0
        self.bestand = ""

    def info(self):
        with self.lock:
            return {"staat": self.staat, "fout": self.fout, "gedaan": self.gedaan,
                    "totaal": self.totaal, "bestand": self.bestand}

    def start(self):
        with self.lock:
            if self.staat == "bezig":
                return
            self.staat, self.fout, self.gedaan, self.totaal, self.bestand = "bezig", "", 0, 0, ""
        threading.Thread(target=self._werk, daemon=True).start()

    def _open(self, url):
        req = urllib.request.Request(url, headers={"User-Agent": "RozengrachtVerslag"})
        return urllib.request.urlopen(req, timeout=60)

    def _werk(self):
        try:
            with self._open(f"{HF_BASE}/api/models/{HF_REPO}") as r:
                bestanden = [s["rfilename"] for s in json.load(r).get("siblings", [])]
            nodig = [b for b in bestanden if "/" not in b and b.endswith((".json", ".txt"))]
            nodig += [b for b in ONNX_NODIG if b in bestanden]
            if len([b for b in nodig if b.startswith("onnx/")]) != len(ONNX_NODIG):
                raise RuntimeError("De modelbestanden zijn niet gevonden bij de bron.")
            doel_map = os.path.join(MODEL_MAP, MODEL_NAAM)
            lijst = []
            for b in nodig:
                url = f"{HF_BASE}/{HF_REPO}/resolve/main/{urllib.parse.quote(b)}"
                pad = os.path.join(doel_map, *b.split("/"))
                os.makedirs(os.path.dirname(pad), exist_ok=True)
                with self.lock:
                    self.bestand = b
                with self._open(url) as r:
                    lengte = int(r.headers.get("Content-Length") or 0)
                    with self.lock:
                        self.totaal += lengte
                    ontvangen = 0
                    with open(pad + ".part", "wb") as f:
                        while True:
                            blok = r.read(1 << 20)
                            if not blok:
                                break
                            f.write(blok)
                            ontvangen += len(blok)
                            with self.lock:
                                self.gedaan += len(blok)
                if lengte and ontvangen != lengte:
                    raise RuntimeError(f"Download van {b} is niet compleet. Probeer het opnieuw.")
                os.replace(pad + ".part", pad)
                lijst.append(b)
            with open(os.path.join(doel_map, KLAAR), "w", encoding="utf-8") as f:
                json.dump({"bestanden": lijst, "bron": HF_REPO}, f)
            with self.lock:
                self.staat = "klaar"
        except Exception as e:
            traceback.print_exc()
            with self.lock:
                self.staat = "fout"
                self.fout = ("Downloaden mislukt. Controleer of er internet is en of een firewall huggingface.co "
                             f"en hf.co blokkeert, en probeer het opnieuw. ({e})")


# ---------- server ----------
class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, poort):
        super().__init__(("127.0.0.1", poort), Handler)
        self.token = secrets.token_urlsafe(24)
        self.download = Download()
        self.laatste_hartslag = time.time()
        self.heeft_hartslag = False
        self.stoppen = threading.Event()


class Handler(BaseHTTPRequestHandler):
    server_version = "RozengrachtVerslag"
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):  # niets loggen: ook geen paden
        pass

    # --- helpers ---
    def _kop(self, code, soort, lengte, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", soort)
        self.send_header("Content-Length", str(lengte))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def _json(self, data, code=200):
        b = json.dumps(data).encode()
        self._kop(code, TYPES[".json"], len(b))
        self.wfile.write(b)

    def _weiger(self, code=403):
        b = b"Geen toegang"
        self._kop(code, TYPES[".txt"], len(b))
        self.wfile.write(b)

    def _toegestaan(self):
        # Alleen dit adres (tegen DNS-rebinding) en alleen met het geheime token uit het cookie.
        host = self.headers.get("Host", "")
        if host != f"127.0.0.1:{self.server.server_address[1]}":
            return False
        cookie = self.headers.get("Cookie", "")
        return f"rv={self.server.token}" in [c.strip() for c in cookie.split(";")]

    def _bestand(self, map_, rel):
        pad = os.path.realpath(os.path.join(map_, *rel.split("/")))
        if not pad.startswith(os.path.realpath(map_) + os.sep) or not os.path.isfile(pad):
            return self._weiger(404)
        soort = TYPES.get(os.path.splitext(pad)[1].lower(), "application/octet-stream")
        with open(pad, "rb") as f:
            self._kop(200, soort, os.fstat(f.fileno()).st_size)
            while True:
                blok = f.read(1 << 20)
                if not blok:
                    break
                self.wfile.write(blok)

    # --- routes ---
    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        pad = urllib.parse.unquote(url.path)
        if pad in ("/", "/index.html"):
            t = urllib.parse.parse_qs(url.query).get("t", [""])[0]
            host_ok = self.headers.get("Host", "") == f"127.0.0.1:{self.server.server_address[1]}"
            if host_ok and secrets.compare_digest(t, self.server.token):
                with open(os.path.join(HIER, "ui", "index.html"), "rb") as f:
                    b = f.read()
                self._kop(200, TYPES[".html"], len(b),
                          {"Set-Cookie": f"rv={self.server.token}; Path=/; HttpOnly; SameSite=Strict"})
                self.wfile.write(b)
                return
            if self._toegestaan():
                with open(os.path.join(HIER, "ui", "index.html"), "rb") as f:
                    b = f.read()
                self._kop(200, TYPES[".html"], len(b))
                self.wfile.write(b)
                return
            return self._weiger()
        if not self._toegestaan():
            return self._weiger()
        if pad == "/api/status":
            return self._json({"versie": VERSIE, "model": model_status(), "download": self.server.download.info(),
                               "model_naam": MODEL_NAAM})
        if ".." in pad.split("/"):
            return self._weiger(404)
        if pad.startswith("/vendor/"):
            return self._bestand(os.path.join(HIER, "vendor"), pad[len("/vendor/"):])
        if pad.startswith("/model/"):
            return self._bestand(MODEL_MAP, pad[len("/model/"):])
        return self._bestand(os.path.join(HIER, "ui"), pad.lstrip("/"))

    def do_POST(self):
        if not self._toegestaan() or self.headers.get("X-RV") != "1":
            return self._weiger()
        lengte = int(self.headers.get("Content-Length") or 0)
        if lengte:
            self.rfile.read(min(lengte, 1 << 16))
        pad = urllib.parse.urlsplit(self.path).path
        if pad == "/api/hartslag":
            self.server.laatste_hartslag = time.time()
            self.server.heeft_hartslag = True
            return self._json({"ok": True})
        if pad == "/api/download":
            self.server.download.start()
            return self._json(self.server.download.info())
        if pad == "/api/stop":
            self._json({"ok": True})
            self.server.stoppen.set()
            return
        return self._weiger(404)


# ---------- venster en snelkoppeling ----------
def zoek_edge():
    for basis in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if basis:
            p = os.path.join(basis, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.exists(p):
                return p
    return None


def open_venster(url):
    if os.environ.get("RV_GEEN_VENSTER"):
        return
    edge = zoek_edge()
    if edge:
        subprocess.Popen([edge, f"--app={url}", "--user-data-dir=" + os.path.join(MAP, "edge"),
                          "--window-size=1280,860", "--no-first-run", "--no-default-browser-check",
                          "--disable-features=Translate,msEdgeSidebarV2"])
    else:
        webbrowser.open(url)


def al_actief():
    """Draait het programma al? Open dan alleen een nieuw venster."""
    try:
        with open(SLOT, encoding="utf-8") as f:
            d = json.load(f)
        req = urllib.request.Request(f"http://127.0.0.1:{d['poort']}/api/hartslag", data=b"[]", method="POST",
                                     headers={"Cookie": f"rv={d['token']}", "X-RV": "1"})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=2) as r:
            if r.status == 200:
                open_venster(d["url"])
                return True
    except Exception:
        pass
    return False


def _lnk_bytes(doel, argumenten, werkmap, icoon, naam):
    """Schrijft een Windows-snelkoppeling (.lnk) zonder PowerShell of COM (zoals Rozengracht Inbox)."""
    import struct
    flags = 0x02 | 0x04 | 0x10 | 0x20 | 0x40 | 0x80
    kop = struct.pack("<I16sIIQQQIiIHHII", 0x4C, bytes.fromhex("0114020000000000c000000000000046"),
                      flags, 0x20, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0)
    basis = doel.encode("mbcs" if os.name == "nt" else "latin-1", "replace") + b"\0"
    basis_u = doel.encode("utf-16-le") + b"\0\0"
    volume = struct.pack("<IIII", 16, 3, 0, 16) + b"\0"
    kop_li = 0x24
    vol_off = kop_li
    base_off = vol_off + len(volume)
    suffix_off = base_off + len(basis)
    base_u_off = suffix_off + 1
    suffix_u_off = base_u_off + len(basis_u)
    totaal = suffix_u_off + 2
    linkinfo = struct.pack("<IIIIIIIII", totaal, kop_li, 1, vol_off, base_off, 0, suffix_off,
                           base_u_off, suffix_u_off) + volume + basis + b"\0" + basis_u + b"\0\0"

    def tekst(t):
        return struct.pack("<H", len(t)) + t.encode("utf-16-le")
    return kop + linkinfo + tekst(naam) + tekst(werkmap) + tekst(argumenten) + tekst(icoon) + b"\0\0\0\0"


def bureaublad():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            return os.path.expandvars(winreg.QueryValueEx(k, "Desktop")[0])
    except Exception:
        return os.path.join(os.path.expanduser("~"), "Desktop")


def maak_snelkoppeling():
    if os.name != "nt":
        return
    exe = sys.executable
    if exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
        exe = exe[:-10] + "pythonw.exe"
    pad = os.path.join(bureaublad(), "Rozengracht Verslag.lnk")
    if os.path.exists(pad):
        return
    try:
        with open(pad, "wb") as f:
            f.write(_lnk_bytes(exe, f'"{os.path.join(HIER, "start.py")}"', os.path.dirname(HIER),
                               os.path.join(HIER, "icoon.ico"), "Rozengracht Verslag"))
    except OSError:
        pass


def start():
    os.makedirs(MAP, exist_ok=True)
    if al_actief():
        return
    srv = None
    gewenst = [int(os.environ["RV_POORT"])] if os.environ.get("RV_POORT") else list(VASTE_POORTEN) + [0]
    for p in gewenst:
        try:
            srv = Server(p)
            break
        except OSError:
            continue
    if srv is None:
        raise SystemExit("Geen vrije poort gevonden.")
    threading.Thread(target=maak_snelkoppeling, daemon=True).start()
    poort = srv.server_address[1]
    url = f"http://127.0.0.1:{poort}/?t={srv.token}"
    with open(SLOT, "w", encoding="utf-8") as f:
        json.dump({"poort": poort, "token": srv.token, "url": url}, f)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    open_venster(url)
    begin = time.time()
    while not srv.stoppen.is_set():
        time.sleep(2)
        nu = time.time()
        if srv.heeft_hartslag and nu - srv.laatste_hartslag > 45:
            break          # venster is dicht
        if not srv.heeft_hartslag and nu - begin > 180:
            break          # venster is nooit geopend
    srv.shutdown()
    try:
        os.remove(SLOT)
    except OSError:
        pass


if __name__ == "__main__":
    start()

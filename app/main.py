"""Rozengracht Inbox - Windows-programma voor de balie.

Haalt versleutelde verzoeken op van de website, ontsleutelt ze alleen op deze pc,
en laat de balie ze afhandelen.

Gebruikt alleen de standaardbibliotheek van Python (ondertekend), zodat Smart App
Control niets blokkeert. Het scherm (map ui) draait in een eigen Edge-venster dat
alleen met dit programma op deze pc praat (127.0.0.1 met een geheim token).
"""
import hashlib
import json
import mimetypes
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import ai
import crypto_kern
import filter as anoniem
import logica
import mailscan
import opslag
from bron import ApiFout, DemoBron, WebsiteBron

def _lees_versie():
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "VERSIE"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "0.0.0"


VERSIE = _lees_versie()
UPDATE_REPO = "PietFace/rozengracht-inbox"
UPDATE_API = os.environ.get("RI_UPDATE_API", f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest")


def _versie_tuple(v):
    try:
        return tuple(int(x) for x in v.lstrip("v").split("."))
    except ValueError:
        return (0,)


def _naam_bezet(bron, naam, eigen_kid=None):
    """Waar een andere actieve sleutel al deze naam heeft (hoofdletters en leestekens genegeerd)."""
    norm = "".join(c for c in naam.lower() if c.isalnum())
    return any(k.get("actief") and k.get("kid") != eigen_kid
               and "".join(c for c in k["naam"].lower() if c.isalnum()) == norm
               for k in bron.sleutels())


def bron_pad(*delen):
    basis = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(basis, *delen)


def fout(e: Exception) -> dict:
    if isinstance(e, ApiFout):
        return {"fout": str(e)}
    traceback.print_exc()
    return {"fout": f"Er ging iets mis: {e}"}


class Api:
    """Alles wat het scherm (JavaScript) aan Python kan vragen."""

    def __init__(self):
        self.cfg = opslag.laad()
        if self.cfg and not str(self.cfg.get("privesleutel", "")).endswith(".json"):
            # Oude versie (1.0.x) gebruikte een ander sleutelformaat: opnieuw instellen.
            os.replace(opslag.CONFIG, opslag.CONFIG + ".oud")
            self.cfg = None
        self.cache = {}
        self.scan_status = None
        self.sleutel = None
        self.kluis = None
        self.bron = None
        self.cache_keys = []
        self.lock = threading.Lock()

    # ---------- opstarten ----------
    def toestand(self):
        return {
            "versie": VERSIE,
            "ingesteld": self.cfg is not None,
            "ontgrendeld": self.sleutel is not None,
            "naam": (self.cfg or {}).get("naam"),
            "modus": (self.cfg or {}).get("modus"),
            "map": opslag.MAP,
        }

    def installeer(self, d):
        try:
            naam = (d.get("naam") or "").strip()
            ww = d.get("wachtwoord") or ""
            if len(naam) < 2:
                return {"fout": "Vul een naam in (bijv. Balie of je voornaam)."}
            if len(ww) < 10:
                return {"fout": "Kies een wachtwoord van minimaal 10 tekens."}
            modus = d.get("modus", "demo")
            zout = opslag.Kluis.nieuw_zout()
            kluis = opslag.Kluis(ww, zout)
            veilige_naam = "".join(c for c in naam.lower() if c.isalnum()) or "pc"

            if modus == "website":
                url = (d.get("site_url") or "").strip().rstrip("/")
                token = (d.get("token") or "").strip()
                if not url.startswith("https://"):
                    return {"fout": "Het websiteadres moet met https:// beginnen."}
                bron = WebsiteBron(url, token)
                bron.ping()
            else:
                url, token = "", ""
                bron = DemoBron(os.path.join(opslag.MAP, "demo_database.json"))

            # Namen moeten uniek zijn: anders komen berichten bij twee sleutels terecht
            # en overschrijft een nieuwe sleutel de privésleutel van een ander.
            if _naam_bezet(bron, naam) or os.path.exists(os.path.join(opslag.SLEUTELMAP, f"prive_{veilige_naam}.json")):
                return {"fout": f"De naam '{naam}' is al in gebruik. Kies een andere naam."}

            prive, _ = crypto_kern.maak_sleutelpaar(veilige_naam, ww, opslag.SLEUTELMAP)
            sleutel = crypto_kern.Sleutel(prive, ww)
            bron.registreer_sleutel(naam, sleutel.spki_b64)
            if modus == "demo":
                bron.voeg_voorbeelden_toe()
                self._demo_collega(bron, sleutel.kid, sleutel.spki_b64)

            self.cfg = {
                "naam": naam, "modus": modus, "site_url": url, "zout": zout,
                "token": kluis.dicht(token) if token else "",
                "privesleutel": prive, "kid": sleutel.kid,
                # Demo: de sleutels die we zelf net aanmaakten zijn herkend. Bij de website
                # moet je de sleutels die al op de site staan eerst zelf nakijken.
                "bekende_sleutels": sorted({k["kid"] for k in bron.sleutels() if k.get("actief")} | {sleutel.kid})
                if modus == "demo" else [sleutel.kid],
                "interval_sec": 30, "te_lang_uur": 4,
                "behandelaars": {"Peter Baard": "", "Annette Veltman-Osinga": "", "Anne Marie Oswald": "",
                                 "Frank Pietersma": "f.pietersma@fysiotherapie-rozengracht.nl",
                                 "Arjan Outhuijse": "", "Anoeska Louwsma": ""},
                "smtp": {"aan": False, "server": "", "poort": 587, "gebruiker": "",
                         "wachtwoord": "", "afzender": "info@fysiotherapie-rozengracht.nl"},
            }
            opslag.bewaar(self.cfg)
            self.sleutel, self.kluis, self.bron = sleutel, kluis, bron
            return {"ok": True, "kid": sleutel.kid}
        except Exception as e:
            return fout(e)

    @staticmethod
    def _demo_collega(bron, eigen_kid, eigen_spki):
        """Demo: een nep-collega met een sleutel en een eerste bericht, om berichten te kunnen proberen."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            _, spki = crypto_kern.maak_sleutelpaar("demo", secrets.token_hex(8), tmp)
        collega_kid = bron.registreer_sleutel("Collega (demo)", spki)
        env = crypto_kern.versleutel({"tekst": "Welkom! Dit is een voorbeeldbericht van een collega. "
                                               "Klik op Antwoorden om iets terug te sturen."}, [eigen_spki, spki])
        bron.stuur_bericht({"van": collega_kid, "aan": eigen_kid, "envelop": env})

    def ontgrendel(self, ww):
        try:
            sleutel = crypto_kern.Sleutel(self.cfg["privesleutel"], ww)
        except ValueError:
            return {"fout": "Onjuist wachtwoord."}
        except FileNotFoundError:
            return {"fout": f"Privésleutel niet gevonden: {self.cfg['privesleutel']}"}
        self.sleutel = sleutel
        self.kluis = opslag.Kluis(ww, self.cfg["zout"])
        if self.cfg["modus"] == "website":
            self.bron = WebsiteBron(self.cfg["site_url"], self.kluis.open(self.cfg["token"]))
        else:
            self.bron = DemoBron(os.path.join(opslag.MAP, "demo_database.json"))
        return {"ok": True}

    def vergrendel(self):
        self.sleutel = self.kluis = self.bron = None
        self.cache = {}
        return {"ok": True}

    # ---------- verzoeken ----------
    def haal_op(self):
        if not self.bron:
            return {"fout": "Vergrendeld"}
        try:
            with self.lock:
                rijen = self.bron.items()
            uit = []
            self._laatste = {}
            for r in rijen:
                if r["kind"] == "wachtlijst":
                    continue   # hoort op de wachtlijst-pagina, niet in de inbox
                g = self._ontsleutel(r["payload"], lambda x: x)
                self._laatste[r["id"]] = (r, g)
                notities = []
                for n in r.get("notities") or []:
                    tekst = self._ontsleutel(n["envelop"], lambda x: x.get("tekst", ""))
                    if tekst is None:
                        tekst = "(niet leesbaar met jouw sleutel)"
                    notities.append({"t": n["t"], "wie": n["wie"], "tekst": tekst})
                if g and r["kind"] == "afmelding" and not r.get("gemaild"):
                    self._afmeldmail(r, g)
                uit.append({
                    "id": r["id"], "created_at": r["created_at"], "kind": r["kind"], "bron": r.get("bron") or "website",
                    "status": r["status"], "toegewezen": r.get("toegewezen"),
                    "in_behandeling_door": r.get("in_behandeling_door"),
                    "gemaild": r.get("gemaild"), "log": r.get("log") or [], "notities": notities,
                    "g": g, "uren_open": round(logica.uren_open(r), 1),
                    "laat": bool(g and r["kind"] == "afmelding" and logica.binnen_24_uur(g, r["created_at"])),
                    "wanneer": (logica.mooie_datum(g) if logica.afspraak_moment(g) else "datum onbekend")
                               if g and r["kind"] == "afmelding" else "",
                })
            return {"items": uit, "te_lang_uur": self.cfg.get("te_lang_uur", 4),
                    "behandelaars": list(self.cfg.get("behandelaars", {}).keys())}
        except Exception as e:
            return fout(e)

    def _ontsleutel(self, env, kies):
        sleutel = env.get("ct", "")[:64] + env.get("iv", "")
        if sleutel not in self.cache:
            try:
                self.cache[sleutel] = self.sleutel.ontsleutel(env)
            except Exception:
                self.cache[sleutel] = None
        v = self.cache[sleutel]
        return None if v is None else kies(v)

    def _afmeldmail(self, r, g):
        smtp = self.cfg.get("smtp", {})
        adres = self.cfg.get("behandelaars", {}).get(g.get("behandelaar") or "")
        if not smtp.get("aan") or not adres or "@" not in adres:
            return
        try:
            # Eerst claimen, zodat niet elke pc dezelfde mail stuurt.
            self.bron.werk_bij(r["id"], {"gemaild": True})
            onderwerp, tekst = logica.maak_afmeldmail(g, r["created_at"])
            logica.verstuur_mail(smtp, self.kluis.open(smtp.get("wachtwoord", "")), adres, onderwerp, tekst)
            self.bron.werk_bij(r["id"], {"log_add": {"wie": self.cfg["naam"],
                                                     "tekst": f"Afmeldmail verstuurd naar {g['behandelaar']} (zonder naam)"}})
            r["gemaild"] = True
        except Exception as e:
            try:
                self.bron.werk_bij(r["id"], {"gemaild": False, "log_add": {"wie": self.cfg["naam"], "tekst": f"Afmeldmail mislukt: {e}"}})
            except Exception:
                pass

    def werk_bij(self, id_, velden, logtekst=None):
        try:
            if logtekst:
                velden = {**velden, "log_add": {"wie": self.cfg["naam"], "tekst": logtekst}}
            with self.lock:
                self.bron.werk_bij(id_, velden)
            return {"ok": True}
        except Exception as e:
            return fout(e)

    def notitie(self, id_, tekst):
        try:
            tekst = (tekst or "").strip()
            if not tekst:
                return {"fout": "Notitie is leeg."}
            spkis = [k["spki"] for k in self.bron.sleutels() if k.get("actief")]
            env = crypto_kern.versleutel({"tekst": tekst}, spkis)
            self.bron.werk_bij(id_, {"notitie_add": {"wie": self.cfg["naam"], "envelop": env}})
            return {"ok": True}
        except Exception as e:
            return fout(e)

    def verwijder(self, id_):
        try:
            self.bron.verwijder(id_)
            return {"ok": True}
        except Exception as e:
            return fout(e)

    def bel(self, nummer):
        schoon = "".join(c for c in nummer if c.isdigit() or c == "+")
        try:
            if os.name == "nt":
                os.startfile(f"tel:{schoon}")
            return {"ok": True}
        except OSError:
            return {"fout": "Geen belprogramma gekoppeld aan tel:-links op deze pc."}

    def piep(self):
        if os.name == "nt":
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        return True

    # ---------- instellingen ----------
    def instellingen(self):
        c = self.cfg
        return {
            "naam": c["naam"], "modus": c["modus"], "site_url": c.get("site_url", ""), "kid": c.get("kid"),
            "interval_sec": c.get("interval_sec", 30), "te_lang_uur": c.get("te_lang_uur", 4),
            "behandelaars": "\n".join(f"{n} = {m}" for n, m in c.get("behandelaars", {}).items()),
            "smtp": {**c.get("smtp", {}), "wachtwoord": ""},
            "smtp_ww_ingesteld": bool(c.get("smtp", {}).get("wachtwoord")),
            "ai": {"aan": bool(c.get("ai", {}).get("aan")), "model": c.get("ai", {}).get("model") or ai.STANDAARD_MODEL,
                   "info": c.get("ai", {}).get("info") or ai.STANDAARD_INFO,
                   "sleutel_ingesteld": bool(c.get("ai", {}).get("sleutel"))},
            "map": opslag.MAP,
        }

    def bewaar_instellingen(self, d):
        try:
            beh = {}
            for regel in (d.get("behandelaars") or "").splitlines():
                if "=" in regel:
                    n, m = regel.split("=", 1)
                    if n.strip():
                        beh[n.strip()] = m.strip() if "@" in m else ""
                elif regel.strip():
                    beh[regel.strip()] = ""
            smtp = {**self.cfg.get("smtp", {}), **{k: v for k, v in (d.get("smtp") or {}).items() if k != "wachtwoord"}}
            if (d.get("smtp") or {}).get("wachtwoord"):
                smtp["wachtwoord"] = self.kluis.dicht(d["smtp"]["wachtwoord"])
            a_in = d.get("ai") or {}
            a = {**self.cfg.get("ai", {}), "aan": bool(a_in.get("aan")),
                 "model": (a_in.get("model") or ai.STANDAARD_MODEL).strip(), "info": a_in.get("info") or ""}
            if a_in.get("sleutel"):
                a["sleutel"] = self.kluis.dicht(a_in["sleutel"].strip())
            self.cfg["ai"] = a
            self.cfg.update({"behandelaars": beh, "smtp": smtp,
                             "interval_sec": max(10, int(d.get("interval_sec") or 30)),
                             "te_lang_uur": max(1, int(d.get("te_lang_uur") or 4))})
            opslag.bewaar(self.cfg)
            return {"ok": True}
        except Exception as e:
            return fout(e)

    def test_mail(self, aan):
        try:
            smtp = self.cfg.get("smtp", {})
            logica.verstuur_mail(smtp, self.kluis.open(smtp.get("wachtwoord", "")), aan,
                                 "Testmail Rozengracht Inbox", "Deze testmail komt uit Rozengracht Inbox. Het mailen werkt.")
            return {"ok": True}
        except Exception as e:
            return {"fout": f"Mail mislukt: {e}"}

    def nieuwe_sleutels(self):
        """Actieve sleutels op de server die deze pc nog niet als herkend heeft opgeslagen.
        Een sleutel die iemand met het API-token toevoegt, verschijnt hier."""
        if not self.bron or not self.cfg:
            return {"nieuw": []}
        try:
            with self.lock:
                alle = self.bron.sleutels()
            bekend = set(self.cfg.get("bekende_sleutels") or [])
            nieuw = [{"naam": k["naam"], "sinds": k.get("created_at", "")} for k in alle
                     if k.get("actief") and k["kid"] not in bekend and k["kid"] != self.cfg.get("kid")]
            return {"nieuw": nieuw}
        except Exception as e:
            return {"nieuw": [], "fout": str(e)}

    def sleutels_herkend(self):
        try:
            with self.lock:
                alle = self.bron.sleutels()
            self.cfg["bekende_sleutels"] = sorted({k["kid"] for k in alle if k.get("actief")} | {self.cfg.get("kid")})
            opslag.bewaar(self.cfg)
            return {"ok": True}
        except Exception as e:
            return fout(e)

    def sleutels(self):
        try:
            return {"keys": [{k: v for k, v in s.items() if k != "spki"} for s in self.bron.sleutels()],
                    "eigen": self.cfg.get("kid")}
        except Exception as e:
            return fout(e)

    def zet_sleutel(self, kid, actief):
        try:
            self.bron.zet_sleutel(kid, bool(actief))
            return {"ok": True}
        except Exception as e:
            return fout(e)

    def koppel_website(self, url, token):
        """Zet een demo-installatie om naar de echte website. Sleutel en wachtwoord blijven gelijk."""
        try:
            url = (url or "").strip().rstrip("/")
            token = (token or "").strip()
            if not url.startswith("https://"):
                return {"fout": "Het websiteadres moet met https:// beginnen."}
            if not token:
                return {"fout": "Vul het API-token in."}
            bron = WebsiteBron(url, token)
            bron.ping()
            if _naam_bezet(bron, self.cfg["naam"], self.cfg.get("kid")):
                return {"fout": f"De naam '{self.cfg['naam']}' is op de website al in gebruik door een andere sleutel."}
            bron.registreer_sleutel(self.cfg["naam"], self.sleutel.spki_b64)
            self.cfg.update({"modus": "website", "site_url": url, "token": self.kluis.dicht(token)})
            opslag.bewaar(self.cfg)
            self.bron = bron
            demo = os.path.join(opslag.MAP, "demo_database.json")
            if os.path.exists(demo):
                os.remove(demo)
            return {"ok": True}
        except Exception as e:
            return fout(e)

    def snelkoppeling(self):
        pad = maak_snelkoppeling(forceer=True)
        return {"ok": True, "pad": pad} if pad else {"fout": "Snelkoppeling maken lukte niet."}

    # ---------- wachtlijst ----------
    WACHT_GEBIEDEN = ["knie", "heup", "rug", "schouder", "nek", "enkel", "overig"]
    WACHT_URGENTIE = ["laag", "normaal", "hoog"]
    WACHT_BEWAAR_DAGEN = 28   # 4 weken

    def _ruim_wachtlijst_op(self):
        grens = datetime.now(timezone.utc) - timedelta(days=self.WACHT_BEWAAR_DAGEN)
        for r in self.bron.items():
            if r["kind"] == "wachtlijst" and datetime.fromisoformat(r["created_at"]) < grens:
                self.bron.verwijder(r["id"])

    def wachtlijst(self):
        if not self.bron:
            return {"fout": "Vergrendeld"}
        try:
            self._ruim_wachtlijst_op()
            with self.lock:
                rijen = [r for r in self.bron.items() if r["kind"] == "wachtlijst"]
            uit = []
            for r in rijen:
                g = self._ontsleutel(r["payload"], lambda x: x)
                if g:
                    uit.append({**g, "id": r["id"], "created_at": r["created_at"]})
            return {"items": uit, "behandelaars": list(self.cfg.get("behandelaars", {}).keys()),
                    "gebieden": self.WACHT_GEBIEDEN, "urgenties": self.WACHT_URGENTIE,
                    "bewaar_dagen": self.WACHT_BEWAAR_DAGEN}
        except Exception as e:
            return fout(e)

    def wachtlijst_toevoegen(self, d):
        try:
            g = {k: (d.get(k) or "").strip() for k in ("naam", "telefoon", "email", "klachtgebied", "urgentie", "behandelaar", "notitie")}
            if len(g["naam"]) < 2:
                return {"fout": "Vul de naam in."}
            if len(g["telefoon"]) < 6:
                return {"fout": "Vul een telefoonnummer in."}
            if "@" not in g["email"]:
                return {"fout": "Vul een geldig e-mailadres in."}
            if g["klachtgebied"] not in self.WACHT_GEBIEDEN:
                return {"fout": "Kies een klachtgebied uit de lijst."}
            if g["urgentie"] not in self.WACHT_URGENTIE:
                return {"fout": "Kies een urgentie."}
            if len(g["notitie"]) > 300:
                return {"fout": "De notitie is te lang (max. 300 tekens)."}
            spkis = [k["spki"] for k in self.bron.sleutels() if k.get("actief")]
            env = crypto_kern.versleutel(g, spkis)
            with self.lock:
                self.bron.voeg_item_toe("wachtlijst", env, "balie")
            return {"ok": True}
        except Exception as e:
            return fout(e)

    def wachtlijst_verwijder(self, id_):
        try:
            with self.lock:
                self.bron.verwijder(id_)
            return {"ok": True}
        except Exception as e:
            return fout(e)

    # ---------- berichten en herinneringen ----------
    # Berichten worden opgeslagen met sleutel-ID's (van/aan), niet met namen. Namen worden
    # alleen voor het scherm getoond. Zo blijft een bericht goed als iemand van naam wisselt.
    def _naam_per_kid(self):
        return {k["kid"]: k["naam"] for k in self.bron.sleutels()}

    def _kid_van(self, naam):
        if naam == "*":
            return "*"
        if naam == self.cfg["naam"]:
            return self.cfg["kid"]
        for k in self.bron.sleutels():
            if k.get("actief") and k["naam"] == naam:
                return k["kid"]
        return None

    def _spkis_van(self, kid):
        keys = [k for k in self.bron.sleutels() if k.get("actief")]
        if kid == "*":
            return [k["spki"] for k in keys]
        return [k["spki"] for k in keys if k["kid"] == kid]

    def namen(self):
        try:
            namen = sorted({k["naam"] for k in self.bron.sleutels() if k.get("actief")} - {self.cfg["naam"]})
            return {"namen": namen, "ik": self.cfg["naam"]}
        except Exception as e:
            return fout(e)

    def berichten(self):
        if not self.bron:
            return {"fout": "Vergrendeld"}
        try:
            ik = self.cfg["kid"]
            namen = self._naam_per_kid()
            naam_van = lambda kid: namen.get(kid, "(onbekend)")
            uit = []
            for b in self.bron.berichten():
                tekst = self._ontsleutel(b["envelop"], lambda x: x.get("tekst", ""))
                voor_mij = b["aan"] in (ik, "*")
                van_mij = b["van"] == ik
                if not (voor_mij or van_mij):
                    continue
                uit.append({
                    "id": b["id"], "created_at": b["created_at"],
                    "van": naam_van(b["van"]), "aan": "*" if b["aan"] == "*" else naam_van(b["aan"]),
                    "tekst": tekst if tekst is not None else "(niet leesbaar met deze sleutel)",
                    "item_id": b.get("item_id"), "herinner_op": b.get("herinner_op"),
                    "klaar": b.get("klaar", False), "gelezen": ik in (b.get("gelezen_door") or []),
                    "gelezen_door": [naam_van(x) for x in (b.get("gelezen_door") or [])],
                    "voor_mij": voor_mij, "van_mij": van_mij,
                    "herinnering": bool(b.get("herinner_op")) and b["aan"] == ik and van_mij,
                })
            return {"berichten": uit, "ik": ik}
        except Exception as e:
            return fout(e)

    def stuur_bericht(self, aan, tekst, item_id=None, herinner_op=None):
        try:
            tekst = (tekst or "").strip()
            if not tekst:
                return {"fout": "Het bericht is leeg."}
            if len(tekst) > 4000:
                return {"fout": "Het bericht is te lang (max. 4000 tekens)."}
            ik = self.cfg["kid"]
            aan_kid = self._kid_van(aan)
            if aan_kid is None:
                return {"fout": f"{aan} heeft geen actieve sleutel."}
            ontvangers = self._spkis_van(aan_kid)
            if aan_kid not in ("*", ik) and not ontvangers:
                return {"fout": f"{aan} heeft geen actieve sleutel."}
            spkis = list(dict.fromkeys(ontvangers + self._spkis_van(ik)))
            env = crypto_kern.versleutel({"tekst": tekst}, spkis)
            self.bron.stuur_bericht({"van": ik, "aan": aan_kid, "envelop": env,
                                     "item_id": item_id or None, "herinner_op": herinner_op or None})
            return {"ok": True}
        except Exception as e:
            return fout(e)

    def bericht_bij(self, id_, velden):
        try:
            v = {}
            if velden.get("gelezen"):
                v["gelezen_add"] = self.cfg["kid"]
            if "klaar" in velden:
                v["klaar"] = bool(velden["klaar"])
            self.bron.werk_bericht_bij(id_, v)
            return {"ok": True}
        except Exception as e:
            return fout(e)

    def verwijder_bericht(self, id_):
        try:
            self.bron.verwijder_bericht(id_)
            return {"ok": True}
        except Exception as e:
            return fout(e)

    # ---------- antwoorden per mail, met AI-concept ----------
    def _item(self, id_):
        r, g = getattr(self, "_laatste", {}).get(id_, (None, None))
        if not g:
            raise ValueError("Verzoek niet gevonden of niet leesbaar. Vernieuw de lijst.")
        return r, g

    def antwoord_voorbereiden(self, id_):
        try:
            r, g = self._item(id_)
            vraag = "\n".join(x for x in [g.get("onderwerp") and f"Onderwerp: {g['onderwerp']}",
                                           g.get("bericht")] if x) or "(geen tekst ingevuld)"
            tekst_ai, wijzigingen = anoniem.anonimiseer(vraag, g)
            c = self.cfg
            return {"aan": g.get("email") or "", "naam": g.get("naam") or "",
                    "onderwerp": "Uw vraag aan Fysiotherapie Rozengracht",
                    "ai_aan": bool(c.get("ai", {}).get("aan")), "tekst_ai": tekst_ai,
                    "wijzigingen": wijzigingen, "waarschuwing": anoniem.waarschuwing(tekst_ai),
                    "afzender": c.get("smtp", {}).get("afzender", ""),
                    "mail_klaar": bool(c.get("smtp", {}).get("server") and c.get("smtp", {}).get("wachtwoord"))}
        except Exception as e:
            return fout(e)

    def ai_concept(self, id_, tekst_ai):
        try:
            r, g = self._item(id_)
            a = self.cfg.get("ai", {})
            if not a.get("aan"):
                return {"fout": "AI-concepten staan uit (Instellingen → AI-concepten)."}
            concept = ai.maak_concept(tekst_ai, a.get("info", ""), self.kluis.open(a.get("sleutel", "")), a.get("model"))
            concept = concept.replace("[NAAM]", g.get("naam") or "")
            self.bron.werk_bij(id_, {"log_add": {"wie": self.cfg["naam"], "tekst": "AI-concept gemaakt (geanonimiseerde vraag)"}})
            return {"concept": concept}
        except ai.AIFout as e:
            return {"fout": str(e)}
        except Exception as e:
            return fout(e)

    def verstuur_antwoord(self, id_, onderwerp, tekst, afhandelen=True, ai_gebruikt=False):
        try:
            r, g = self._item(id_)
            aan = (g.get("email") or "").strip()
            if "@" not in aan:
                return {"fout": "Dit verzoek heeft geen e-mailadres."}
            if not (tekst or "").strip():
                return {"fout": "Het antwoord is leeg."}
            if "[" in tekst and "]" in tekst:
                return {"fout": "Er staan nog [vierkante haken] in het antwoord. Vul die eerst in of haal ze weg."}
            smtp = self.cfg.get("smtp", {})
            if not smtp.get("server"):
                return {"fout": "De mailserver is nog niet ingesteld (Instellingen → Mail)."}
            logica.verstuur_mail(smtp, self.kluis.open(smtp.get("wachtwoord", "")), aan,
                                 (onderwerp or "Uw vraag aan Fysiotherapie Rozengracht").strip(), tekst.strip())
            velden = {"log_add": {"wie": self.cfg["naam"],
                                  "tekst": "Beantwoord per mail" + (" (met AI-concept)" if ai_gebruikt else "")}}
            if afhandelen:
                velden["status"] = "afgehandeld"
            self.bron.werk_bij(id_, velden)
            return {"ok": True}
        except Exception as e:
            return {"fout": f"Versturen mislukt: {e}"}

    # ---------- mailbox scannen op afmeldingen ----------
    def _gescand_pad(self):
        return os.path.join(opslag.MAP, "gescand.json")

    def scan_mailbox(self):
        smtp = self.cfg.get("smtp", {}) if self.cfg else {}
        if not self.bron or not smtp.get("scan") or not smtp.get("gebruiker"):
            return {"overgeslagen": True}
        try:
            try:
                with open(self._gescand_pad(), encoding="utf-8") as f:
                    gescand = set(json.load(f))
            except (OSError, ValueError):
                gescand = set()
            namen = list(self.cfg.get("behandelaars", {}).keys())
            domein = (smtp.get("gebruiker") or "").split("@")[-1]
            mails = mailscan.haal_mails(smtp, self.kluis.open(smtp.get("wachtwoord", "")), dagen=7, eigen_domein=domein)
            nieuw = 0
            spkis = None
            for m in mails:
                eid = mailscan.extern_id(m["message_id"], m["van_adres"], m["onderwerp"], str(m["ontvangen"]))
                if eid in gescand:
                    continue
                if mailscan.is_afmelding(m["onderwerp"], m["tekst"], m["van_adres"]):
                    if spkis is None:
                        spkis = [k["spki"] for k in self.bron.sleutels() if k.get("actief")]
                    g = mailscan.maak_afmelding(m, namen)
                    if self.bron.voeg_item_toe("afmelding", crypto_kern.versleutel(g, spkis), "email", eid):
                        nieuw += 1
                gescand.add(eid)
            with open(self._gescand_pad(), "w", encoding="utf-8") as f:
                json.dump(sorted(gescand)[-5000:], f)
            self.scan_status = {"t": time.time(), "fout": None, "nieuw": nieuw}
            return {"nieuw": nieuw, "bekeken": len(mails)}
        except Exception as e:
            self.scan_status = {"t": time.time(), "fout": str(e), "nieuw": 0}
            return {"fout": f"Mailbox scannen mislukt: {e}"}

    def scan_nu(self):
        r = self.scan_mailbox()
        if r.get("overgeslagen"):
            return {"fout": "Scannen staat uit of het mailaccount is niet ingesteld."}
        return r

    # ---------- updates ----------
    def controleer_update(self):
        """Kijkt op GitHub of er een nieuwere versie is."""
        import urllib.request
        try:
            req = urllib.request.Request(UPDATE_API, headers={"Accept": "application/vnd.github+json",
                                                              "User-Agent": f"RozengrachtInbox/{VERSIE}"})
            with urllib.request.urlopen(req, timeout=15) as r:
                rel = json.loads(r.read().decode())
            nieuw = rel.get("tag_name", "").lstrip("v")
            if not re.fullmatch(r"\d+\.\d+\.\d+", nieuw):
                return {"huidig": VERSIE, "beschikbaar": False, "fout": "De nieuwste release heeft een ongeldig versienummer."}
            zip_url = next((a["browser_download_url"] for a in rel.get("assets", [])
                            if a.get("name") == "RozengrachtInbox.zip"), None)
            # Alleen downloads van een GitHub-release via https.
            if zip_url and not zip_url.startswith(f"https://github.com/{UPDATE_REPO}/releases/download/"):
                return {"huidig": VERSIE, "beschikbaar": False,
                        "fout": "De download-link van de nieuwste release klopt niet; er is niets bijgewerkt."}
            sha_url = next((a["browser_download_url"] for a in rel.get("assets", [])
                            if a.get("name") == "RozengrachtInbox.zip.sha256"), None)
            if zip_url and (not sha_url or not sha_url.startswith(f"https://github.com/{UPDATE_REPO}/releases/download/")):
                return {"huidig": VERSIE, "beschikbaar": False,
                        "fout": "Deze release heeft geen geldige controle-som; er is niets bijgewerkt."}
            self._update = {"versie": nieuw, "url": zip_url, "sha_url": sha_url}
            return {"huidig": VERSIE, "nieuw": nieuw,
                    "beschikbaar": bool(zip_url) and _versie_tuple(nieuw) > _versie_tuple(VERSIE)}
        except Exception as e:
            return {"huidig": VERSIE, "beschikbaar": False, "fout": f"Kon niet controleren op updates: {e}"}

    def bijwerken(self):
        """Downloadt de nieuwe versie, vervangt de programmabestanden en herstart."""
        import io
        import urllib.request
        import zipfile
        upd = getattr(self, "_update", None)
        if not upd or not upd.get("url"):
            return {"fout": "Geen update gevonden. Controleer eerst op updates."}
        try:
            req = urllib.request.Request(upd["url"], headers={"User-Agent": f"RozengrachtInbox/{VERSIE}"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            # Controle-som van de release: detecteert een onvolledige of gewijzigde download.
            with urllib.request.urlopen(urllib.request.Request(
                    upd["sha_url"], headers={"User-Agent": f"RozengrachtInbox/{VERSIE}"}), timeout=30) as r:
                verwacht = r.read().decode().split()[0].lower()
            if hashlib.sha256(data).hexdigest() != verwacht:
                return {"fout": "De controle-som van de download klopt niet; er is niets veranderd."}
            z = zipfile.ZipFile(io.BytesIO(data))
            namen = z.namelist()
            if "RozengrachtInbox/app/main.py" not in namen or "RozengrachtInbox/VERSIE" not in namen:
                return {"fout": "Het updatebestand is niet compleet; er is niets veranderd."}
            if z.read("RozengrachtInbox/VERSIE").decode().strip() != upd["versie"]:
                return {"fout": "Het updatebestand heeft een onverwachte versie; er is niets veranderd."}
            doel = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            bestanden = [n for n in namen if n.startswith("RozengrachtInbox/") and not n.endswith("/")]
            # Eerst alles naast de oude bestanden neerzetten, daarna pas vervangen.
            klaar = []
            for n in bestanden:
                rel = n[len("RozengrachtInbox/"):]
                if ".." in rel.split("/"):
                    continue
                pad = os.path.join(doel, *rel.split("/"))
                os.makedirs(os.path.dirname(pad), exist_ok=True)
                with open(pad + ".nieuw", "wb") as f:
                    f.write(z.read(n))
                klaar.append(pad)
            for pad in klaar:
                os.replace(pad + ".nieuw", pad)
            threading.Thread(target=_herstart, daemon=True).start()
            return {"ok": True, "versie": upd["versie"]}
        except Exception as e:
            return {"fout": f"Bijwerken mislukt: {e}. Er is niets veranderd, of start het programma opnieuw."}

    def demo_voorbeelden(self):
        if isinstance(self.bron, DemoBron):
            self.bron.voeg_voorbeelden_toe()
        return {"ok": True}


PUBLIEK = {"toestand", "installeer", "ontgrendel", "vergrendel", "haal_op", "werk_bij", "notitie",
           "verwijder", "bel", "piep", "instellingen", "bewaar_instellingen", "test_mail", "sleutels",
           "zet_sleutel", "nieuwe_sleutels", "sleutels_herkend", "koppel_website", "demo_voorbeelden", "hartslag", "snelkoppeling",
           "namen", "berichten", "stuur_bericht", "bericht_bij", "verwijder_bericht",
           "controleer_update", "bijwerken",
           "wachtlijst", "wachtlijst_toevoegen", "wachtlijst_verwijder",
           "antwoord_voorbereiden", "ai_concept", "verstuur_antwoord", "scan_nu"}
SLOT = os.path.join(opslag.MAP, "draait.json")


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, api):
        super().__init__(("127.0.0.1", 0), Handler)
        self.api = api
        self.token = secrets.token_urlsafe(24)
        self.laatst = time.time()
        self.lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _stuur(self, code, data: bytes, soort):
        self.send_response(code)
        self.send_header("Content-Type", soort)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        pad = self.path.split("?")[0].lstrip("/") or "index.html"
        bestand = os.path.normpath(bron_pad("ui", pad))
        if not bestand.startswith(os.path.normpath(bron_pad("ui"))) or not os.path.isfile(bestand):
            return self._stuur(404, b"niet gevonden", "text/plain")
        with open(bestand, "rb") as f:
            data = f.read()
        soort = mimetypes.guess_type(bestand)[0] or "application/octet-stream"
        if bestand.endswith(".js"):
            soort = "text/javascript"
        self._stuur(200, data, soort + ("; charset=utf-8" if soort.startswith("text") else ""))

    def do_POST(self):
        srv = self.server
        if self.headers.get("X-Token") != srv.token or not self.path.startswith("/rpc/"):
            return self._stuur(403, b"{}", "application/json")
        naam = self.path[5:]
        if naam not in PUBLIEK:
            return self._stuur(404, b"{}", "application/json")
        srv.laatst = time.time()
        try:
            args = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"[]")
            if naam == "hartslag":
                uit = True
            else:
                with srv.lock:
                    uit = getattr(srv.api, naam)(*args)
        except Exception as e:
            uit = fout(e)
        self._stuur(200, json.dumps(uit).encode(), "application/json")


_SERVER = None


def _herstart():
    """Na een update: deze versie stoppen en de nieuwe starten."""
    time.sleep(1.5)
    if _SERVER:
        _SERVER.shutdown()
    try:
        os.remove(SLOT)
    except OSError:
        pass
    exe = sys.executable
    if exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
        exe = exe[:-10] + "pythonw.exe"
    subprocess.Popen([exe, os.path.abspath(__file__)], cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os._exit(0)


def zoek_edge():
    for basis in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if basis:
            p = os.path.join(basis, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.exists(p):
                return p
    return None


def open_venster(url):
    edge = zoek_edge()
    if edge:
        subprocess.Popen([edge, f"--app={url}", "--user-data-dir=" + os.path.join(opslag.MAP, "edge"),
                          "--window-size=1320,860", "--no-first-run", "--no-default-browser-check",
                          "--disable-features=Translate,msEdgeSidebarV2"])
    else:
        webbrowser.open(url)


def al_actief():
    """Draait het programma al? Open dan alleen een nieuw venster."""
    try:
        with open(SLOT, encoding="utf-8") as f:
            d = json.load(f)
        import urllib.request
        req = urllib.request.Request(f"http://127.0.0.1:{d['poort']}/rpc/hartslag", data=b"[]", method="POST",
                                     headers={"X-Token": d["token"]})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=2) as r:
            if r.status == 200:
                open_venster(d["url"])
                return True
    except Exception:
        pass
    return False


def _lnk_bytes(doel: str, argumenten: str, werkmap: str, icoon: str, naam: str) -> bytes:
    """Schrijft een Windows-snelkoppeling (.lnk, MS-SHLLINK) zonder PowerShell of COM.
    PowerShell mag onder Smart App Control vaak geen COM-objecten maken."""
    import struct
    flags = 0x02 | 0x04 | 0x10 | 0x20 | 0x40 | 0x80  # LinkInfo, Name, WorkingDir, Arguments, IconLocation, Unicode
    kop = struct.pack("<I16sIIQQQIiIHHII", 0x4C,
                      bytes.fromhex("0114020000000000c000000000000046"),
                      flags, 0x20, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0)
    assert len(kop) == 76
    basis = doel.encode("mbcs" if os.name == "nt" else "latin-1", "replace") + b"\0"
    basis_u = doel.encode("utf-16-le") + b"\0\0"
    volume = struct.pack("<IIII", 16, 3, 0, 16) + b"\0"   # vaste schijf, geen label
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


def bureaublad() -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            return os.path.expandvars(winreg.QueryValueEx(k, "Desktop")[0])
    except Exception:
        return os.path.join(os.path.expanduser("~"), "Desktop")


def maak_snelkoppeling(forceer=False):
    """Snelkoppeling met icoon op het bureaublad (alleen Windows). Geeft het pad terug."""
    if os.name != "nt":
        return None
    exe = sys.executable
    if exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
        exe = exe[:-10] + "pythonw.exe"
    script = os.path.abspath(__file__)
    map_ = os.path.dirname(os.path.dirname(script))
    icoon = os.path.join(os.path.dirname(script), "icoon.ico")
    pad = os.path.join(bureaublad(), "Rozengracht Inbox.lnk")
    if os.path.exists(pad) and not forceer:
        return pad
    try:
        with open(pad, "wb") as f:
            f.write(_lnk_bytes(exe, f'"{script}"', map_, icoon, "Rozengracht Inbox"))
        return pad
    except OSError:
        return None


def start():
    if al_actief():
        return
    threading.Thread(target=maak_snelkoppeling, daemon=True).start()
    global _SERVER
    srv = Server(Api())
    _SERVER = srv
    poort = srv.server_address[1]
    url = f"http://127.0.0.1:{poort}/index.html?t={srv.token}"
    with open(SLOT, "w", encoding="utf-8") as f:
        json.dump({"poort": poort, "token": srv.token, "url": url}, f)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    open_venster(url)
    # Achtergrond: zolang het programma ontgrendeld is, blijft het afmeldingen ophalen,
    # afmeldmails sturen en de mailbox scannen, ook als het venster dicht is.
    srv.laatst = time.time() + 60
    volgende_ronde = time.time() + 30
    volgende_scan = time.time() + 20
    while True:
        time.sleep(5)
        api = srv.api
        nu_ = time.time()
        if api.sleutel is None and nu_ - srv.laatst >= 300:
            break   # vergrendeld en geen venster open: stoppen
        if api.sleutel is None:
            continue
        try:
            if nu_ >= volgende_scan:
                volgende_scan = nu_ + 120
                with srv.lock:
                    api.scan_mailbox()
            if nu_ >= volgende_ronde and nu_ - srv.laatst > 60:
                # Geen venster open: zelf ophalen (het venster doet dit anders al)
                volgende_ronde = nu_ + int(api.cfg.get("interval_sec", 30))
                with srv.lock:
                    api.haal_op()
        except Exception:
            traceback.print_exc()
    srv.shutdown()
    try:
        os.remove(SLOT)
    except OSError:
        pass


if __name__ == "__main__":
    start()

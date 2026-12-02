"""Rozengracht Inbox - Windows-programma voor de balie.

Haalt versleutelde verzoeken op van de website, ontsleutelt ze alleen op deze pc,
en laat de balie ze afhandelen. Scherm = HTML (map ui), logica = Python.
"""
import os
import sys
import threading
import traceback

import webview

import crypto_kern
import logica
import opslag
from bron import ApiFout, DemoBron, WebsiteBron

VERSIE = "1.0.1"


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
            prive, _ = crypto_kern.maak_sleutelpaar(veilige_naam, ww, opslag.SLEUTELMAP)
            sleutel = crypto_kern.Sleutel(prive, ww)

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

            bron.registreer_sleutel(naam, sleutel.spki_b64)
            if modus == "demo":
                bron.voeg_voorbeelden_toe()

            self.cfg = {
                "naam": naam, "modus": modus, "site_url": url, "zout": zout,
                "token": kluis.dicht(token) if token else "",
                "privesleutel": prive, "kid": sleutel.kid,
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
        return {"ok": True}

    # ---------- verzoeken ----------
    def haal_op(self):
        if not self.bron:
            return {"fout": "Vergrendeld"}
        try:
            with self.lock:
                rijen = self.bron.items()
            uit = []
            for r in rijen:
                try:
                    g = self.sleutel.ontsleutel(r["payload"])
                except Exception:
                    g = None
                notities = []
                for n in r.get("notities") or []:
                    try:
                        tekst = self.sleutel.ontsleutel(n["envelop"]).get("tekst", "")
                    except Exception:
                        tekst = "(niet leesbaar met jouw sleutel)"
                    notities.append({"t": n["t"], "wie": n["wie"], "tekst": tekst})
                if g and r["kind"] == "afmelding" and not r.get("gemaild"):
                    self._afmeldmail(r, g)
                uit.append({
                    "id": r["id"], "created_at": r["created_at"], "kind": r["kind"],
                    "status": r["status"], "toegewezen": r.get("toegewezen"),
                    "in_behandeling_door": r.get("in_behandeling_door"),
                    "gemaild": r.get("gemaild"), "log": r.get("log") or [], "notities": notities,
                    "g": g, "uren_open": round(logica.uren_open(r), 1),
                    "laat": bool(g and r["kind"] == "afmelding" and logica.binnen_24_uur(g, r["created_at"])),
                    "wanneer": logica.mooie_datum(g) if g and r["kind"] == "afmelding" else "",
                })
            return {"items": uit, "te_lang_uur": self.cfg.get("te_lang_uur", 4),
                    "behandelaars": list(self.cfg.get("behandelaars", {}).keys())}
        except Exception as e:
            return fout(e)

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

    def demo_voorbeelden(self):
        if isinstance(self.bron, DemoBron):
            self.bron.voeg_voorbeelden_toe()
        return {"ok": True}


def start():
    api = Api()
    webview.create_window("Rozengracht Inbox", bron_pad("ui", "index.html"), js_api=api,
                          width=1320, height=840, min_size=(1100, 680), background_color="#F7F4EF")
    webview.start(private_mode=False, storage_path=os.path.join(opslag.MAP, "webview"))


if __name__ == "__main__":
    start()

"""Verbinding met de website (/api/inbox) of een lokale demo-database."""
import json
import os
import ssl
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

import crypto_kern


def nu() -> str:
    return datetime.now(timezone.utc).isoformat()


class ApiFout(Exception):
    pass


class WebsiteBron:
    def __init__(self, site_url: str, token: str):
        self.basis = site_url.rstrip("/") + "/api/inbox"
        self.token = token
        self.ctx = ssl.create_default_context()

    def _vraag(self, methode: str, pad: str, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.basis + pad, data=data, method=methode,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json",
                     "User-Agent": "RozengrachtInbox/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20, context=self.ctx) as r:
                tekst = r.read().decode()
                return json.loads(tekst) if tekst else {}
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise ApiFout("De website weigert de toegangscode (401). Controleer het API-token.")
            raise ApiFout(f"Website gaf fout {e.code}.")
        except urllib.error.URLError as e:
            raise ApiFout(f"Website niet bereikbaar: {e.reason}")

    def ping(self):
        return self._vraag("GET", "/ping")

    def items(self) -> list:
        return self._vraag("GET", "/items").get("items", [])

    def werk_bij(self, id_, velden: dict) -> dict:
        return self._vraag("PATCH", f"/items/{id_}", velden)

    def verwijder(self, id_):
        return self._vraag("DELETE", f"/items/{id_}")

    def voeg_item_toe(self, kind, payload, bron, extern_id=None):
        """Geeft True als het item is toegevoegd, False als het al bestond (409)."""
        body = {"kind": kind, "payload": payload, "bron": bron}
        if extern_id:
            body["extern_id"] = extern_id
        try:
            self._vraag("POST", "/items", body)
            return True
        except ApiFout as e:
            if "409" in str(e):
                return False
            raise

    def sleutels(self) -> list:
        return self._vraag("GET", "/keys").get("keys", [])

    def registreer_sleutel(self, naam: str, spki: str) -> str:
        return self._vraag("POST", "/keys", {"naam": naam, "spki": spki})["kid"]

    def zet_sleutel(self, kid: str, actief: bool):
        return self._vraag("PATCH", f"/keys/{kid}", {"actief": actief})

    # berichten en herinneringen
    def berichten(self) -> list:
        return self._vraag("GET", "/berichten").get("berichten", [])

    def stuur_bericht(self, data: dict) -> dict:
        return self._vraag("POST", "/berichten", data)

    def werk_bericht_bij(self, id_, velden: dict):
        return self._vraag("PATCH", f"/berichten/{id_}", velden)

    def verwijder_bericht(self, id_):
        return self._vraag("DELETE", f"/berichten/{id_}")

    # afwezigheid (vakantie, cursus, vrij) van collega's
    def afwezigheid(self) -> list:
        try:
            return self._vraag("GET", "/afwezigheid").get("afwezigheid", [])
        except ApiFout as e:
            if "404" in str(e):
                raise ApiFout("De website kent de afwezigheidslijst nog niet. Werk de plugin Rozengracht Inbox op de website bij naar versie 1.1.0.")
            raise

    def voeg_afwezigheid_toe(self, data: dict) -> dict:
        return self._vraag("POST", "/afwezigheid", data)

    def verwijder_afwezigheid(self, id_):
        return self._vraag("DELETE", f"/afwezigheid/{id_}")


class DemoBron:
    """Bootst de website-API na in een lokaal bestand. Handig om te oefenen."""

    def __init__(self, pad: str):
        self.pad = pad
        if not os.path.exists(pad):
            self._schrijf({"items": [], "keys": []})

    def _lees(self):
        with open(self.pad, encoding="utf-8") as f:
            return json.load(f)

    def _schrijf(self, d):
        with open(self.pad, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, ensure_ascii=False)

    def ping(self):
        return {"ok": True}

    def items(self):
        d = self._lees()
        return sorted(d["items"], key=lambda r: r["created_at"], reverse=True)

    def werk_bij(self, id_, velden):
        d = self._lees()
        for r in d["items"]:
            if r["id"] == id_:
                for k in ("status", "toegewezen", "in_behandeling_door", "gemaild"):
                    if k in velden:
                        r[k] = velden[k]
                if "log_add" in velden:
                    r["log"].append({"t": nu(), **velden["log_add"]})
                if "notitie_add" in velden:
                    r["notities"].append({"t": nu(), **velden["notitie_add"]})
                r["updated_at"] = nu()
                self._schrijf(d)
                return r
        raise ApiFout("Item niet gevonden")

    def verwijder(self, id_):
        d = self._lees()
        d["items"] = [r for r in d["items"] if r["id"] != id_]
        self._schrijf(d)
        return {"ok": True}

    def sleutels(self):
        return self._lees()["keys"]

    def registreer_sleutel(self, naam, spki):
        d = self._lees()
        kid = crypto_kern.key_id(crypto_kern.b64d(spki))
        d["keys"] = [k for k in d["keys"] if k["kid"] != kid]
        d["keys"].append({"kid": kid, "naam": naam, "spki": spki, "actief": True, "created_at": nu()})
        self._schrijf(d)
        return kid

    def zet_sleutel(self, kid, actief):
        d = self._lees()
        for k in d["keys"]:
            if k["kid"] == kid:
                k["actief"] = actief
        self._schrijf(d)
        return {"ok": True}

    def voeg_item_toe(self, kind, payload, bron, extern_id=None):
        d = self._lees()
        if extern_id and any(r.get("extern_id") == extern_id for r in d["items"]):
            return False
        t = nu()
        tekst = {"email": "Ontvangen per e-mail (versleuteld)", "balie": "Ingevoerd aan de balie (versleuteld)"}.get(bron, "Ontvangen")
        d["items"].append({"id": str(uuid.uuid4()), "created_at": t, "updated_at": t, "kind": kind, "payload": payload,
                           "status": "nieuw", "toegewezen": None, "in_behandeling_door": None, "gemaild": False,
                           "bron": bron, "extern_id": extern_id,
                           "log": [{"t": t, "wie": "e-mail" if bron == "email" else bron, "tekst": tekst}], "notities": []})
        self._schrijf(d)
        return True

    def berichten(self):
        return sorted(self._lees().get("berichten", []), key=lambda b: b["created_at"], reverse=True)

    def stuur_bericht(self, data):
        d = self._lees()
        b = {"id": str(uuid.uuid4()), "created_at": nu(), "van": data["van"], "aan": data["aan"],
             "envelop": data["envelop"], "item_id": data.get("item_id"), "herinner_op": data.get("herinner_op"),
             "gelezen_door": [], "klaar": False}
        d.setdefault("berichten", []).append(b)
        self._schrijf(d)
        return {"bericht": b}

    def werk_bericht_bij(self, id_, velden):
        d = self._lees()
        for b in d.get("berichten", []):
            if b["id"] == id_:
                if velden.get("gelezen_add") and velden["gelezen_add"] not in b["gelezen_door"]:
                    b["gelezen_door"].append(velden["gelezen_add"])
                if "klaar" in velden:
                    b["klaar"] = bool(velden["klaar"])
                self._schrijf(d)
                return {"bericht": b}
        raise ApiFout("Bericht niet gevonden")

    def verwijder_bericht(self, id_):
        d = self._lees()
        d["berichten"] = [b for b in d.get("berichten", []) if b["id"] != id_]
        self._schrijf(d)
        return {"ok": True}

    def afwezigheid(self):
        return sorted(self._lees().get("afwezigheid", []), key=lambda a: (a["van"], a["persoon"]))

    def voeg_afwezigheid_toe(self, data):
        d = self._lees()
        a = {"id": str(uuid.uuid4()), "created_at": nu(), **{k: data.get(k) for k in ("persoon", "soort", "van", "tot", "opmerking", "door")}}
        d.setdefault("afwezigheid", []).append(a)
        self._schrijf(d)
        return {"afwezigheid": a}

    def verwijder_afwezigheid(self, id_):
        d = self._lees()
        d["afwezigheid"] = [a for a in d.get("afwezigheid", []) if a["id"] != id_]
        self._schrijf(d)
        return {"ok": True}

    # Alleen in demo: doen alsof iemand het formulier op de site invult.
    def voeg_voorbeelden_toe(self, aantal_afmelding_behandelaar: str = "Frank Pietersma"):
        d = self._lees()
        spkis = [k["spki"] for k in d["keys"] if k["actief"]]
        morgen = datetime.now() + timedelta(days=1)
        voorbeelden = [
            ("terugbel", {"type": "terugbel", "naam": "Jan de Vries", "telefoon": "06-12345678",
                          "email": "", "bereikbaar": "Doordeweeks na 15:00", "onderwerp": "nieuwe_klacht",
                          "behandelaar": "", "verwijzing": "nee", "bericht": ""}, 50),
            ("vraag", {"type": "vraag", "naam": "Petra Hoekstra", "telefoon": "06-23456789",
                       "email": "petra@voorbeeld.nl", "behandelaar": "",
                       "bericht": "Hoi, ik ben juf op De Wilgen en heb sinds mijn knieoperatie in het MCL vorige maand veel last na een dag voor de klas staan. Wordt dry needling vergoed vanuit mijn aanvullende verzekering bij Zilveren Kruis? Groet, Petra Hoekstra, 06-23456789"}, 140),
            ("afmelding", {"type": "afmelding", "naam": "Sjoerd Bakker", "telefoon": "06-87654321",
                           "behandelaar": aantal_afmelding_behandelaar,
                           "afspraak_datum": morgen.strftime("%Y-%m-%d"), "afspraak_tijd": "10:30",
                           "reden_categorie": "ziek", "bericht": "Ik heb griep, sorry!"}, 5),
            ("terugbel", {"type": "terugbel", "naam": "Klaas Terpstra", "telefoon": "06-45678901",
                          "email": "", "bereikbaar": "Altijd", "onderwerp": "na_operatie",
                          "behandelaar": "", "verwijzing": "ja", "bericht": ""}, 60 * 22),
        ]
        for kind, g, minuten_geleden in voorbeelden:
            t = (datetime.now(timezone.utc) - timedelta(minutes=minuten_geleden)).isoformat()
            d["items"].append({
                "id": str(uuid.uuid4()), "created_at": t, "updated_at": t, "kind": kind,
                "payload": crypto_kern.versleutel(g, spkis), "status": "nieuw", "toegewezen": None,
                "in_behandeling_door": None, "gemaild": False,
                "log": [{"t": t, "wie": "website", "tekst": "Ontvangen via website (versleuteld)"}],
                "notities": []})
        self._schrijf(d)

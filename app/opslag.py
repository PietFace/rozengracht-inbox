"""Instellingen en geheimen op de pc.

- Map: %APPDATA%\\RozengrachtInbox (Windows) of ~/.rozengracht-inbox
- Geheimen (API-token, SMTP-wachtwoord) worden versleuteld met een sleutel
  die uit het wachtwoord van de gebruiker wordt afgeleid (PBKDF2 + AES-GCM).
"""
import base64
import json
import os

import hashlib

from crypto_kern import AESGCM

if os.name == "nt":
    MAP = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "RozengrachtInbox")
else:
    MAP = os.path.join(os.path.expanduser("~"), ".rozengracht-inbox")
os.makedirs(MAP, exist_ok=True)
CONFIG = os.path.join(MAP, "config.json")
SLEUTELMAP = os.path.join(MAP, "sleutels")


def laad() -> dict | None:
    if not os.path.exists(CONFIG):
        return None
    with open(CONFIG, encoding="utf-8") as f:
        return json.load(f)


def bewaar(cfg: dict) -> None:
    tmp = CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, CONFIG)


def _kluissleutel(wachtwoord: str, zout: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", wachtwoord.encode("utf-8"), zout, 600_000, 32)


class Kluis:
    """Versleutelt kleine geheimen met het wachtwoord van de gebruiker."""

    def __init__(self, wachtwoord: str, zout_b64: str):
        self._k = AESGCM(_kluissleutel(wachtwoord, base64.b64decode(zout_b64)))

    @classmethod
    def met_sleutel(cls, sleutel: bytes) -> "Kluis":
        """Kluis met een gedeelde 32-byte sleutel (de pc-sleutel), niet met een wachtwoord."""
        k = cls.__new__(cls)
        k._k = AESGCM(sleutel)
        return k

    @staticmethod
    def nieuw_zout() -> str:
        return base64.b64encode(os.urandom(16)).decode()

    def dicht(self, tekst: str) -> str:
        iv = os.urandom(12)
        return base64.b64encode(iv + self._k.encrypt(iv, tekst.encode(), None)).decode()

    def open(self, blob: str) -> str:
        if not blob:
            return ""
        raw = base64.b64decode(blob)
        return self._k.decrypt(raw[:12], raw[12:], None).decode()

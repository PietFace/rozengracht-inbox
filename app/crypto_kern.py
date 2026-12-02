"""Versleuteling voor Rozengracht Inbox.

Formaat (identiek aan wat de website in de browser maakt met Web Crypto):
  - per verzoek een willekeurige AES-256-GCM-sleutel
  - die sleutel wordt per ontvanger versleuteld met RSA-OAEP (SHA-256)
  - envelop: {"v":1, "keys": {kid: b64}, "iv": b64, "ct": b64}
"""
import base64
import hashlib
import json
import os

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def b64e(b: bytes) -> str:
    return base64.b64encode(b).decode()


def b64d(s: str) -> bytes:
    return base64.b64decode(s)


def key_id(spki_der: bytes) -> str:
    """Korte, vaste naam voor een publieke sleutel."""
    return hashlib.sha256(spki_der).hexdigest()[:12]


def maak_sleutelpaar(naam: str, wachtwoord: str, map_: str) -> tuple[str, str]:
    """Maakt privésleutel (met wachtwoord) + publieke sleutel voor de website."""
    os.makedirs(map_, exist_ok=True)
    prive = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    pem = prive.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(wachtwoord.encode()),
    )
    spki = prive.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    prive_pad = os.path.join(map_, f"prive_{naam}.pem")
    publiek_pad = os.path.join(map_, f"publiek_{naam}.json")
    with open(prive_pad, "wb") as f:
        f.write(pem)
    with open(publiek_pad, "w", encoding="utf-8") as f:
        json.dump({"naam": naam, "kid": key_id(spki), "spki": b64e(spki)}, f, indent=2)
    return prive_pad, publiek_pad


class Sleutel:
    """Geladen privésleutel."""

    def __init__(self, pem_pad: str, wachtwoord: str):
        with open(pem_pad, "rb") as f:
            self._prive = serialization.load_pem_private_key(f.read(), wachtwoord.encode())
        spki = self._prive.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        self.kid = key_id(spki)
        self.spki_b64 = b64e(spki)

    def ontsleutel(self, envelop: dict) -> dict:
        ingepakt = envelop["keys"].get(self.kid)
        if ingepakt is None:
            raise PermissionError("Dit verzoek is niet voor deze sleutel versleuteld.")
        aes = self._prive.decrypt(b64d(ingepakt), OAEP)
        platte = AESGCM(aes).decrypt(b64d(envelop["iv"]), b64d(envelop["ct"]), None)
        return json.loads(platte.decode("utf-8"))


def versleutel(gegevens: dict, ontvangers: list[str]) -> dict:
    """Doet wat de website doet. ontvangers = lijst base64-SPKI publieke sleutels."""
    aes = AESGCM.generate_key(bit_length=256)
    iv = os.urandom(12)
    ct = AESGCM(aes).encrypt(iv, json.dumps(gegevens, ensure_ascii=False).encode("utf-8"), None)
    keys = {}
    for spki_b64 in ontvangers:
        spki = b64d(spki_b64)
        pub = serialization.load_der_public_key(spki)
        keys[key_id(spki)] = b64e(pub.encrypt(aes, OAEP))
    return {"v": 1, "alg": "RSA-OAEP-256+A256GCM", "keys": keys, "iv": b64e(iv), "ct": b64e(ct)}

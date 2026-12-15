"""Versleuteling voor Rozengracht Inbox, zonder externe bibliotheken.

Alleen de standaardbibliotheek van Python (die officieel ondertekend is), zodat
Smart App Control van Windows niets blokkeert.

Formaat (identiek aan wat de website in de browser maakt met Web Crypto):
  - per verzoek een willekeurige AES-256-GCM-sleutel en een IV van 12 bytes
  - die sleutel wordt per ontvanger versleuteld met RSA-OAEP (SHA-256, MGF1-SHA-256)
  - envelop: {"v":1, "alg":"RSA-OAEP-256+A256GCM", "keys": {kid: b64}, "iv": b64, "ct": b64}
  - kid = eerste 12 hex-tekens van SHA-256 over de DER-bytes van de publieke sleutel (SPKI)
"""
import base64
import hashlib
import hmac
import json
import os
import secrets

ALG = "RSA-OAEP-256+A256GCM"


def b64e(b: bytes) -> str:
    return base64.b64encode(b).decode()


def b64d(s: str) -> bytes:
    return base64.b64decode(s)


def key_id(spki_der: bytes) -> str:
    return hashlib.sha256(spki_der).hexdigest()[:12]


# =====================================================================
# AES-256 (FIPS 197) en GCM (NIST SP 800-38D)
# =====================================================================
_SBOX = bytes.fromhex(
    "637c777bf26b6fc53001672bfed7ab76ca82c97dfa5947f0add4a2af9ca472c0"
    "b7fd9326363ff7cc34a5e5f171d8311504c723c31896059a071280e2eb27b275"
    "09832c1a1b6e5aa0523bd6b329e32f8453d100ed20fcb15b6acbbe394a4c58cf"
    "d0efaafb434d338545f9027f503c9fa851a3408f929d38f5bcb6da2110fff3d2"
    "cd0c13ec5f974417c4a77e3d645d197360814fdc222a908846eeb814de5e0bdb"
    "e0323a0a4906245cc2d3ac629195e479e7c8376d8dd54ea96c56f4ea657aae08"
    "ba78252e1ca6b4c6e8dd741f4bbd8b8a703eb5664803f60e613557b986c11d9e"
    "e1f8981169d98e949b1e87e9ce5528df8ca1890dbfe6426841992d0fb054bb16")
_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40]


def _xt(a):
    a <<= 1
    return (a ^ 0x11B) if a & 0x100 else a


# T-tabellen voor snelheid (rondes als 32-bit woorden)
_T0, _T1, _T2, _T3 = [], [], [], []
for _x in range(256):
    _s = _SBOX[_x]
    _s2 = _xt(_s)
    _s3 = _s2 ^ _s
    _w = (_s2 << 24) | (_s << 16) | (_s << 8) | _s3
    _T0.append(_w)
    _T1.append(((_w >> 8) | (_w << 24)) & 0xFFFFFFFF)
    _T2.append(((_w >> 16) | (_w << 16)) & 0xFFFFFFFF)
    _T3.append(((_w >> 24) | (_w << 8)) & 0xFFFFFFFF)


class _AES256:
    def __init__(self, key: bytes):
        if len(key) != 32:
            raise ValueError("AES-256 vereist een sleutel van 32 bytes")
        w = [int.from_bytes(key[i:i + 4], "big") for i in range(0, 32, 4)]
        for i in range(8, 60):
            t = w[i - 1]
            if i % 8 == 0:
                t = ((t << 8) | (t >> 24)) & 0xFFFFFFFF
                t = (_SBOX[t >> 24] << 24) | (_SBOX[(t >> 16) & 255] << 16) | (_SBOX[(t >> 8) & 255] << 8) | _SBOX[t & 255]
                t ^= _RCON[i // 8 - 1] << 24
            elif i % 8 == 4:
                t = (_SBOX[t >> 24] << 24) | (_SBOX[(t >> 16) & 255] << 16) | (_SBOX[(t >> 8) & 255] << 8) | _SBOX[t & 255]
            w.append(w[i - 8] ^ t)
        self.rk = w

    def encrypt_block(self, blok: bytes) -> bytes:
        rk = self.rk
        s0 = int.from_bytes(blok[0:4], "big") ^ rk[0]
        s1 = int.from_bytes(blok[4:8], "big") ^ rk[1]
        s2 = int.from_bytes(blok[8:12], "big") ^ rk[2]
        s3 = int.from_bytes(blok[12:16], "big") ^ rk[3]
        T0, T1, T2, T3 = _T0, _T1, _T2, _T3
        for r in range(1, 14):
            k = 4 * r
            t0 = T0[s0 >> 24] ^ T1[(s1 >> 16) & 255] ^ T2[(s2 >> 8) & 255] ^ T3[s3 & 255] ^ rk[k]
            t1 = T0[s1 >> 24] ^ T1[(s2 >> 16) & 255] ^ T2[(s3 >> 8) & 255] ^ T3[s0 & 255] ^ rk[k + 1]
            t2 = T0[s2 >> 24] ^ T1[(s3 >> 16) & 255] ^ T2[(s0 >> 8) & 255] ^ T3[s1 & 255] ^ rk[k + 2]
            t3 = T0[s3 >> 24] ^ T1[(s0 >> 16) & 255] ^ T2[(s1 >> 8) & 255] ^ T3[s2 & 255] ^ rk[k + 3]
            s0, s1, s2, s3 = t0, t1, t2, t3
        S = _SBOX
        out = bytearray(16)
        for i, (a, b, c, d) in enumerate(((s0, s1, s2, s3), (s1, s2, s3, s0), (s2, s3, s0, s1), (s3, s0, s1, s2))):
            v = ((S[a >> 24] << 24) | (S[(b >> 16) & 255] << 16) | (S[(c >> 8) & 255] << 8) | S[d & 255]) ^ rk[56 + i]
            out[4 * i:4 * i + 4] = v.to_bytes(4, "big")
        return bytes(out)


_R = 0xE1 << 120


def _gmul(x: int, y: int) -> int:
    z = 0
    v = y
    for i in range(127, -1, -1):
        if (x >> i) & 1:
            z ^= v
        v = (v >> 1) ^ _R if v & 1 else v >> 1
    return z


class _GHash:
    """GHASH met een tabel van 16 x 256 voor snelheid."""

    def __init__(self, h: int):
        # tabel[i][b] = (b << (8*(15-i))) * H
        self.tab = []
        for i in range(16):
            rij = [0] * 256
            basis = [_gmul(1 << (8 * (15 - i) + bit), h) for bit in range(8)]
            for b in range(1, 256):
                v = 0
                for bit in range(8):
                    if (b >> bit) & 1:
                        v ^= basis[bit]
                rij[b] = v
            self.tab.append(rij)

    def mul(self, x: int) -> int:
        z = 0
        tab = self.tab
        for i in range(16):
            z ^= tab[i][(x >> (8 * (15 - i))) & 255]
        return z

    def bereken(self, aad: bytes, ct: bytes) -> int:
        y = 0
        for data in (aad, ct):
            for i in range(0, len(data), 16):
                blok = data[i:i + 16].ljust(16, b"\0")
                y = self.mul(y ^ int.from_bytes(blok, "big"))
        lengtes = ((len(aad) * 8) << 64) | (len(ct) * 8)
        return self.mul(y ^ lengtes)


class AESGCM:
    """Zelfde gedrag als cryptography's AESGCM: ciphertext met 16-byte tag erachter."""

    _ghash_cache: dict = {}

    def __init__(self, key: bytes):
        self.aes = _AES256(key)
        h = int.from_bytes(self.aes.encrypt_block(b"\0" * 16), "big")
        self.ghash = _GHash(h)

    @staticmethod
    def generate_key(bit_length: int = 256) -> bytes:
        return secrets.token_bytes(bit_length // 8)

    def _ctr(self, j0: bytes, data: bytes) -> bytes:
        teller = int.from_bytes(j0[12:], "big")
        prefix = j0[:12]
        out = bytearray(len(data))
        for i in range(0, len(data), 16):
            teller = (teller + 1) & 0xFFFFFFFF
            ks = self.aes.encrypt_block(prefix + teller.to_bytes(4, "big"))
            blok = data[i:i + 16]
            for j in range(len(blok)):
                out[i + j] = blok[j] ^ ks[j]
        return bytes(out)

    def encrypt(self, iv: bytes, data: bytes, aad) -> bytes:
        if len(iv) != 12:
            raise ValueError("IV moet 12 bytes zijn")
        aad = aad or b""
        j0 = iv + b"\0\0\0\1"
        ct = self._ctr(j0, data)
        s = self.ghash.bereken(aad, ct)
        tag = (int.from_bytes(self.aes.encrypt_block(j0), "big") ^ s).to_bytes(16, "big")
        return ct + tag

    def decrypt(self, iv: bytes, data: bytes, aad) -> bytes:
        if len(iv) != 12 or len(data) < 16:
            raise ValueError("Ongeldige versleutelde gegevens")
        aad = aad or b""
        ct, tag = data[:-16], data[-16:]
        j0 = iv + b"\0\0\0\1"
        s = self.ghash.bereken(aad, ct)
        verwacht = (int.from_bytes(self.aes.encrypt_block(j0), "big") ^ s).to_bytes(16, "big")
        if not hmac.compare_digest(tag, verwacht):
            raise ValueError("Gegevens zijn beschadigd of de sleutel klopt niet")
        return self._ctr(j0, ct)


# =====================================================================
# RSA met OAEP (RFC 8017), SHA-256 en MGF1-SHA-256
# =====================================================================
_KLEINE_PRIEMEN = [p for p in range(3, 2000, 2) if all(p % d for d in range(3, int(p ** 0.5) + 1, 2))]


def _is_priem(n: int, rondes: int = 40) -> bool:
    if n < 2:
        return False
    for p in _KLEINE_PRIEMEN:
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for _ in range(rondes):
        a = secrets.randbelow(n - 3) + 2
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _priem(bits: int, e: int) -> int:
    while True:
        p = secrets.randbits(bits) | (3 << (bits - 2)) | 1
        if p % e != 1 and _is_priem(p):
            return p


def _mgf1(seed: bytes, lengte: int) -> bytes:
    out = b""
    teller = 0
    while len(out) < lengte:
        out += hashlib.sha256(seed + teller.to_bytes(4, "big")).digest()
        teller += 1
    return out[:lengte]


def _xor(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


_LHASH = hashlib.sha256(b"").digest()


def oaep_encrypt(n: int, e: int, bericht: bytes) -> bytes:
    k = (n.bit_length() + 7) // 8
    hlen = 32
    if len(bericht) > k - 2 * hlen - 2:
        raise ValueError("Bericht te lang voor RSA-OAEP")
    db = _LHASH + b"\0" * (k - len(bericht) - 2 * hlen - 2) + b"\1" + bericht
    seed = secrets.token_bytes(hlen)
    masked_db = _xor(db, _mgf1(seed, k - hlen - 1))
    masked_seed = _xor(seed, _mgf1(masked_db, hlen))
    em = b"\0" + masked_seed + masked_db
    return pow(int.from_bytes(em, "big"), e, n).to_bytes(k, "big")


# --- DER (alleen wat nodig is voor RSA-sleutels) ---
def _der_len(n: int) -> bytes:
    if n < 128:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _der(tag: int, inhoud: bytes) -> bytes:
    return bytes([tag]) + _der_len(len(inhoud)) + inhoud


def _der_int(x: int) -> bytes:
    b = x.to_bytes((x.bit_length() + 8) // 8, "big")  # altijd een 0-byte erbij als het hoogste bit gezet is
    return _der(0x02, b)


_RSA_ALG_ID = bytes.fromhex("300d06092a864886f70d0101010500")


def spki_der(n: int, e: int) -> bytes:
    rsa_pub = _der(0x30, _der_int(n) + _der_int(e))
    return _der(0x30, _RSA_ALG_ID + _der(0x03, b"\0" + rsa_pub))


def _lees(data: bytes, pos: int):
    tag = data[pos]
    lengte = data[pos + 1]
    pos += 2
    if lengte & 0x80:
        nb = lengte & 0x7F
        lengte = int.from_bytes(data[pos:pos + nb], "big")
        pos += nb
    return tag, data[pos:pos + lengte], pos + lengte


def parse_spki(der: bytes) -> tuple[int, int]:
    tag, spki, _ = _lees(der, 0)
    if tag != 0x30:
        raise ValueError("Geen geldige publieke sleutel")
    tag, alg, pos = _lees(spki, 0)
    if alg[:11] != _RSA_ALG_ID[2:13]:
        raise ValueError("Geen RSA-sleutel")
    tag, bits, _ = _lees(spki, pos)
    if tag != 0x03 or bits[0] != 0:
        raise ValueError("Ongeldige publieke sleutel")
    tag, rsa, _ = _lees(bits[1:], 0)
    tag, n_b, pos = _lees(rsa, 0)
    tag, e_b, _ = _lees(rsa, pos)
    return int.from_bytes(n_b, "big"), int.from_bytes(e_b, "big")


# =====================================================================
# Privésleutel op schijf: versleuteld met het wachtwoord
# =====================================================================
PBKDF2_RONDES = 600_000


def _wachtwoordsleutel(wachtwoord: str, zout: bytes, rondes: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", wachtwoord.encode("utf-8"), zout, rondes, 32)


def maak_sleutelpaar(naam: str, wachtwoord: str, map_: str) -> tuple[str, str]:
    """Maakt een RSA-3072-sleutelpaar. De privésleutel wordt met het wachtwoord versleuteld opgeslagen."""
    os.makedirs(map_, exist_ok=True)
    e = 65537
    while True:
        p = _priem(1536, e)
        q = _priem(1536, e)
        n = p * q
        if p != q and n.bit_length() == 3072:
            break
    if p < q:
        p, q = q, p
    from math import lcm
    d = pow(e, -1, lcm(p - 1, q - 1))
    geheim = {"n": hex(n), "e": e, "d": hex(d), "p": hex(p), "q": hex(q),
              "dp": hex(d % (p - 1)), "dq": hex(d % (q - 1)), "qi": hex(pow(q, -1, p))}
    zout = secrets.token_bytes(16)
    iv = secrets.token_bytes(12)
    ks = _wachtwoordsleutel(wachtwoord, zout, PBKDF2_RONDES)
    ct = AESGCM(ks).encrypt(iv, json.dumps(geheim).encode(), None)
    spki = spki_der(n, e)
    prive_pad = os.path.join(map_, f"prive_{naam}.json")
    with open(prive_pad, "w", encoding="utf-8") as f:
        json.dump({"formaat": "rozengracht-inbox-sleutel-1", "kid": key_id(spki), "spki": b64e(spki),
                   "kdf": "pbkdf2-sha256", "rondes": PBKDF2_RONDES, "zout": b64e(zout),
                   "iv": b64e(iv), "ct": b64e(ct)}, f, indent=2)
    return prive_pad, b64e(spki)


def wijzig_sleutel_wachtwoord(pad: str, oud: str, nieuw: str) -> None:
    """Zet de privésleutel om naar een nieuw wachtwoord. Het sleutelpaar zelf blijft gelijk."""
    with open(pad, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("formaat") != "rozengracht-inbox-sleutel-1":
        raise ValueError("Onbekend sleutelformaat.")
    ks = _wachtwoordsleutel(oud, b64d(data["zout"]), int(data["rondes"]))
    try:
        geheim = AESGCM(ks).decrypt(b64d(data["iv"]), b64d(data["ct"]), None)
    except Exception:
        raise ValueError("Onjuist wachtwoord")
    zout = secrets.token_bytes(16)
    iv = secrets.token_bytes(12)
    ct = AESGCM(_wachtwoordsleutel(nieuw, zout, PBKDF2_RONDES)).encrypt(iv, geheim, None)
    data.update({"rondes": PBKDF2_RONDES, "zout": b64e(zout), "iv": b64e(iv), "ct": b64e(ct)})
    tmp = pad + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, pad)


class Sleutel:
    """Geladen privésleutel."""

    def __init__(self, pad: str, wachtwoord: str):
        with open(pad, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("formaat") != "rozengracht-inbox-sleutel-1":
            raise ValueError("Onbekend sleutelformaat. Maak een nieuwe sleutel aan.")
        ks = _wachtwoordsleutel(wachtwoord, b64d(data["zout"]), int(data["rondes"]))
        try:
            g = json.loads(AESGCM(ks).decrypt(b64d(data["iv"]), b64d(data["ct"]), None))
        except Exception:
            raise ValueError("Onjuist wachtwoord")
        self._n, self._e = int(g["n"], 16), int(g["e"])
        self._p, self._q = int(g["p"], 16), int(g["q"], 16)
        self._dp, self._dq, self._qi = int(g["dp"], 16), int(g["dq"], 16), int(g["qi"], 16)
        self.spki_b64 = data["spki"]
        self.kid = key_id(b64d(self.spki_b64))
        self._k = (self._n.bit_length() + 7) // 8

    def _rsa_ontsleutel(self, c: bytes) -> bytes:
        k, hlen = self._k, 32
        if len(c) != k:
            raise ValueError("Ongeldige RSA-gegevens")
        ci = int.from_bytes(c, "big")
        m1 = pow(ci, self._dp, self._p)
        m2 = pow(ci, self._dq, self._q)
        h = (self._qi * (m1 - m2)) % self._p
        em = (m2 + h * self._q).to_bytes(k, "big")
        masked_seed, masked_db = em[1:1 + hlen], em[1 + hlen:]
        seed = _xor(masked_seed, _mgf1(masked_db, hlen))
        db = _xor(masked_db, _mgf1(seed, k - hlen - 1))
        rest = db[hlen:].lstrip(b"\0")
        if em[0] != 0 or not hmac.compare_digest(db[:hlen], _LHASH) or not rest or rest[0] != 1:
            raise ValueError("Ontsleutelen mislukt")
        return rest[1:]

    def ontsleutel(self, envelop: dict) -> dict:
        ingepakt = envelop["keys"].get(self.kid)
        if ingepakt is None:
            raise PermissionError("Dit verzoek is niet voor deze sleutel versleuteld.")
        aes = self._rsa_ontsleutel(b64d(ingepakt))
        platte = AESGCM(aes).decrypt(b64d(envelop["iv"]), b64d(envelop["ct"]), None)
        return json.loads(platte.decode("utf-8"))


def versleutel(gegevens: dict, ontvangers: list[str]) -> dict:
    """Doet wat de website doet. ontvangers = lijst base64-SPKI publieke sleutels."""
    aes = AESGCM.generate_key(256)
    iv = secrets.token_bytes(12)
    ct = AESGCM(aes).encrypt(iv, json.dumps(gegevens, ensure_ascii=False).encode("utf-8"), None)
    keys = {}
    for spki_b64 in ontvangers:
        spki = b64d(spki_b64)
        n, e = parse_spki(spki)
        keys[key_id(spki)] = b64e(oaep_encrypt(n, e, aes))
    return {"v": 1, "alg": ALG, "keys": keys, "iv": b64e(iv), "ct": b64e(ct)}

"""Leest de mailbox (IMAP) en herkent afmeldingen.

- Alleen lezen: mails blijven in de mailbox staan en worden niet als gelezen gemarkeerd (BODY.PEEK).
- Herkennen, datum, tijd en behandelaar halen gebeurt op deze pc, zonder AI.
- Een herkende afmelding wordt door main.py versleuteld als item op de website gezet.
"""
import email
import hashlib
import imaplib
import re
import ssl
from datetime import date, datetime, timedelta
from email.header import decode_header, make_header
from email.utils import getaddresses, parsedate_to_datetime
from html import unescape

DAGEN = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
MAANDEN = {m: i + 1 for i, m in enumerate(["januari", "februari", "maart", "april", "mei", "juni", "juli",
                                          "augustus", "september", "oktober", "november", "december"])}
MAANDEN.update({"jan": 1, "feb": 2, "mrt": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9,
                "okt": 10, "nov": 11, "dec": 12})
UREN = {"een": 1, "één": 1, "twee": 2, "drie": 3, "vier": 4, "vijf": 5, "zes": 6, "zeven": 7, "acht": 8,
        "negen": 9, "tien": 10, "elf": 11, "twaalf": 12}

STERK = [r"af\s?(?:te\s)?meld", r"af\s?(?:te\s)?zeg", r"annuleer", r"annuler", r"cancel", r"kan\s+(?:\w+\s+){0,3}niet\s+(?:\w+\s+){0,2}komen",
         r"kom\s+(?:\w+\s+){0,3}niet", r"niet\s+(?:\w+\s+){0,2}komen", r"verhinderd", r"verzet(?:ten)?\b", r"verplaats",
         r"(?:moet|wil)\s+(?:\w+\s+){0,3}(?:afspraak\s+)?(?:afzeggen|afmelden|verzetten)", r"lukt\s+(?:\w+\s+){0,3}niet"]
AFSPRAAK = [r"afspraak", r"behandeling", r"\bom\s+\d", r"\d{1,2}[:.]\d{2}", r"morgen", r"vandaag", r"overmorgen",
            r"maandag|dinsdag|woensdag|donderdag|vrijdag|zaterdag", r"training", r"sessie"]
GEEN_AFZENDER = [r"noreply", r"no-reply", r"donotreply", r"mailer-daemon", r"postmaster", r"nieuwsbrief", r"newsletter"]
GEEN_INHOUD = [r"nieuwsbrief", r"newsletter", r"unsubscribe", r"uitschrijven", r"factuur", r"invoice", r"bestelling", r"webinar"]


def _dec(waarde) -> str:
    try:
        return str(make_header(decode_header(waarde or "")))
    except Exception:
        return waarde or ""


def _tekst(bericht) -> str:
    plat, html = [], []
    for deel in bericht.walk() if bericht.is_multipart() else [bericht]:
        if deel.get_content_maintype() == "multipart" or deel.get("Content-Disposition", "").startswith("attachment"):
            continue
        try:
            inhoud = deel.get_payload(decode=True)
            if inhoud is None:
                continue
            t = inhoud.decode(deel.get_content_charset() or "utf-8", "replace")
        except Exception:
            continue
        (plat if deel.get_content_type() == "text/plain" else html if deel.get_content_type() == "text/html" else []).append(t)
    if plat:
        tekst = "\n".join(plat)
    else:
        tekst = re.sub(r"(?is)<(script|style).*?</\1>", " ", "\n".join(html))
        tekst = unescape(re.sub(r"(?s)<br\s*/?>|</p>", "\n", tekst))
        tekst = re.sub(r"<[^>]+>", " ", tekst)
    # geciteerde eerdere mails en handtekening-ruis eraf
    regels = []
    for r in tekst.splitlines():
        if r.strip().startswith(">") or re.match(r"\s*(Op .+ schreef|On .+ wrote|-----Original|Van:\s|From:\s)", r):
            break
        regels.append(r)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(regels)).strip()


def is_afmelding(onderwerp: str, tekst: str, van: str) -> bool:
    alles = f"{onderwerp}\n{tekst}".lower()
    if any(re.search(p, (van or "").lower()) for p in GEEN_AFZENDER):
        return False
    if any(re.search(p, alles) for p in GEEN_INHOUD):
        return False
    sterk = any(re.search(p, alles) for p in STERK)
    context = any(re.search(p, alles) for p in AFSPRAAK)
    return sterk and context


def _volgende_weekdag(basis: date, dag: int) -> date:
    delta = (dag - basis.weekday()) % 7
    return basis + timedelta(days=delta or 7)


def lees_datum(tekst: str, basis: date) -> str:
    t = re.sub(r"goede?n?\s*morgen", " ", tekst.lower())
    if re.search(r"\bovermorgen\b", t):
        return (basis + timedelta(days=2)).isoformat()
    if re.search(r"\bmorgen\b", t):
        return (basis + timedelta(days=1)).isoformat()
    if re.search(r"\bvandaag\b|\bvanmiddag\b|\bvanochtend\b|\bvanmorgen\b|\bstraks\b", t):
        return basis.isoformat()
    m = re.search(r"\b(\d{1,2})\s+(" + "|".join(sorted(MAANDEN, key=len, reverse=True)) + r")\.?\b(?:\s+(\d{4}))?", t)
    if m:
        jaar = int(m.group(3)) if m.group(3) else basis.year
        try:
            d = date(jaar, MAANDEN[m.group(2)], int(m.group(1)))
            if not m.group(3) and d < basis - timedelta(days=60):
                d = d.replace(year=d.year + 1)
            return d.isoformat()
        except ValueError:
            pass
    m = re.search(r"\b(\d{1,2})[-/](\d{1,2})(?:[-/](\d{2,4}))?\b", t)
    if m:
        jaar = int(m.group(3)) if m.group(3) else basis.year
        if jaar < 100:
            jaar += 2000
        try:
            d = date(jaar, int(m.group(2)), int(m.group(1)))
            if not m.group(3) and d < basis - timedelta(days=60):
                d = d.replace(year=d.year + 1)
            return d.isoformat()
        except ValueError:
            pass
    for i, dag in enumerate(DAGEN):
        if re.search(r"\b" + dag + r"\b", t):
            if i == basis.weekday() and re.search(r"\bdeze\s+" + dag + r"|\bvandaag\b", t):
                return basis.isoformat()
            return _volgende_weekdag(basis, i).isoformat() if i != basis.weekday() else basis.isoformat()
    return ""


def lees_tijd(tekst: str) -> str:
    t = tekst.lower()
    m = re.search(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b(?!\s*(?:-|euro|€))", t)
    if m:
        return f"{int(m.group(1)):02d}:{m.group(2)}"
    m = re.search(r"\bhalf\s+(\d{1,2}|" + "|".join(UREN) + r")\b", t)
    if m:
        u = int(m.group(1)) if m.group(1).isdigit() else UREN[m.group(1)]
        u = (u - 1) % 24
        if u < 7:
            u += 12
        return f"{u:02d}:30"
    m = re.search(r"\bkwart\s+(over|voor)\s+(\d{1,2}|" + "|".join(UREN) + r")\b", t)
    if m:
        u = int(m.group(2)) if m.group(2).isdigit() else UREN[m.group(2)]
        if u < 7:
            u += 12
        return f"{u:02d}:15" if m.group(1) == "over" else f"{u - 1:02d}:45"
    m = re.search(r"\bom\s+(\d{1,2})\s*(?:uur|u\b)", t) or re.search(r"\b(\d{1,2})\s*uur\b", t)
    if m:
        u = int(m.group(1))
        if u < 7:
            u += 12
        if u < 24:
            return f"{u:02d}:00"
    return ""


def zoek_behandelaar(tekst: str, namen: list[str]) -> str:
    t = tekst.lower()
    gevonden = []
    for naam in namen:
        delen = naam.split()
        kandidaten = [naam.lower()]
        if delen:
            kandidaten.append(delen[0].lower())
            if len(delen) > 1 and delen[0].lower() in ("anne",):
                kandidaten = [naam.lower(), " ".join(delen[:2]).lower()]
        for k in kandidaten:
            if len(k) > 2 and re.search(r"(?<![\wà-ÿ])" + re.escape(k) + r"(?![\wà-ÿ])", t):
                gevonden.append((len(k), naam))
                break
    if not gevonden:
        return ""
    gevonden.sort(reverse=True)
    namen_gevonden = {n for _, n in gevonden}
    return gevonden[0][1] if len(namen_gevonden) == 1 else ""


def reden(tekst: str) -> str:
    t = tekst.lower()
    if re.search(r"ziek|griep|koorts|corona|covid|verkouden|misselijk|buikgriep|migraine", t):
        return "ziek"
    if re.search(r"werk|dienst|vergadering|oppas|kinderen|vakantie|familie|begrafenis|bruiloft|verhuiz|auto|trein", t):
        return "werk/privé"
    if re.search(r"(klachten|pijn)\s+(?:\w+\s+){0,3}(weg|over|verdwenen|minder)|gaat\s+(?:\w+\s+){0,2}(beter|goed)|hersteld", t):
        return "klachten verdwenen"
    return "anders"


def extern_id(message_id: str, van: str, onderwerp: str, datum: str) -> str:
    sleutel = message_id or f"{van}|{onderwerp}|{datum}"
    return "mail-" + hashlib.sha256(sleutel.encode("utf-8", "replace")).hexdigest()[:40]


def haal_mails(cfg: dict, wachtwoord: str, dagen: int = 7, eigen_domein: str = "") -> list[dict]:
    """Geeft de mails van de laatste `dagen` dagen uit de inbox (alleen lezen)."""
    server = cfg.get("imap_server") or cfg.get("server")
    poort = int(cfg.get("imap_poort") or 993)
    map_ = cfg.get("imap_map") or "INBOX"
    ctx = ssl.create_default_context()
    uit = []
    with imaplib.IMAP4_SSL(server, poort, ssl_context=ctx, timeout=30) as m:
        m.login(cfg["gebruiker"], wachtwoord)
        m.select(f'"{map_}"', readonly=True)
        # IMAP wil Engelse maandnamen (strftime %b is taalafhankelijk)
        eng = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        d = date.today() - timedelta(days=dagen)
        sinds = f"{d.day:02d}-{eng[d.month - 1]}-{d.year}"
        typ, data = m.search(None, "SINCE", sinds)
        if typ != "OK":
            return []
        for num in (data[0].split() if data and data[0] else [])[-200:]:
            typ, ruw = m.fetch(num, "(BODY.PEEK[])")
            if typ != "OK" or not ruw or not isinstance(ruw[0], tuple):
                continue
            b = email.message_from_bytes(ruw[0][1])
            van_naam, van_adres = (getaddresses([b.get("From", "")]) or [("", "")])[0]
            van_naam = _dec(van_naam)
            if eigen_domein and van_adres.lower().endswith("@" + eigen_domein.lower()):
                continue
            try:
                ontvangen = parsedate_to_datetime(b.get("Date")).astimezone()
            except Exception:
                ontvangen = datetime.now().astimezone()
            onderwerp = _dec(b.get("Subject", ""))
            uit.append({"message_id": (b.get("Message-ID") or "").strip(), "van_naam": van_naam, "van_adres": van_adres,
                        "onderwerp": onderwerp, "tekst": _tekst(b)[:3000], "ontvangen": ontvangen})
    return uit


def maak_afmelding(mail: dict, namen: list[str]) -> dict:
    """Zet een mail om naar de gegevens van een afmelding (zelfde velden als het websiteformulier)."""
    tekst = f"{mail['onderwerp']}\n{mail['tekst']}"
    basis = mail["ontvangen"].date()
    return {
        "type": "afmelding", "bron": "email",
        "naam": mail["van_naam"] or mail["van_adres"], "email": mail["van_adres"], "telefoon": "",
        "behandelaar": zoek_behandelaar(tekst, namen),
        "afspraak_datum": lees_datum(tekst, basis), "afspraak_tijd": lees_tijd(tekst),
        "reden_categorie": reden(tekst),
        "bericht": f"Onderwerp: {mail['onderwerp']}\n\n{mail['tekst']}".strip()[:2000],
    }

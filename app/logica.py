"""Regels: afmeldmail, 24-uurscheck, te-lang-open."""
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

DAGEN = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli",
           "augustus", "september", "oktober", "november", "december"]


def lees_tijd(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def afspraak_moment(g: dict):
    try:
        return datetime.strptime(f"{g['afspraak_datum']} {g['afspraak_tijd']}", "%Y-%m-%d %H:%M")
    except (KeyError, ValueError, TypeError):
        return None


def binnen_24_uur(g: dict, ontvangen_iso: str) -> bool:
    m = afspraak_moment(g)
    if m is None:
        return False
    ontvangen = lees_tijd(ontvangen_iso).astimezone().replace(tzinfo=None)
    return m - ontvangen < timedelta(hours=24)


def mooie_datum(g: dict) -> str:
    m = afspraak_moment(g)
    if not m:
        return "(datum onbekend)"
    return f"{DAGEN[m.weekday()]} {m.day} {MAANDEN[m.month - 1]} om {m:%H:%M}"


def uren_open(rij: dict) -> float:
    return (datetime.now(timezone.utc) - lees_tijd(rij["created_at"])).total_seconds() / 3600


def maak_afmeldmail(g: dict, ontvangen_iso: str) -> tuple[str, str]:
    """Bewust kaal: GEEN naam, telefoon of vrije toelichting."""
    via = "per e-mail" if g.get("bron") == "email" else "via de website"
    if afspraak_moment(g):
        regels = [f"Je afspraak van {mooie_datum(g)} is {via} afgemeld."]
    else:
        regels = [f"Er is {via} een afmelding voor jou binnengekomen. De datum of tijd kon niet automatisch worden gelezen."]
    regels.append(f"Reden: {g.get('reden_categorie') or 'niet opgegeven'}")
    if binnen_24_uur(g, ontvangen_iso):
        regels.append("Let op: afgemeld binnen 24 uur voor de afspraak.")
    regels += ["", "Naam en toelichting staan in Rozengracht Inbox."]
    return "Afmelding van een afspraak", "\n".join(regels)


def verstuur_mail(smtp: dict, wachtwoord: str, aan: str, onderwerp: str, tekst: str) -> None:
    msg = EmailMessage()
    msg["From"] = smtp["afzender"]
    msg["To"] = aan
    msg["Subject"] = onderwerp
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=smtp["afzender"].split("@")[-1])
    msg.set_content(tekst)
    poort = int(smtp.get("poort") or 587)
    ctx = ssl.create_default_context()
    if poort == 465:
        with smtplib.SMTP_SSL(smtp["server"], poort, timeout=20, context=ctx) as s:
            s.login(smtp["gebruiker"], wachtwoord)
            s.send_message(msg)
    else:
        with smtplib.SMTP(smtp["server"], poort, timeout=20) as s:
            s.starttls(context=ctx)
            s.login(smtp["gebruiker"], wachtwoord)
            s.send_message(msg)

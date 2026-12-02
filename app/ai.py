"""Conceptantwoord laten schrijven door Claude (Anthropic API).

Naar de API gaat alleen de geanonimiseerde vraag plus de praktijkinformatie uit de instellingen.
Geen naam, contactgegevens of eerdere verzoeken. De balie leest het concept altijd na.
"""
import json
import urllib.error
import urllib.request

API_URL = "https://api.anthropic.com/v1/messages"
STANDAARD_MODEL = "claude-sonnet-5-5"

SYSTEEM = """Je schrijft een conceptantwoord op een vraag die via de website binnenkwam bij Fysiotherapie Rozengracht in Harlingen.
Een medewerker van de balie leest het concept na en verstuurt het daarna per e-mail.

Regels:
- Schrijf in het Nederlands, vriendelijk en kort (hooguit 150 woorden), met "u".
- Begin met "Beste [NAAM]," en eindig met "Met vriendelijke groet," en op de volgende regel "Fysiotherapie Rozengracht". Gebruik [NAAM] letterlijk; die wordt later ingevuld.
- Gebruik alleen feiten uit de praktijkinformatie hieronder. Staat iets er niet in (bijvoorbeeld een vergoeding per verzekeraar), zeg dan dat de patiënt dat in de polis of bij de verzekeraar kan nakijken, of dat de praktijk het graag telefonisch toelicht. Verzin nooit tarieven, vergoedingen of tijden.
- Geef geen medisch advies en stel geen diagnose. Nodig bij klachten uit om een afspraak te maken of te bellen.
- Teksten tussen [vierkante haken] zijn weggelaten gegevens; vul die niet in en noem ze niet.
- Geef alleen de tekst van de e-mail, zonder onderwerpregel of uitleg.

Praktijkinformatie:
{info}"""


class AIFout(Exception):
    pass


def maak_concept(vraag: str, info: str, api_sleutel: str, model: str = STANDAARD_MODEL) -> str:
    if not api_sleutel:
        raise AIFout("Er is nog geen API-sleutel ingesteld (Instellingen → AI-concepten).")
    body = {
        "model": model or STANDAARD_MODEL,
        "max_tokens": 700,
        "system": SYSTEEM.format(info=(info or "(geen praktijkinformatie ingesteld)").strip()),
        "messages": [{"role": "user", "content": f"Vraag van de patiënt:\n\n{vraag}"}],
    }
    req = urllib.request.Request(API_URL, data=json.dumps(body).encode(), method="POST", headers={
        "x-api-key": api_sleutel, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            antwoord = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise AIFout("De API-sleutel wordt niet geaccepteerd. Controleer hem bij Instellingen.")
        if e.code == 429:
            raise AIFout("De AI is even te druk of het tegoed is op. Probeer het later opnieuw.")
        try:
            detail = json.loads(e.read().decode()).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        raise AIFout(f"De AI gaf fout {e.code}. {detail}".strip())
    except urllib.error.URLError as e:
        raise AIFout(f"Geen verbinding met de AI: {e.reason}")
    tekst = "".join(b.get("text", "") for b in antwoord.get("content", []) if b.get("type") == "text").strip()
    if not tekst:
        raise AIFout("De AI gaf een leeg antwoord.")
    return tekst


STANDAARD_INFO = """Fysiotherapie Rozengracht, Rozengracht 24, 8861 XZ Harlingen. Telefoon 0517-418100, e-mail info@fysiotherapie-rozengracht.nl.
Meestal is geen verwijzing nodig (directe toegankelijkheid); bij de eerste afspraak volgt een screening.
Behandelingen: algemene fysiotherapie, manuele therapie, dry needling (onderdeel van een fysiotherapiebehandeling), oefentherapie, longrevalidatie bij COPD, medische trainingstherapie in RG24 Fitness.
Vergoeding: fysiotherapie wordt meestal vergoed uit de aanvullende verzekering; hoeveel behandelingen hangt af van het pakket. Wij kunnen niet zien hoeveel behandelingen u nog vergoed krijgt; kijk in uw polis of bel uw verzekeraar.
Afspraken maken of verzetten gaat telefonisch of per mail via de balie.
(Vul hier openingstijden, tarieven en andere vaste informatie aan.)"""

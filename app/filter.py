"""Maakt een vraag van een patiënt anoniem voordat die naar de AI gaat.

Twee stappen:
1. Directe kenmerken eruit: naam, telefoon, e-mail, adres, postcode, datums, BSN.
2. Herleidbare details algemener maken: beroep, school/werkgever, ziekenhuis, leeftijd.
   De context blijft zo bruikbaar ("iemand in het onderwijs"), maar niemand is te vinden.
Alles gebeurt op deze pc; er gaat niets naar buiten.
"""
import re

# ---------- lijsten om algemener te maken (uitbreidbaar) ----------
BEROEPEN = {
    "iemand in het onderwijs": ["juf", "juffrouw", "meester", "leraar", "lerares", "docent", "docente",
                               "onderwijzer", "onderwijzeres", "leerkracht", "pedagoog", "schoolleider"],
    "iemand in de zorg": ["verpleegkundige", "verpleger", "verpleegster", "zuster", "verzorgende", "arts",
                         "huisarts", "doktersassistente", "doktersassistent", "tandarts", "apotheker",
                         "fysiotherapeut", "kraamverzorgster", "thuiszorgmedewerker"],
    "beroepschauffeur": ["chauffeur", "vrachtwagenchauffeur", "buschauffeur", "taxichauffeur", "koerier", "bezorger"],
    "iemand in de bouw": ["timmerman", "bouwvakker", "metselaar", "stukadoor", "tegelzetter", "dakdekker",
                         "loodgieter", "installateur", "elektricien", "schilder", "stratenmaker"],
    "iemand in de landbouw": ["boer", "boerin", "melkveehouder", "akkerbouwer", "loonwerker", "veehouder"],
    "iemand die op het water werkt": ["visser", "schipper", "matroos", "kapitein", "stuurman", "havenarbeider"],
    "iemand in de horeca": ["kok", "serveerster", "ober", "barman", "bediening"],
    "iemand in een winkel": ["caissière", "kassamedewerker", "verkoopster", "verkoper", "vakkenvuller"],
    "kantoormedewerker": ["secretaresse", "administratief medewerker", "boekhouder", "accountant", "receptioniste"],
    "iemand bij politie of brandweer": ["agent", "politieagent", "brandweerman", "brandweervrouw"],
    "iemand in de techniek": ["monteur", "lasser", "machinist", "operator", "productiemedewerker"],
    "iemand in de schoonmaak": ["schoonmaker", "schoonmaakster", "huishoudelijke hulp"],
    "iemand in de kinderopvang": ["pedagogisch medewerker", "gastouder", "oppas"],
}
ZIEKENHUIZEN = ["mcl", "medisch centrum leeuwarden", "frisius mc", "frisius", "tjongerschans", "antonius",
                "antonius sneek", "nij smellinghe", "umcg", "martini ziekenhuis", "martiniziekenhuis",
                "ommelander", "dokkum", "sionsberg", "rode kruis ziekenhuis", "mc leeuwarden", "zgt", "isala"]
PLAATSEN = ["harlingen", "franeker", "sneek", "leeuwarden", "bolsward", "makkum", "midlum", "wijnaldum",
            "kimswerd", "pingjum", "zurich", "dongjum", "tzummarum", "sexbierum", "minnertsga", "berlikum",
            "st.-annaparochie", "sint annaparochie", "dronrijp", "menaldum", "winsum", "witmarsum",
            "terschelling", "vlieland", "groningen", "heerenveen", "drachten", "dokkum"]

STRAAT = r"\b[A-Z][a-zà-ÿ]*(?:[- ][A-Z][a-zà-ÿ]+)?(?:straat|weg|laan|plein|gracht|kade|dijk|singel|steeg|pad|hof|wal|markt|plantsoen|dreef|erf|buurt|ring|haven)"
PATRONEN = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[E-MAIL]"),
    (re.compile(r"(?:\+31|0031)[\s-]?\(?0?\)?[\s-]?\d(?:[\s-]?\d){8}"), "[TELEFOON]"),
    (re.compile(r"\b0\d(?:[\s-]?\d){8}\b"), "[TELEFOON]"),
    (re.compile(r"\b\d{4}\s?[A-Z]{2}\b"), "[POSTCODE]"),
    (re.compile(STRAAT + r"\s+\d+(?:\s?[a-zA-Z]\b)?"), "[ADRES]"),
    (re.compile(r"\b\d{9}\b"), "[NUMMER]"),
    (re.compile(r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b"), "[DATUM]"),
    (re.compile(r"\b(?:geboren|geb\.?)\s+(?:op\s+)?\d{1,2}\s+\w+\s+\d{4}", re.I), "[GEBOORTEDATUM]"),
]


def _woordgrens(w):
    return re.compile(r"(?<![\wà-ÿ])" + re.escape(w) + r"(?![\wà-ÿ])", re.I)


def _decennium(n):
    if n < 18:
        return "minderjarig"
    if n < 20:
        return "rond de twintig"
    namen = {2: "twintig", 3: "dertig", 4: "veertig", 5: "vijftig", 6: "zestig", 7: "zeventig", 8: "tachtig", 9: "negentig"}
    return "in de " + namen[n // 10] if n // 10 in namen else "op hoge leeftijd"


def anonimiseer(tekst: str, gegevens: dict) -> tuple[str, list[dict]]:
    """Geeft (geanonimiseerde tekst, lijst wijzigingen [{van, naar, soort}])."""
    wijzigingen = []
    uit = tekst or ""

    def vervang(patroon, naar, soort):
        nonlocal uit

        def f(m):
            wijzigingen.append({"van": m.group(0), "naar": naar, "soort": soort})
            return naar
        uit = patroon.sub(f, uit)

    # 1. bekende gegevens uit het formulier
    naam = (gegevens.get("naam") or "").strip()
    if naam:
        vervang(_woordgrens(naam), "[NAAM]", "verwijderd")
        for deel in sorted(naam.split(), key=len, reverse=True):
            if len(deel) > 2 and deel.lower() not in ("van", "der", "den", "de", "het", "ter", "ten"):
                vervang(_woordgrens(deel), "[NAAM]", "verwijderd")
    for veld, label in (("telefoon", "[TELEFOON]"), ("email", "[E-MAIL]")):
        w = (gegevens.get(veld) or "").strip()
        if len(w) > 4:
            vervang(_woordgrens(w), label, "verwijderd")
    # andere personen: "mevrouw Jansen", "dhr. De Boer"
    vervang(re.compile(r"\b(?i:mevrouw|meneer|mevr\.?|mw\.?|dhr\.?|de heer)\s+(?:(?i:van|de|der|den|ter)\s+)*[A-Z][\wà-ÿ'-]+"),
            "[PERSOON]", "verwijderd")
    # 2. patronen
    for patroon, naar in PATRONEN:
        vervang(patroon, naar, "verwijderd")
    # 3. algemener maken
    uit = re.sub(r"\b(\d{1,3})\s?(?:jaar|jr\.?)(?:\s+oud)?\b",
                 lambda m: (wijzigingen.append({"van": m.group(0), "naar": _decennium(int(m.group(1))), "soort": "algemener"})
                            or _decennium(int(m.group(1)))) if int(m.group(1)) < 120 else m.group(0), uit)
    for algemeen, woorden in BEROEPEN.items():
        for w in sorted(woorden, key=len, reverse=True):
            # "juf op De Wilgen" / "chauffeur bij Doeksen": ook de werkplek eraf
            p = re.compile(r"(?<![\wà-ÿ])(?:(?i:een)\s+)?(?i:" + re.escape(w) + r")"
                           r"(?:\s+(?i:op|bij|in|van)\s+(?:(?i:de|het)\s+)?[A-Z][\wà-ÿ'-]*(?:\s+[A-Z][\wà-ÿ'-]*)*)?(?![\wà-ÿ])")
            vervang(p, algemeen, "algemener")
    for z in sorted(ZIEKENHUIZEN, key=len, reverse=True):
        vervang(re.compile(r"(?:het\s+)?" + _woordgrens(z).pattern, re.I), "een ziekenhuis", "algemener")
    for pl in sorted(PLAATSEN, key=len, reverse=True):
        vervang(_woordgrens(pl), "[PLAATS]", "algemener")
    vervang(re.compile(r"\b(?:werk(?:t|e|en)?|werkzaam)\s+bij\s+(?:de\s+|het\s+)?[A-Z][\wà-ÿ'&-]*(?:\s+[A-Z][\wà-ÿ'&-]*)*"),
            "werk bij een werkgever", "algemener")
    vervang(re.compile(r"\b(?i:basisschool|school|cbs|obs|kbs)\s+(?:(?i:de|het)\s+)?[A-Z][\wà-ÿ'-]*(?:\s+[A-Z][\wà-ÿ'-]*)*"),
            "een school", "algemener")
    return uit, wijzigingen


def waarschuwing(tekst: str) -> str | None:
    """Ruwe check op overgebleven namen of details: woorden met een hoofdletter die niet aan het begin van een zin staan."""
    genegeerd = {"Zilveren", "Kruis", "Menzis", "CZ", "VGZ", "DSW", "ONVZ", "Fysiotherapie", "Rozengracht",
                 "Interpolis", "FBTO", "Ditzo", "Unive", "Univé", "Achmea", "Salland", "Frank", "Peter", "Annette",
                 "Anne", "Marie", "Arjan", "Anoeska", "Monique", "Sediel", "RG24", "Trainin", "MTT", "COPD"}
    rest = []
    for m in re.finditer(r"[A-Z][a-zà-ÿA-Z0-9]{1,}", tekst or ""):
        voor = (tekst[:m.start()]).rstrip()
        if not voor or voor[-1] in ".!?:\n" or (voor.endswith("[") or m.group(0) in genegeerd):
            continue
        if voor.endswith(",") and voor[:-1].rstrip().lower().endswith(("groet", "groeten", "mvg")):
            continue
        rest.append(m.group(0))
    if rest:
        return "Let op: controleer of hier geen namen, plaatsen of werkgevers in staan: " + ", ".join(dict.fromkeys(rest)) + "."
    return None

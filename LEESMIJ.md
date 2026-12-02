# Rozengracht Inbox

Windows-programma voor de balie van Fysiotherapie Rozengracht. Het haalt de versleutelde
formulieren van de website op en ontsleutelt ze alleen op deze pc.

## Installeren op een pc (aanbevolen)

Smart App Control van Windows 11 blokkeert een niet-ondertekende .exe. Daarom start het programma via Python (dat wél ondertekend is).

1. Kopieer deze map naar de pc, bijvoorbeeld naar `Documenten\RozengrachtInbox`.
2. Installeer de **Python install manager** van python.org (eenmalig).
3. Dubbelklik `installeer.cmd`. Die zet Python 3.12 klaar, installeert de onderdelen en maakt een snelkoppeling op het bureaublad.
4. Start "Rozengracht Inbox" en maak een eigen sleutel en wachtwoord voor die pc.

De map zelf bevat geen geheimen: sleutels en instellingen staan per pc in `%APPDATA%\RozengrachtInbox`.

## .exe maken

**Via GitHub (aanbevolen):** zet deze map in een privé-repository. De workflow in
`.github/workflows/build.yml` bouwt bij elke push op een Windows-machine `RozengrachtInbox.exe`.
Je vindt die onder Actions → laatste run → Artifacts. Op main maakt de workflow ook een release met de versie uit het bestand `VERSIE`. Verhoog dat getal bij een nieuwe versie.

**Op je eigen pc:** installeer Python 3.12 van python.org (met "Add to PATH") en dubbelklik
`bouw_op_eigen_pc.bat`. De exe komt in `dist\`.

## Eerste keer starten

- **Demo:** oefenen zonder website, met voorbeeldverzoeken.
- **Website:** vul het websiteadres in en het API-token (het secret `INBOX_API_TOKEN` van de site).
  Het programma maakt een eigen sleutel aan en meldt de publieke helft aan bij de website.

Elke pc of medewerker maakt zo een eigen sleutel. Een nieuwe sleutel kan alleen verzoeken lezen
die ná het aanmelden zijn binnengekomen.

**Wachtwoord kwijt = verzoeken op die pc niet meer leesbaar.** Maak een back-up van de map
`%APPDATA%\RozengrachtInbox` (daar staan de instellingen en de versleutelde privésleutel).

## Wat het doet

- Dagstart, inbox per soort (terugbellen, vragen, afmeldingen), "mijn items", afgehandeld.
- Status, toewijzen, "Ik pak hem" (zichtbaar op alle pc's), bellen via tel:-link, mailen.
- Versleutelde notities en een logboek per verzoek.
- Afmeldmail: een kale mail (datum, tijd, reden, 24-uursmelding, géén naam) naar de behandelaar,
  via jullie eigen mailserver. Stel dit in bij Instellingen.
- Sleutels beheren: sleutels van vertrokken collega's of verloren pc's uitzetten.

## Nog niet in deze versie

Wachtlijst, interne berichten, RG24 Fitness, AI-concepten en voicemail. Die staan in het ontwerp
en komen in een volgende versie.

## Bestanden

- `app/main.py`: Python-kant (koppeling scherm ↔ logica)
- `app/crypto_kern.py`: versleuteling (RSA-OAEP-256 + AES-256-GCM, gelijk aan de website)
- `app/bron.py`: website-API en demo-database
- `app/opslag.py`: instellingen; het API-token en het SMTP-wachtwoord worden versleuteld met je wachtwoord
- `app/logica.py`: afmeldmail en 24-uurscheck
- `app/ui/`: het scherm (HTML/CSS/JS in de huisstijl)

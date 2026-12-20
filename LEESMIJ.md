# Rozengracht Inbox

Programma voor de balie van Fysiotherapie Rozengracht. Het haalt de versleutelde
formulieren van de website op en ontsleutelt ze alleen op deze pc.

Het gebruikt alleen Python zelf (officieel ondertekend) en Microsoft Edge voor het venster.
Er wordt niets extra's gedownload, zodat Smart App Control van Windows 11 niets blokkeert.

## Installeren op een pc

1. Installeer de **Python install manager** van python.org (eenmalig). Beantwoord de vragen bij de eerste start met n.
2. Zet de map `RozengrachtInbox` in `Documenten`.
3. Druk op **Windows-toets + R**, plak onderstaande regel en druk op Enter:

   `pyw "%USERPROFILE%\Documents\RozengrachtInbox\app\main.py"`

   (Of dubbelklik `installeer.cmd`, als Windows dat toestaat.)
4. Het programma opent en zet zelf een snelkoppeling **Rozengracht Inbox** op het bureaublad.
5. Maak bij de eerste start een eigen naam en wachtwoord voor deze pc. Kies Demo om te oefenen;
   later koppel je via Instellingen aan de website.

De map bevat geen geheimen. Sleutels en instellingen staan per pc in `%APPDATA%\RozengrachtInbox`.
**Wachtwoord kwijt = verzoeken op die pc niet meer leesbaar.**

## Wat het doet

- Dagstart, inbox per soort (terugbellen, vragen, afmeldingen), "mijn items", afgehandeld.
- Status, toewijzen, "Ik pak hem" (zichtbaar op alle pc's), bellen via tel:-link, mailen.
- Versleutelde notities en een logboek per verzoek.
- Afmeldmail: een kale mail (datum, tijd, reden, 24-uursmelding, géén naam) naar de behandelaar.
- Antwoorden per mail vanaf het praktijkadres, met een AI-concept (Claude) op basis van een geanonimiseerde vraag; de balie leest altijd na.
- Mailbox scannen: afmeldingen per e-mail aan het mailaccount worden herkend (datum, tijd, behandelaar, reden) en komen versleuteld in de inbox.
- Werkt op de achtergrond door als het venster dicht is, zolang het programma ontgrendeld is (Windows vergrendelen met Windows-toets + L mag).
- Berichten aan collega's (of iedereen) en herinneringen aan jezelf, versleuteld, eventueel gekoppeld aan een verzoek.
- Sleutels beheren: sleutels van vertrokken collega's of verloren pc's uitzetten.
- Wachtlijst: aanmeldingen per behandelaar, met urgentie en klachtgebied. Na 4 weken automatisch verwijderd. Staat nu alleen op deze pc, nog niet gedeeld via de website.
- Automatisch vergrendelen na 2 uur zonder activiteit in het venster.
- Bij een nieuwe actieve sleutel op de website verschijnt een waarschuwing, tot de balie die als herkend markeert.
- Updates worden alleen geïnstalleerd als de SHA-256 van de download klopt met `RozengrachtInbox.zip.sha256` uit de release.

API-token: alleen vervangen bij een gebeurtenis, zoals een kwijtgeraakte pc of een vertrokken collega. Niet periodiek.

## Rozengracht Verslag (spraak naar SOEP)

Tweede programma in dezelfde map, voor behandelaren. Het zet een gesproken behandeling om in een
SOEP-concept, **volledig op de pc zelf**. Het is los van de balie-inbox: het gebruikt geen sleutels, geen
website en geen e-mail, en deelt geen gegevens met de inbox.

Starten: dubbelklik `installeer-verslag.cmd`, of Windows-toets + R en
`pyw "%USERPROFILE%\Documents\RozengrachtInbox\verslag\start.py"`. Het zet zelf een snelkoppeling
**Rozengracht Verslag** op het bureaublad.

- **Eerste keer:** klik op "Model downloaden" (ongeveer 250 MB, eenmalig, van huggingface.co; de bestanden zelf
  komen via `hf.co`). Het model komt in `%APPDATA%\RozengrachtVerslag\model`. Daarna werkt alles zonder internet.
  Staat er een firewall op de praktijk-pc, laat die twee adressen dan eenmalig toe.
- **Gebruik:** vink aan dat de patiënt toestemming heeft gegeven, klik "Start opname", praat, klik "Stop opname".
  Zeg bij het begin van een onderdeel het kopwoord: *subjectief*, *objectief*, *evaluatie* of *plan*. Zonder kopwoord
  sorteert het programma op trefwoorden; de letters S/O/E/P bij elke zin zetten hem om. Kopieer het concept
  naar het dossier en lees het na.
- **Wat er niet gebeurt:** geluid wordt niet opgeslagen en alleen in het geheugen verwerkt. De tekst staat alleen in het venster
  en verdwijnt bij sluiten of "Wis alles". Het venster mag volgens zijn eigen beveiligingsregels (CSP) niet met internet
  praten. De enige internetverbinding van het programma is het downloaden van het model.
- **Let op:** het klembord bewaart de gekopieerde tekst, ook in de Windows-klembordgeschiedenis (Windows-toets + V).
  De optie "klembord leegmaken" wist het klembord na 90 seconden, maar niet die geschiedenis. Zet die uit als dat een zorg is.
- **Nauwkeurigheid:** spraakherkenning maakt fouten, vooral bij namen en medische termen. Het is een concept, de behandelaar controleert.
  Deze eerste versie is getest met een computerstem, niet met echte behandelgesprekken: probeer eerst met collega's, zonder patiënt.
- **Techniek:** `verslag/start.py` (lokale server, alleen 127.0.0.1, geheim token en CSP), `verslag/ui/` (scherm,
  `soep.js` voor de indeling, `worker.js` voor Whisper), `verslag/vendor/` (transformers.js en onnxruntime, zie `BRON.txt`).
  Model: `Xenova/whisper-small` (gekwantiseerd, Nederlands).

## Techniek

- `app/crypto_kern.py`: RSA-OAEP-256 + AES-256-GCM in pure Python, byte-voor-byte gelijk aan Web Crypto op de site
- `app/main.py`: lokale server op 127.0.0.1 met geheim token; het scherm draait in een Edge-appvenster
- `app/bron.py`: website-API en demo-database; `app/opslag.py`: instellingen (token en SMTP-wachtwoord versleuteld)
- `app/ui/`: het scherm (HTML/CSS/JS in de huisstijl)

## Wat staat er onversleuteld op de website?

De inhoud van een verzoek (naam, telefoon, e-mail, bericht, onderwerp) is versleuteld. Wat wel leesbaar is voor de website:

- **Soort** (terugbel, vraag, afmelding), **status**, **toegewezen collega** en **wie het item in behandeling heeft**.
- **Tijdstippen** (aangemaakt, bijgewerkt) en **bron** (website, e-mail of balie).
- **Of de afmeldmail verstuurd is** (ja/nee).
- **Logboek**: korte regels zoals "Status: Gebeld" of "Afmeldmail verstuurd naar [behandelaar] (zonder naam)". Het logboek is niet versleuteld. Daarom staan er geen telefoonnummers in.

Notities en berichten tussen collega's zijn wel versleuteld.

Nieuwe versie uitbrengen: verhoog `VERSIE` en push naar main; GitHub maakt dan een release met de zip en een `RozengrachtInbox.zip.sha256`. De app controleert die controle-som voordat hij een update installeert.

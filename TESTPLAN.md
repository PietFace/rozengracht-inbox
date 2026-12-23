# Testplan 1.6.0

Test eerst in **demo-modus** op een Windows-pc. Gebruik de website pas als de WordPress-API klaar is.

## Voorbereiding

1. Installeer de Python install manager van python.org (eenmalig).
2. Pak `RozengrachtInbox.zip` uit naar `Documenten\RozengrachtInbox`, of gebruik de map van deze branch.
3. Start het programma met: `pyw "%USERPROFILE%\Documents\RozengrachtInbox\app\main.py"`
4. Controleer de SHA-256 van de zip met: `certutil -hashfile RozengrachtInbox.zip SHA256` en vergelijk met het `.sha256`-bestand.

Om opnieuw te beginnen: sluit het programma, verwijder `%APPDATA%\RozengrachtInbox` en start opnieuw.

## Testen

| # | Wat testen | Verwacht resultaat |
|---|---|---|
| 1 | Installeren met naam "x" (1 teken) | Melding: vul een naam in (minimaal 2 tekens). |
| 2 | Wachtwoord van 9 tekens | Melding: minimaal 10 tekens. |
| 3 | Installeren als "Balie" in demo-modus | Programma opent, snelkoppeling op het bureaublad, demo-label zichtbaar. |
| 4 | Opnieuw installeren na het verwijderen van `config.json`, met naam "balie!" | Melding: de naam is al in gebruik. Geen nieuwe sleutel aangemaakt. |
| 5 | Open een terugbelverzoek en klik op "Bel" | Telefoonlink opent (of melding dat er geen belprogramma is). Het logboek zegt "Gebeld" zonder nummer. |
| 6 | Status van een item wijzigen | Logboek zegt "Status: ..." |
| 7 | Instellingen → Sleutels: klik "Uitzetten" op de collega-sleutel | Bevestiging verschijnt. Na "Annuleren" blijft de sleutel actief. |
| 8 | Klik "Aanzetten" | Geen bevestiging, sleutel wordt actief. |
| 9 | Demo-bericht van "Collega (demo)" | Bericht staat in Berichten, ongelezen. Toast verschijnt als er een nieuw bericht is. |
| 10 | Antwoorden op het demo-bericht en versturen | Bericht verschijnt bij "Verstuurd". |
| 11 | Nieuwe herinnering aan "Mezelf" | Staat in de herinneringen; komt terug op het ingestelde moment. |
| 12 | Bericht openen en markeren als gelezen | Verdwijnt uit "ongelezen". Toont "Gelezen door: Balie". |
| 13 | Start het programma (controle gebeurt vanzelf) | Geen update-balk bovenaan, want er is nog geen nieuwere release dan de huidige versie. |
| 14 | Venster sluiten, daarna een nieuw bericht laten komen | Het programma blijft draaien op de achtergrond. Na het opnieuw openen van het venster staat het bericht er. |
| 16 | Wachtlijst → "+ Nieuwe aanmelding" met leeg veld of ongeldig e-mailadres | Melding per fout, niets opgeslagen. |
| 17 | Aanmelding invullen (klachtgebied, urgentie, behandelaar) en opslaan | Staat in de lijst. "Hoog" staat bovenaan met gele achtergrond. |
| 18 | Aanmelding verwijderen | Na bevestiging weg uit de lijst. |
| 19 | Wachtlijst-aanmelding in de balie-inbox | Verschijnt niet bij "Alles", "Terugbelverzoeken" of "Vragen". |
| 20 | Eerste installatie: gebruikersnaam, naam, wachtwoord van 9 tekens | Melding: minimaal 10 tekens. Geen installatie. |
| 21 | Eerste installatie met geldige gegevens, daarna opnieuw openen | Na "Ontgrendelen" met gebruikersnaam en wachtwoord verschijnt het scherm "Wijzig je wachtwoord". Gebruikersnaam is de naam uit het installatiescherm. |
| 22 | Wachtwoord wijzigen naar een nieuw wachtwoord van 10+ tekens | Scherm verdwijnt, programma opent. Opnieuw openen vraagt het nieuwe wachtwoord. |
| 23 | Gebruiker toevoegen (beheerder, Instellingen → Gebruikers): naam, gebruikersnaam, startwachtwoord | Melding "Gebruiker toegevoegd". Lijst toont de gebruiker met status "Wacht op wachtwoord". Knop "Gebruiker toevoegen" wordt weer klikbaar na het aanmaken van de sleutel (het kan enkele seconden duren). |
| 24 | Inloggen als nieuwe gebruiker (balie) | Wachtwoordscherm verschijnt. Menu toont geen "Instellingen" en geen "Gebruikers". Sleutels-pagina toont geen knop "Uitzetten". |
| 25 | Wachtwoord reset (beheerder, Gebruikers → Reset) | Waarschuwing dat berichten die die gebruiker al had niet meer te lezen zijn. Na bevestigen: knop toont "Sleutel maken…", daarna is de gebruiker weer "Wacht op wachtwoord". |
| 26 | Beheerder uitzetten van een sleutel, als balie-gebruiker proberen | Balie: geen knop. Beheerder: bevestiging vóór uitzetten. |
| 27 | Team → Afwezigheid → "+ Afwezigheid invullen": jezelf, Vakantie, van vandaag t/m over een week, opslaan | Melding "Afwezigheid opgeslagen". Regel staat in de lijst met "nu afwezig" en oranje achtergrond. "Ingevuld door" toont jouw naam. |
| 28 | Afwezigheid voor een collega invullen (Cursus / scholing, één dag volgende maand) | Regel staat in de lijst, gesorteerd op datum. Periode toont één datum. |
| 29 | Einddatum vóór begindatum, of geen collega gekozen | Foutmelding, er wordt niets opgeslagen. |
| 30 | Op een tweede pc (website-modus) de pagina Afwezigheid openen | Dezelfde regels als op de eerste pc. |
| 31 | Een regel verwijderen | Bevestigingsvraag; daarna is de regel op alle pc's weg. |
| 32 | Website met de oude plugin (1.0.0), pagina Afwezigheid openen | Melding dat de plugin op de website bijgewerkt moet worden naar 1.1.0. De rest van het programma werkt gewoon. |
| 15 | Automatisch vergrendelen | Zie hieronder; niet in een gewone test te doen. |

## Niet in deze test

- Afmeldmail en mailbox-scan: vereisen een echte mailserver en gaan buiten deze test.
- Berichten van een gereset account: die blijven onleesbaar voor die gebruiker. Dat is bewust en wordt bij de reset getoond.
- Gelijktijdig wijzigen en de WordPress-kant van accounts: nog niet gebouwd.
- Website-koppeling: WordPress-API is nog niet klaar. De wachtlijst werkt nu alleen op deze pc.
- Bewerken van wachtlijst-aanmeldingen, meldingen en gedeelde wachtlijst: nog niet gebouwd.
- Echte update-installatie: vereist een release op `main`. Dat doen we pas na de test.

## Automatisch vergrendelen (2 uur)

Om het sneller te testen, zet in `app/ui/app.js` tijdelijk `2 * 3600 * 1000` op `60 * 1000`. Vergrendelt na 1 minuut inactiviteit. Zet het daarna terug, vóór de release.

## Melden

Noteer per nummer: geslaagd, mislukt of niet getest, en bij mislukt wat je zag. Stuur dat terug.

// Zinnen indelen in S, O, E, P. Geen AI en geen netwerk: kopwoorden en trefwoorden.
// Een kopwoord ("subjectief", "objectief", "evaluatie", "plan") bepaalt altijd de sectie.
// Zonder kopwoord scoren trefwoorden; bij gelijke stand blijft de vorige sectie staan.

export const SECTIES = ["S", "O", "E", "P"];
export const NAMEN = { S: "Subjectief", O: "Objectief", E: "Evaluatie", P: "Plan" };

const KOP = {
  subjectief: "S", subjectieve: "S",
  objectief: "O", objectieve: "O", onderzoek: "O",
  evaluatie: "E", analyse: "E", conclusie: "E",
  plan: "P", beleid: "P",
};

// Eerst de sleutelwoorden per sectie (gewicht 1, sterke aanwijzing 2).
const WOORDEN = {
  S: [[/\b(klaagt|geeft aan|vertelt|ervaart|meldt|voelt|heeft last|last van|klachten?|sinds|'s nachts|slaapt|wakker|tintel\w*|stijf\w*|moe\b|vermoeid)/, 2],
      [/\b(pijn|beter|slechter|verergerd|verbeterd naar eigen|gevoel|duizelig|misselijk)/, 1],
      [/\b(werk|sport|hobby|traplopen|fietsen|autorijden)\w*/, 1],
      [/\b(nprs|vas|pijnscore|score van \d)/, 1]],
  O: [[/\b(gemeten|bewegingsuitslag|rom\b|graden|mrc|palpati\w*|palpeer\w*|inspecti\w*|tonus|zwelling|lasegue|hawkins|neer\b|slr\b|provocatie\w*|hypomobiel|hypertoon|crepitatie)/, 2],
      [/\b(kracht|test\b|positief|negatief|flexie|extensie|abductie|adductie|rotatie|endorotatie|exorotatie|mobiliteit|stabiliteit|gangbeeld|observati\w*|bij onderzoek|asymmetri\w*|links|rechts)/, 1]],
  E: [[/\b(diagnose|hypothese|prognose|past bij|passend bij|klinisch beeld|conclusie|evaluatie|analyse|dysfunctie|stagneert|stagnatie)/, 2],
      [/\b(vooruitgang|progressie|verbeterd|verslechterd|doel\w*|behaald|herstel\w*|gunstig|ongunstig|aanwijzingen)/, 1]],
  P: [[/\b(volgende (afspraak|keer|week)|over (een|twee|drie|vier|\d+) (week|weken|dagen)|huiswerk|thuis oefenen|oefenschema|frequentie|keer per week|verwijz\w*|doorverwij\w*|afbouwen|opbouwen|controle|advies|adviseer\w*)/, 2],
      [/\b(plan|oefening\w*|oefenen|behandeling\w*|mobilis\w*|tapen|tape|dry needling|manuele|huisarts|specialist|afspraak|schema|ga\w* (we|ik)|zullen we|gaat de patiënt)/, 1]],
};

// Tekst die Whisper soms verzint bij stilte of achtergrondgeluid.
const SPOOK = [/ondertitel/i, /amara\.org/i, /bedankt voor het (kijken|luisteren)/i, /tot de volgende keer/i,
               /abonneer/i, /^\s*[.…\-–]*\s*$/];

export function isSpook(tekst) {
  return SPOOK.some((r) => r.test(tekst));
}

export function splitZinnen(tekst) {
  return tekst
    .replace(/\s+/g, " ")
    .trim()
    .split(/(?<=[.!?…])\s+(?=[A-ZÀ-Ý0-9"'(])/)
    .map((z) => z.trim())
    .filter(Boolean);
}

// Begint de zin met een kopwoord? "Subjectief: pijn links" of "Plan." Geeft [sectie, rest] of null.
export function kopwoord(zin) {
  // Eenduidige kopwoorden mogen direct door de tekst gevolgd worden ("Subjectief patiënt voelt ...").
  // Dubbelzinnige ("plan", "onderzoek") tellen alleen met leesteken of aan het eind: "Plan: ..." of "Plan."
  let m = zin.match(/^\s*(subjectief|subjectieve|objectief|objectieve|evaluatie)\b[\s:.,;\-–]*(.*)$/i);
  if (!m) m = zin.match(/^\s*(onderzoek|analyse|conclusie|plan|beleid)(?:\s*[:.,;\-–]+\s*|\s*$)(.*)$/i);
  if (!m) return null;
  return [KOP[m[1].toLowerCase()], m[2].trim()];
}

export function score(zin) {
  const t = zin.toLowerCase();
  const uit = { S: 0, O: 0, E: 0, P: 0 };
  for (const s of SECTIES) for (const [r, w] of WOORDEN[s]) if (r.test(t)) uit[s] += w;
  return uit;
}

// Verwerkt een stuk herkende tekst. `huidige` is de sectie waar de vorige zin in stond.
// Geeft { zinnen: [{ tekst, sectie, via }], huidige }.
export function verwerk(tekst, huidige = "S") {
  const zinnen = [];
  for (const zin of splitZinnen(tekst)) {
    if (isSpook(zin)) continue;
    const kop = kopwoord(zin);
    if (kop) {
      huidige = kop[0];
      if (kop[1].length > 1) zinnen.push({ tekst: kop[1], sectie: huidige, via: "kop" });
      continue;
    }
    const sc = score(zin);
    const beste = SECTIES.reduce((a, b) => (sc[b] > sc[a] ? b : a), huidige);
    const sectie = sc[beste] > sc[huidige] ? beste : huidige;
    zinnen.push({ tekst: zin, sectie, via: sc[sectie] > 0 ? "woorden" : "vorige" });
    huidige = sectie;
  }
  return { zinnen, huidige };
}

export function opmaak(waarden) {
  return SECTIES.map((s) => `${s}: ${(waarden[s] || "").trim()}`).join("\n\n");
}

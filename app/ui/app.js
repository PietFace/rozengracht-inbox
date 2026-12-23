"use strict";
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const TOKEN = new URLSearchParams(location.search).get("t") || "";
const _api = new Proxy({}, { get: (_, naam) => async (...args) => {
  try {
    const r = await fetch("/rpc/" + naam, { method: "POST", headers: { "X-Token": TOKEN, "Content-Type": "application/json" }, body: JSON.stringify(args) });
    if (!r.ok) return { fout: "Het programma reageert niet. Sluit dit venster en start Rozengracht Inbox opnieuw." };
    return await r.json();
  } catch (e) { return { fout: "Het programma is gestopt. Start Rozengracht Inbox opnieuw." }; }
} });
const api = () => _api;
setInterval(() => api().hartslag(), 15000);

const KIND = { terugbel: "Terugbellen", vraag: "Vraag", afmelding: "Afmelding" };
const STATUS = { nieuw: "Nieuw", gebeld: "Gebeld", ingepland: "Ingepland", verwerkt: "Verwerkt in agenda", afgehandeld: "Afgehandeld" };
const ONDERWERP = { nieuwe_klacht: "Nieuwe klacht", na_operatie: "Na een operatie", sportblessure: "Sportblessure", vergoeding: "Vraag over vergoeding", anders: "Anders" };
const AV_KLEUR = ["background:#e2f3f6;color:#0A7C8F", "background:#fdf0db;color:#9a5f0c", "background:#F1ECE4;color:#6b5a3e", "background:#e6eef0;color:#0A4A58"];

const st = { antwoord: null, berichten: [], berGezien: null, herGemeld: new Set(), berFilter: "voor", berSel: null, nieuwBericht: null, namen: [], toestand: null, items: [], gezien: null, pagina: "dagstart", filter: "alles", sel: null, zoek: "", teLang: 4, behandelaars: [], timer: null, interval: 30 };

/* ---------- hulpjes ---------- */
function toast(t) { const el = $("toast"); el.textContent = t; el.classList.remove("verborgen"); clearTimeout(el._t); el._t = setTimeout(() => el.classList.add("verborgen"), 4000); }
function initialen(n) { const d = String(n || "?").trim().split(/\s+/); return ((d[0] || "?")[0] + (d.length > 1 ? d[d.length - 1][0] : "")).toUpperCase(); }
function kleur(n) { let h = 0; for (const c of String(n)) h = (h * 31 + c.charCodeAt(0)) >>> 0; return AV_KLEUR[h % AV_KLEUR.length]; }
function tijd(iso) {
  const d = new Date(iso), nu = new Date();
  const hm = d.toLocaleTimeString("nl-NL", { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === nu.toDateString()) return hm;
  const gist = new Date(nu); gist.setDate(nu.getDate() - 1);
  if (d.toDateString() === gist.toDateString()) return "gisteren " + hm;
  return d.toLocaleDateString("nl-NL", { day: "numeric", month: "short" }) + " " + hm;
}
function naam(it) { return it.g ? it.g.naam : "(niet leesbaar)"; }
function isOpen(it) { return it.status !== "afgehandeld"; }
function teLang(it) { return it.status === "nieuw" && it.uren_open >= st.teLang; }
function samenvatting(it) {
  const g = it.g; if (!g) return "Versleuteld voor een andere sleutel";
  const delen = [];
  if (it.in_behandeling_door) delen.push("In behandeling door " + it.in_behandeling_door);
  if (it.kind === "afmelding") { delen.push(it.wanneer); if (g.behandelaar) delen.push(g.behandelaar); if (g.reden_categorie) delen.push(g.reden_categorie); if (it.laat) delen.push("binnen 24 uur"); }
  else if (it.kind === "terugbel") { delen.push(ONDERWERP[g.onderwerp] || "Terugbelverzoek"); if (g.bereikbaar) delen.push(g.bereikbaar); }
  else delen.push(g.bericht || "");
  return delen.filter(Boolean).join(" · ");
}

/* ---------- start ---------- */
window.addEventListener("DOMContentLoaded", async () => {
  await updateBijOpstarten();
  st.toestand = await api().toestand();
  $("st-versie").textContent = "versie " + st.toestand.versie;
  if (!st.toestand.ingesteld) toonSetup(); else toonSlot();
});

// Bij het opstarten: nieuwe versie meteen installeren, vóór het inlogscherm.
// Lukt de controle niet (geen internet), dan start het programma gewoon.
// Lukt de installatie niet, dan krijg je een melding met "Doorgaan" (zonder lus).
async function updateBijOpstarten() {
  if (sessionStorage.getItem("slaUpdateOver")) { sessionStorage.removeItem("slaUpdateOver"); return; }
  let r;
  try { r = await api().controleer_update(); } catch (e) { return; }
  if (!r || !r.beschikbaar) return;
  const kaart = (kop, tekst, knop = "") => `<div class="volscherm"><div class="kaart midden" style="width:440px;text-align:center"><img src="logo.png" class="logo-groot"><h1>${kop}</h1><p class="zacht">${tekst}</p>${knop}</div></div>`;
  document.body.innerHTML = kaart(`Bijwerken naar ${esc(r.nieuw)}`, "Even geduld. Het programma start zo opnieuw.");
  const x = await api().bijwerken();
  if (x.fout) {
    document.body.innerHTML = kaart("Bijwerken mislukt", esc(x.fout), '<button class="knop p" id="ga-door">Doorgaan</button>');
    $("ga-door").onclick = () => { sessionStorage.setItem("slaUpdateOver", "1"); location.reload(); };
    await new Promise(() => {});  // wacht op de knop
  }
  document.body.innerHTML = kaart(`Bijgewerkt naar ${esc(x.versie)}`, "Het programma start opnieuw in een nieuw venster. Dit venster mag je sluiten.");
  setTimeout(() => window.close(), 4000);
  await new Promise(() => {});  // blijf hier tot het venster dicht is
}

function toon(id) { for (const s of ["scherm-setup", "scherm-slot", "scherm-app"]) $(s).classList.toggle("verborgen", s !== id); }

function toonSetup() {
  toon("scherm-setup");
  document.querySelectorAll('input[name="modus"]').forEach((r) => r.onchange = () =>
    $("website-velden").classList.toggle("verborgen", document.querySelector('input[name="modus"]:checked').value !== "website"));
  ["s-gebr", "s-naam", "s-ww", "s-ww2", "s-url", "s-token"].forEach((i) => $(i).oninput = () => $("s-fout").textContent = "");
  $("s-knop").onclick = async () => {
    const modus = document.querySelector('input[name="modus"]:checked').value;
    if ($("s-ww").value !== $("s-ww2").value) { $("s-fout").textContent = "De wachtwoorden zijn niet gelijk."; return; }
    $("s-knop").disabled = true; $("s-knop").textContent = "Sleutel maken…";
    const r = await api().installeer({ modus, gebruikersnaam: $("s-gebr").value, naam: $("s-naam").value, wachtwoord: $("s-ww").value, site_url: $("s-url").value, token: $("s-token").value });
    $("s-knop").disabled = false; $("s-knop").textContent = "Sleutel maken en starten";
    if (r.fout) { $("s-fout").textContent = r.fout; return; }
    st.toestand = await api().toestand();
    startApp();
  };
}

function toonSlot() {
  toon("scherm-slot");
  $("slot-naam").textContent = "Inloggen";
  $("o-ww").value = ""; $("o-gebr").focus();
  const go = async () => {
    const r = await api().ontgrendel($("o-gebr").value, $("o-ww").value);
    if (r.fout) { $("o-fout").textContent = r.fout; return; }
    $("o-fout").textContent = "";
    st.toestand = await api().toestand();
    startApp();
  };
  $("o-knop").onclick = go;
  $("o-ww").onkeydown = (e) => { $("o-fout").textContent = ""; if (e.key === "Enter") go(); };
  $("o-gebr").onkeydown = (e) => { $("o-fout").textContent = ""; if (e.key === "Enter") $("o-ww").focus(); };
}

async function startApp() {
  toon("scherm-app");
  $("kop-naam").textContent = st.toestand.naam;
  if (st.toestand.moet_wijzigen) return tekenWachtwoordWijzigen();
  $("demo-label").classList.toggle("verborgen", st.toestand.modus !== "demo");
  const vergrendelNu = async () => { clearTimeout(st.timer); await api().vergrendel(); st.items = []; st.gezien = null; toonSlot(); };
  $("knop-vergrendel").onclick = vergrendelNu;
  // Automatisch vergrendelen na 2 uur zonder activiteit in het venster.
  let laatsteActiviteit = Date.now();
  ["pointerdown", "keydown", "wheel"].forEach((e) => document.addEventListener(e, () => { laatsteActiviteit = Date.now(); }, { passive: true }));
  setInterval(() => { if (Date.now() - laatsteActiviteit > 2 * 3600 * 1000) { laatsteActiviteit = Date.now(); vergrendelNu(); } }, 30 * 1000);
  const inst = await api().instellingen(); st.interval = inst.interval_sec || 30;
  await vernieuw(true);
  toonWaarschuwing();
  setInterval(toonWaarschuwing, 5 * 60 * 1000);
  controleerUpdate();
  setInterval(controleerUpdate, 6 * 3600 * 1000);
}

// Waarschuwt voor actieve sleutels die deze pc nog niet als herkend heeft.
async function toonWaarschuwing() {
  const el = $("waarschuwing");
  const r = await api().nieuwe_sleutels();
  if (!r.nieuw || !r.nieuw.length) { el.classList.add("verborgen"); el.innerHTML = ""; return; }
  const lijst = r.nieuw.map((k) => `<b>${esc(k.naam)}</b>${k.sinds ? " (" + tijd(k.sinds) + ")" : ""}`).join(", ");
  el.innerHTML = `Let op: nieuwe sleutel${r.nieuw.length > 1 ? "s" : ""} voor de website: ${lijst}. Ken je dit niet? Zet de sleutel uit via Instellingen → Sleutels. <button class="knop klein" id="herkend">Herkend</button>`;
  el.classList.remove("verborgen");
  $("herkend").onclick = async () => { await api().sleutels_herkend(); toonWaarschuwing(); };
}

async function vernieuw(eerste) {
  clearTimeout(st.timer);
  const r = await api().haal_op();
  if (r.fout) {
    $("st-bol").classList.add("rood"); $("st-verb").textContent = r.fout.length > 40 ? "geen verbinding" : r.fout;
    if (eerste) toast(r.fout);
    tekenNav();   // de menubalk moet altijd werken, ook als de gegevens niet laden (bijv. een 404 van de website)
  } else {
    $("st-bol").classList.remove("rood"); $("st-verb").textContent = st.toestand.modus === "demo" ? "demo-database" : "verbonden met website";
    st.teLang = r.te_lang_uur; st.behandelaars = r.behandelaars;
    const nieuweIds = r.items.filter((i) => i.status === "nieuw").map((i) => i.id);
    if (st.gezien && !eerste) {
      const nieuw = r.items.filter((i) => i.status === "nieuw" && !st.gezien.has(i.id));
      if (nieuw.length) { api().piep(); toast(nieuw.length === 1 ? `Nieuw: ${KIND[nieuw[0].kind]} van ${naam(nieuw[0])}` : `${nieuw.length} nieuwe verzoeken`); }
    }
    st.gezien = new Set([...(st.gezien || []), ...nieuweIds]);
    st.items = r.items;
    await haalBerichten(eerste);
    $("st-tijd").textContent = new Date().toLocaleTimeString("nl-NL", { hour: "2-digit", minute: "2-digit" });
    $("st-open").textContent = r.items.filter(isOpen).length;
    teken(true);
  }
  st.timer = setTimeout(() => vernieuw(false), st.interval * 1000);
}

/* ---------- navigatie ---------- */
function bezig() {
  const a = document.activeElement;
  return a && $("inhoud").contains(a) && ["INPUT", "TEXTAREA", "SELECT"].includes(a.tagName) && a.id !== "zoek";
}
function teken(automatisch) { if (st.toestand && st.toestand.moet_wijzigen) return tekenWachtwoordWijzigen(); tekenNav(); if (automatisch && bezig()) return; if (st.pagina === "dagstart") tekenDagstart(); else if (st.pagina === "lijst") tekenLijst(); else if (st.pagina === "berichten") tekenBerichten(); else if (st.pagina === "wachtlijst") tekenWachtlijst(); else if (st.pagina === "afwezigheid") tekenAfwezigheid(); else if (st.pagina === "gebruikers") tekenGebruikers(); }

function tekenNav() {
  const tel = (f) => st.items.filter(f).length;
  const nieuw = (k) => tel((i) => i.status === "nieuw" && (!k || i.kind === k));
  const r = (pagina, filter, ic, label, n) => {
    const act = st.pagina === pagina && (pagina !== "lijst" || st.filter === filter);
    return `<div class="nav${act ? " act" : ""}" data-p="${pagina}" data-f="${filter || ""}"><span class="ic">${ic}</span>${label}${n ? `<span class="n">${n}</span>` : ""}</div>`;
  };
  $("nav").innerHTML =
    r("dagstart", "", "&#9728;", "Dagstart") +
    r("lijst", "alles", "&#9993;", "Alles", nieuw()) +
    r("lijst", "terugbel", "&#9742;", "Terugbelverzoeken", nieuw("terugbel")) +
    r("lijst", "vraag", "?", "Vragen", nieuw("vraag")) +
    r("lijst", "afmelding", "&#10007;", "Afmeldingen", nieuw("afmelding")) +
    '<div class="kop">Team</div>' +
    r("berichten", "", "&#128172;", "Berichten", aantalBerichten()) +
    r("afwezigheid", "", "&#9992;", "Afwezigheid") +
    '<div class="kop">Wachtlijst</div>' +
    r("wachtlijst", "", "&#9776;", "Aanmeldingen") +
    '<div class="kop">Filters</div>' +
    r("lijst", "mijn", "&#9733;", "Mijn items", tel((i) => isOpen(i) && i.in_behandeling_door === st.toestand.naam)) +
    r("lijst", "afgehandeld", "&#10003;", "Afgehandeld") +
    '<div class="voet"><div class="kop">Beheer</div>' +
    (st.toestand.rol === "beheerder" ? r("instellingen", "", "&#9881;", "Instellingen") + r("gebruikers", "", "&#128101;", "Gebruikers") : "") + r("sleutels", "", "&#128273;", "Sleutels") +
    (st.toestand.modus === "demo" ? '<div class="nav" id="demo-meer"><span class="ic">+</span>Demo: nieuwe voorbeelden</div>' : "") + "</div>";
  $("nav").querySelectorAll(".nav[data-p]").forEach((el) => el.onclick = () => {
    st.pagina = el.dataset.p; if (el.dataset.f) st.filter = el.dataset.f; st.sel = null;
    if (st.pagina === "instellingen") return tekenInstellingen();
    if (st.pagina === "sleutels") return tekenSleutels();
    teken();
  });
  const dm = $("demo-meer"); if (dm) dm.onclick = async () => { await api().demo_voorbeelden(); vernieuw(false); };
}

/* ---------- wachtlijst ---------- */
let wachtForm = false;
async function tekenWachtlijst() {
  zetKop("Team", "Wachtlijst");
  const r = await api().wachtlijst();
  if (st.pagina !== "wachtlijst") return;
  if (r.fout) { $("inhoud").innerHTML = `<div class="leeg">${esc(r.fout)}</div>`; return; }
  const rang = { hoog: 0, normaal: 1, laag: 2 };
  const volgorde = (a, b) => (rang[a.urgentie] - rang[b.urgentie]) || a.created_at.localeCompare(b.created_at);
  // Per behandelaar (in de volgorde van de instellingen); zonder voorkeur onderaan.
  const groepen = [...r.behandelaars, ""].map((n) => ({ naam: n, items: r.items.filter((i) => (i.behandelaar || "") === n).sort(volgorde) }))
    .concat(r.items.filter((i) => i.behandelaar && !r.behandelaars.includes(i.behandelaar)).length
      ? [{ naam: "(onbekende behandelaar)", items: r.items.filter((i) => i.behandelaar && !r.behandelaars.includes(i.behandelaar)).sort(volgorde) }] : [])
    .filter((g) => g.items.length);
  const opties = (lijst2, kies, leeg) => (leeg ? [`<option value="">${leeg}</option>`] : []).concat(lijst2.map((x) => `<option value="${esc(x)}"${x === kies ? " selected" : ""}>${esc(x)}</option>`)).join("");
  const formulier = wachtForm ? `<div class="kaart"><h2>Nieuwe aanmelding</h2>
    <div class="twee"><div><label>Naam</label><input id="wf-naam"></div><div><label>Telefoon</label><input id="wf-tel"></div></div>
    <div class="twee"><div><label>E-mail</label><input id="wf-mail"></div><div><label>Klachtgebied</label><select id="wf-geb">${opties(r.gebieden, "", "Kies…")}</select></div></div>
    <div class="twee"><div><label>Urgentie</label><select id="wf-urg">${opties(r.urgenties, "normaal", "")}</select></div><div><label>Behandelaar</label><select id="wf-beh">${opties(r.behandelaars, "", "Geen voorkeur")}</select></div></div>
    <label>Notitie (kort)</label><input id="wf-not">
    <div class="rij"><button class="knop p" id="wf-ok">Opslaan</button><button class="knop" id="wf-weg">Annuleren</button></div></div>` : "";
  const rij = (i) => `<tr style="${i.urgentie === "hoog" ? "background:#fdf0db" : ""}">
    <td><b>${esc(i.naam)}</b><div class="zacht" style="font-size:12px">${esc(i.telefoon)} · ${esc(i.email)}</div></td>
    <td>${esc(i.klachtgebied)}</td><td>${esc(i.urgentie)}</td>
    <td>${tijd(i.created_at)}</td><td>${esc(i.notitie || "")}</td>
    <td><button class="knop klein gevaar" data-verw="${esc(i.id)}">Verwijderen</button></td></tr>`;
  const rijen = groepen.map((g) => `<tr><td colspan="6" style="background:#f4f1ea;font-weight:600">${esc(g.naam || "Geen voorkeur")} <span class="zacht" style="font-weight:400">(${g.items.length})</span></td></tr>`
    + g.items.map(rij).join("")).join("");
  $("inhoud").innerHTML = `<div class="detail"><div class="kaart"><div class="rij"><button class="knop p" id="wacht-nieuw">+ Nieuwe aanmelding</button>
    <span class="zacht" style="font-size:12.5px">Gegevens worden na ${r.bewaar_dagen / 7} weken automatisch verwijderd.</span></div></div>${formulier}
    <table class="sl"><tr><th>Naam</th><th>Klachtgebied</th><th>Urgentie</th><th>Sinds</th><th>Notitie</th><th></th></tr>
    ${rijen || '<tr><td colspan="6">Niemand op de wachtlijst.</td></tr>'}</table></div>`;
  $("wacht-nieuw").onclick = () => { wachtForm = true; tekenWachtlijst(); };
  if (wachtForm) {
    $("wf-weg").onclick = () => { wachtForm = false; tekenWachtlijst(); };
    $("wf-ok").onclick = async () => {
      const x = await api().wachtlijst_toevoegen({ naam: $("wf-naam").value, telefoon: $("wf-tel").value, email: $("wf-mail").value,
        klachtgebied: $("wf-geb").value, urgentie: $("wf-urg").value, behandelaar: $("wf-beh").value, notitie: $("wf-not").value });
      if (x.fout) { toast(x.fout); return; }
      wachtForm = false; tekenWachtlijst();
    };
  }
  $("inhoud").querySelectorAll("button[data-verw]").forEach((b) => b.onclick = async () => {
    if (!confirm("Deze aanmelding van de wachtlijst verwijderen?")) return;
    const x = await api().wachtlijst_verwijder(b.dataset.verw); if (x.fout) toast(x.fout);
    tekenWachtlijst();
  });
}

/* ---------- afwezigheid (vakantie, cursus, vrij) ---------- */
let afwForm = false;
function datumNL(d) { return new Date(d + "T12:00:00").toLocaleDateString("nl-NL", { weekday: "short", day: "numeric", month: "short", year: "numeric" }); }
async function tekenAfwezigheid() {
  zetKop("Team", "Afwezigheid");
  const r = await api().afwezigheid();
  if (st.pagina !== "afwezigheid") return;
  if (r.fout) { $("inhoud").innerHTML = `<div class="leeg">${esc(r.fout)}</div>`; return; }
  const opties = (paren, kies) => paren.map(([w, t]) => `<option value="${esc(w)}"${w === kies ? " selected" : ""}>${esc(t)}</option>`).join("");
  const formulier = afwForm ? `<div class="kaart"><h2>Afwezigheid invullen</h2>
    <div class="twee"><div><label>Wie</label><select id="af-wie">${opties(r.personen.map((n) => [n, n]), r.ik)}</select></div>
      <div><label>Soort</label><select id="af-soort">${opties(Object.entries(r.soorten), "vakantie")}</select></div></div>
    <div class="twee"><div><label>Van</label><input id="af-van" type="date" value="${esc(r.vandaag)}" min="${esc(r.vandaag)}"></div>
      <div><label>Tot en met</label><input id="af-tot" type="date" value="${esc(r.vandaag)}" min="${esc(r.vandaag)}"></div></div>
    <label>Opmerking (optioneel, bijv. "alleen ochtend")</label><input id="af-opm" maxlength="150">
    <p class="klein">Zet hier geen medische informatie neer, zoals ziekte.</p>
    <div class="rij"><button class="knop p" id="af-ok">Opslaan</button><button class="knop" id="af-weg">Annuleren</button></div></div>` : "";
  const nu = (a) => a.van <= r.vandaag && a.tot >= r.vandaag;
  const periode = (a) => a.van === a.tot ? datumNL(a.van) : `${datumNL(a.van)} t/m ${datumNL(a.tot)}`;
  const rij = (a) => `<tr style="${nu(a) ? "background:#fdf0db" : ""}">
    <td><span class="av" style="${kleur(a.persoon)};display:inline-flex;width:28px;height:28px;font-size:11px;vertical-align:middle;margin-right:6px">${esc(initialen(a.persoon))}</span> <b>${esc(a.persoon)}</b></td>
    <td>${esc(r.soorten[a.soort] || a.soort)}${nu(a) ? ' <span class="chip oranje">nu afwezig</span>' : ""}</td>
    <td>${esc(periode(a))}</td><td>${esc(a.opmerking || "")}</td>
    <td class="zacht" style="font-size:12px">${esc(a.door || "")}</td>
    <td><button class="knop klein gevaar" data-verw="${esc(a.id)}">Verwijderen</button></td></tr>`;
  $("inhoud").innerHTML = `<div class="detail"><div class="kaart"><div class="rij"><button class="knop p" id="afw-nieuw">+ Afwezigheid invullen</button>
    <span class="zacht" style="font-size:12.5px">Iedereen ziet deze lijst. Afgelopen periodes verdwijnen vanzelf.</span></div></div>${formulier}
    <table class="sl"><tr><th>Wie</th><th>Soort</th><th>Periode</th><th>Opmerking</th><th>Ingevuld door</th><th></th></tr>
    ${r.items.map(rij).join("") || '<tr><td colspan="6">Niemand staat als afwezig ingevuld.</td></tr>'}</table></div>`;
  $("afw-nieuw").onclick = () => { afwForm = true; tekenAfwezigheid(); };
  if (afwForm) {
    $("af-van").onchange = () => { if ($("af-tot").value < $("af-van").value) $("af-tot").value = $("af-van").value; $("af-tot").min = $("af-van").value; };
    $("af-weg").onclick = () => { afwForm = false; tekenAfwezigheid(); };
    $("af-ok").onclick = async () => {
      const x = await api().afwezigheid_toevoegen({ persoon: $("af-wie").value, soort: $("af-soort").value,
        van: $("af-van").value, tot: $("af-tot").value, opmerking: $("af-opm").value });
      if (x.fout) { toast(x.fout); return; }
      afwForm = false; toast("Afwezigheid opgeslagen"); tekenAfwezigheid();
    };
  }
  $("inhoud").querySelectorAll("button[data-verw]").forEach((b) => b.onclick = async () => {
    if (!confirm("Deze afwezigheid verwijderen?")) return;
    const x = await api().afwezigheid_verwijder(b.dataset.verw); if (x.fout) toast(x.fout);
    tekenAfwezigheid();
  });
}

/* ---------- eigen wachtwoord (ook verplicht bij een startwachtwoord) ---------- */
function tekenWachtwoordWijzigen() {
  $("nav").innerHTML = "";
  zetKop("Account", "Wachtwoord wijzigen");
  if ($("ww-oud")) return;   // niet opnieuw tekenen; anders verdwijnt wat je typt
  $("inhoud").innerHTML = `<div class="detail"><div class="kaart" style="max-width:460px">
    <h2>Kies een eigen wachtwoord</h2>
    <p class="zacht" style="font-size:13px">Je hebt een startwachtwoord gekregen. Kies nu een eigen wachtwoord van minimaal 10 tekens. Tot die tijd kun je niets anders doen.</p>
    <label>Huidig wachtwoord</label><input id="ww-oud" type="password" autofocus>
    <label>Nieuw wachtwoord</label><input id="ww-nieuw" type="password">
    <label>Nieuw wachtwoord herhalen</label><input id="ww-nieuw2" type="password">
    <div id="ww-fout" class="fout"></div>
    <button class="knop p breed" id="ww-ok">Opslaan</button></div></div>`;
  const opslaan = async () => {
    if ($("ww-nieuw").value !== $("ww-nieuw2").value) { $("ww-fout").textContent = "De nieuwe wachtwoorden zijn niet gelijk."; return; }
    const r = await api().wijzig_wachtwoord($("ww-oud").value, $("ww-nieuw").value);
    if (r.fout) { $("ww-fout").textContent = r.fout; return; }
    st.toestand = await api().toestand();
    startApp();
  };
  $("ww-ok").onclick = opslaan;
  $("ww-nieuw2").onkeydown = (e) => { if (e.key === "Enter") opslaan(); };
}

/* ---------- gebruikers (alleen beheerder) ---------- */
let resetVoor = null;
async function tekenGebruikers() {
  zetKop("Beheer", "Gebruikers");
  const r = await api().gebruikers();
  if (st.pagina !== "gebruikers") return;
  if (r.fout) { $("inhoud").innerHTML = `<div class="leeg">${esc(r.fout)}</div>`; return; }
  const rijen = r.gebruikers.map((g) => `<tr>
    <td><b>${esc(g.naam)}</b></td><td style="font-family:monospace">${esc(g.gebruikersnaam)}</td>
    <td>${g.rol === "beheerder" ? "Beheerder" : "Balie"}</td>
    <td>${g.moet_wijzigen ? '<span class="chip oranje">startwachtwoord</span>' : "Actief"}</td>
    <td>${g.gebruikersnaam === r.ik ? "" : `<button class="knop klein" data-reset="${esc(g.gebruikersnaam)}">Nieuw startwachtwoord</button>`}</td></tr>`).join("");
  const reset = resetVoor ? `<div class="kaart"><h2>Nieuw startwachtwoord voor ${esc(resetVoor)}</h2>
    <p class="zacht" style="font-size:13px">Dit zet de huidige sleutel van ${esc(resetVoor)} uit en maakt een nieuwe. Berichten die al binnen waren, kan ${esc(resetVoor)} daarna niet meer lezen.</p>
    <label>Startwachtwoord (minimaal 10 tekens)</label><input id="rs-ww" type="password">
    <div class="rij"><button class="knop gevaar" id="rs-ok">Reset</button><button class="knop" id="rs-weg">Annuleren</button></div></div>` : "";
  $("inhoud").innerHTML = `<div class="detail">
    <div class="kaart"><h2>Gebruikers op deze pc</h2>
      <table class="sl"><tr><th>Naam</th><th>Gebruikersnaam</th><th>Rol</th><th>Status</th><th></th></tr>${rijen}</table></div>
    ${reset}
    <div class="kaart"><h2>Nieuwe gebruiker</h2>
      <div class="twee"><div><label>Gebruikersnaam</label><input id="nu-gebr" placeholder="bijv. al"></div><div><label>Naam</label><input id="nu-naam" placeholder="Anoeska Louwsma"></div></div>
      <div class="twee"><div><label>Rol</label><select id="nu-rol"><option value="balie">Balie</option><option value="beheerder">Beheerder</option></select></div>
      <div><label>Startwachtwoord</label><input id="nu-ww" type="password"></div></div>
      <p class="zacht" style="font-size:12.5px">Die persoon kiest bij de eerste keer inloggen een eigen wachtwoord.</p>
      <button class="knop p" id="nu-ok">Gebruiker toevoegen</button></div></div>`;
  $("inhoud").querySelectorAll("button[data-reset]").forEach((b) => b.onclick = () => { resetVoor = b.dataset.reset; tekenGebruikers(); });
  if (resetVoor) {
    $("rs-weg").onclick = () => { resetVoor = null; tekenGebruikers(); };
    $("rs-ok").onclick = async () => {
      if (!confirm(`Nieuw startwachtwoord en nieuwe sleutel voor ${resetVoor}? Dit kan niet ongedaan worden gemaakt.`)) return;
      $("rs-ok").disabled = true; $("rs-ok").textContent = "Sleutel maken…";   // RSA-sleutel maken duurt even
      const x = await api().gebruiker_reset(resetVoor, $("rs-ww").value);
      if (x.fout) { toast(x.fout); $("rs-ok").disabled = false; $("rs-ok").textContent = "Reset"; return; }
      if (x.waarschuwing) toast(x.waarschuwing);
      resetVoor = null; tekenGebruikers();
    };
  }
  $("nu-ok").onclick = async () => {
    $("nu-ok").disabled = true; $("nu-ok").textContent = "Sleutel maken…";   // RSA-sleutel maken duurt even
    const x = await api().gebruiker_toevoegen($("nu-gebr").value, $("nu-naam").value, $("nu-rol").value, $("nu-ww").value);
    if (x.fout) { toast(x.fout); $("nu-ok").disabled = false; $("nu-ok").textContent = "Gebruiker toevoegen"; return; }
    tekenGebruikers();
  };
}

function zetKop(eyebrow, titel) { $("kop-eyebrow").textContent = eyebrow; $("kop-titel").textContent = titel; }

/* ---------- dagstart ---------- */
function tekenDagstart() {
  const vandaag = new Date().toLocaleDateString("nl-NL", { weekday: "long", day: "numeric", month: "long" });
  zetKop("Dagstart", vandaag.charAt(0).toUpperCase() + vandaag.slice(1));
  const open = st.items.filter(isOpen), lang = st.items.filter(teLang);
  const sinds = st.items.filter((i) => (Date.now() - new Date(i.created_at)) / 36e5 < 24);
  const afm = open.filter((i) => i.kind === "afmelding" && i.status === "nieuw");
  const uur = new Date().getHours(); const groet = uur < 12 ? "Goedemorgen" : uur < 18 ? "Goedemiddag" : "Goedenavond";
  const regel = (i, rechts) => `<div class="regel" data-id="${i.id}"><span class="dot${teLang(i) ? " oranje" : ""}"></span><span style="flex:1"><b>${esc(naam(i))}</b> · ${esc(KIND[i.kind])}${i.kind === "afmelding" ? " · " + esc(i.wanneer) : ""}</span>${rechts}</div>`;
  $("inhoud").innerHTML = `<div class="detail" style="gap:16px">
    <div><div class="eyebrow">${esc(vandaag)}</div><h1 style="font-size:26px">${groet}, ${esc(st.toestand.naam)}</h1></div>
    <div class="grid4">
      <div class="kaart tegel"><b>${open.length}</b><span>open verzoeken</span></div>
      <div class="kaart tegel"><b>${sinds.length}</b><span>binnen in de laatste 24 uur</span></div>
      <div class="kaart tegel"><b style="color:#c47e12">${afm.length}</b><span>nieuwe afmeldingen</span></div>
      <div class="kaart tegel"><b>${lang.length}</b><span>langer dan ${st.teLang} uur open</span></div>
    </div>
    ${kaartBerichten()}
    <div class="twee">
      <div class="kaart"><h2>&#9888; Te lang open</h2>${lang.length ? lang.map((i) => regel(i, `<span class="chip">${Math.round(i.uren_open)} uur</span>`)).join("") : '<div class="zacht">Niets blijft liggen. Goed bezig.</div>'}</div>
      <div class="kaart"><h2>&#128336; Laatste 24 uur</h2>${sinds.length ? sinds.slice(0, 8).map((i) => regel(i, `<span style="font-size:12px;color:#8a8a8a">${tijd(i.created_at)}</span>`)).join("") : '<div class="zacht">Nog niets binnengekomen.</div>'}</div>
    </div></div>`;
  $("inhoud").querySelectorAll(".regel[data-id]").forEach((el) => el.onclick = () => { st.pagina = "lijst"; st.filter = "alles"; st.sel = el.dataset.id; teken(); });
  $("inhoud").querySelectorAll(".regel[data-bid]").forEach((el) => el.onclick = () => { st.pagina = "berichten"; st.berSel = el.dataset.bid; st.nieuwBericht = null; teken(); });
}

/* ---------- lijst + detail ---------- */
function gefilterd() {
  const z = st.zoek.toLowerCase();
  return st.items.filter((i) => {
    if (st.filter === "afgehandeld") { if (i.status !== "afgehandeld") return false; }
    else if (!isOpen(i)) return false;
    if (["terugbel", "vraag", "afmelding"].includes(st.filter) && i.kind !== st.filter) return false;
    if (st.filter === "mijn" && i.in_behandeling_door !== st.toestand.naam) return false;
    if (z && !(JSON.stringify(i.g || {}).toLowerCase().includes(z))) return false;
    return true;
  });
}

function tekenLijst() {
  const titels = { alles: "Alle open verzoeken", terugbel: "Terugbelverzoeken", vraag: "Vragen", afmelding: "Afmeldingen", mijn: "Mijn items", afgehandeld: "Afgehandeld" };
  zetKop("Balie-inbox", titels[st.filter]);
  const lijst = gefilterd();
  if (!$("zoek")) {
    $("inhoud").innerHTML = `<div class="lijst"><div class="zoek"><input id="zoek" placeholder="Zoeken op naam of nummer…"><button class="knop p" id="ververs">&#8635; Vernieuwen</button></div><div class="items" id="items"></div></div><div class="detail" id="detail"></div>`;
    $("zoek").oninput = (e) => { st.zoek = e.target.value; tekenLijst(); };
    $("ververs").onclick = () => vernieuw(false);
  }
  $("zoek").value = st.zoek;
  $("items").innerHTML = lijst.length ? lijst.map((i) => `
    <div class="item${i.id === st.sel ? " sel" : ""}${i.status === "afgehandeld" ? " af" : ""}" data-id="${i.id}">
      <div class="av" style="${kleur(naam(i))}">${esc(initialen(naam(i)))}</div>
      <div style="flex:1;min-width:0"><div class="r1">${i.status === "nieuw" ? `<span class="dot${teLang(i) ? " oranje" : ""}"></span>` : ""}<span class="${i.status === "nieuw" ? "vet" : ""}">${esc(naam(i))}</span>
      <span class="tag k-${i.status === "afgehandeld" ? "af" : i.kind}">${i.status === "afgehandeld" ? "Afgehandeld" : KIND[i.kind]}</span>${i.bron === "email" ? '<span class="tag k-vraag">E-mail</span>' : ""}<span class="t">${tijd(i.created_at)}</span></div>
      <div class="r2">${esc(samenvatting(i))}</div></div></div>`).join("") : '<div class="leeg">Niets te zien hier.</div>';
  $("items").querySelectorAll(".item").forEach((el) => el.onclick = () => { if (st.sel !== el.dataset.id) st.antwoord = null; st.sel = el.dataset.id; tekenLijst(); });
  tekenDetail();
}

function tekenDetail() {
  const it = st.items.find((i) => i.id === st.sel);
  const d = $("detail");
  if (!it) { d.innerHTML = '<div class="leeg"><div style="font-size:28px">&#9993;</div>Kies een verzoek uit de lijst.</div>'; return; }
  const g = it.g;
  if (!g) { d.innerHTML = `<div class="leeg">Dit verzoek is versleuteld voor sleutels die op het moment van insturen actief waren. Deze pc kan het niet lezen.<br><br><button class="knop gevaar" id="weg">Verwijderen</button></div>`; $("weg").onclick = () => verwijder(it); return; }
  const v = [];
  const veld = (l, w) => { if (w) v.push(`<span>${l}</span><span>${esc(w)}</span>`); };
  if (it.kind === "afmelding") { veld("Afspraak", it.wanneer); veld("Behandelaar", g.behandelaar || "Weet ik niet"); veld("Reden", g.reden_categorie); }
  if (it.kind === "terugbel") { veld("Onderwerp", ONDERWERP[g.onderwerp] || g.onderwerp); veld("Bereikbaar", g.bereikbaar); veld("Voorkeur", g.behandelaar); veld("Verwijzing", g.verwijzing === "ja" ? "Ja" : g.verwijzing === "nee" ? "Nee" : ""); }
  veld("Telefoon", g.telefoon); veld("E-mail", g.email); veld("Bericht", g.bericht);
  const mijn = it.in_behandeling_door === st.toestand.naam;
  const opties = Object.entries(STATUS).map(([k, l]) => `<option value="${k}"${k === it.status ? " selected" : ""}>${l}</option>`).join("");
  const beh = ['<option value="">Niemand</option>', ...st.behandelaars.map((b) => `<option${b === it.toegewezen ? " selected" : ""}>${esc(b)}</option>`)].join("");
  d.innerHTML = `
    <div class="dkop"><div class="av groot" style="${kleur(g.naam)}">${esc(initialen(g.naam))}</div>
      <div><div class="eyebrow">${KIND[it.kind]}</div><h1>${esc(g.naam)}</h1><div class="zacht" style="font-size:13px">Ontvangen ${tijd(it.created_at)} ${it.bron === "email" ? "per e-mail" : it.bron === "balie" ? "aan de balie" : "via website"}</div></div>
      <div class="acties"><button class="knop" id="pak">${mijn ? "&#10005; Loslaten" : "&#9733; Ik pak hem"}</button>${g.telefoon ? `<button class="knop p" id="bel">&#9742; Bel ${esc(g.telefoon)}</button>` : ""}</div></div>
    ${it.laat ? '<div class="banner">&#9888; Afgemeld binnen 24 uur voor de afspraak</div>' : ""}
    ${it.bron === "email" && it.kind === "afmelding" ? `<div class="banner blauw">Automatisch herkend uit een e-mail. Controleer ${it.wanneer === "datum onbekend" || !g.behandelaar ? "<b>datum, tijd en behandelaar</b>" : "datum, tijd en behandelaar"} in het bericht hieronder.</div>` : ""}
    ${it.in_behandeling_door && !mijn ? `<div class="banner blauw">In behandeling door ${esc(it.in_behandeling_door)}</div>` : ""}
    <div class="kaart velden">${v.join("")}</div>
    <div id="antwoord-paneel"></div>
    <div class="rij"><label style="margin:0">Status</label><select id="status" style="width:auto">${opties}</select>
      <label style="margin:0 0 0 10px">Toewijzen aan</label><select id="toewijs" style="width:auto">${beh}</select>
      ${g.email ? `<button class="knop" id="antwoord-knop">&#9993; Antwoorden per mail</button>` : ""}
      <button class="knop" id="naar-collega">&#128172; Bericht aan collega</button>
      <button class="knop gevaar" id="weg" style="margin-left:auto">Verwijderen</button></div>
    <div class="kaart"><h2>Notities <span class="chip on" style="font-size:10.5px">&#128274; versleuteld</span></h2>
      ${it.notities.map((n) => `<div class="notitie"><div class="wie">${esc(n.wie)} · ${tijd(n.t)}</div>${esc(n.tekst)}</div>`).join("") || '<div class="zacht" style="font-size:13px">Nog geen notities.</div>'}
      <div class="rij" style="margin-top:10px"><input id="nieuwe-notitie" placeholder="Bijv. voicemail ingesproken, belt morgen terug" style="flex:1"><button class="knop" id="notitie-knop">Toevoegen</button></div></div>
    <div class="kaart log"><h2 style="margin-bottom:4px">Logboek</h2>${it.log.map((l) => `<div>${tijd(l.t)} · ${esc(l.tekst)}${l.wie && l.wie !== "website" ? " · " + esc(l.wie) : ""}</div>`).join("")}</div>`;
  $("pak").onclick = () => bijwerken(it, { in_behandeling_door: mijn ? null : st.toestand.naam }, mijn ? "Losgelaten" : "Opgepakt");
  if ($("bel")) $("bel").onclick = async () => { const r = await api().bel(g.telefoon); if (r.fout) toast(r.fout); else bijwerken(it, {}, "Gebeld"); };
  if ($("antwoord-knop")) $("antwoord-knop").onclick = () => openAntwoord(it);
  if (st.antwoord && st.antwoord.id === it.id) tekenAntwoord(it);
  $("naar-collega").onclick = () => { st.pagina = "berichten"; st.berSel = null; st.nieuwBericht = { aan: "", item_id: it.id, tekst: `Over ${g.naam} (${KIND[it.kind].toLowerCase()}): ` }; teken(); };
  $("status").onchange = (e) => bijwerken(it, { status: e.target.value }, `Status: ${STATUS[e.target.value]}`);
  $("toewijs").onchange = (e) => bijwerken(it, { toegewezen: e.target.value || null }, e.target.value ? `Toegewezen aan ${e.target.value}` : "Toewijzing verwijderd");
  $("weg").onclick = () => verwijder(it);
  const nt = async () => { const t = $("nieuwe-notitie").value; const r = await api().notitie(it.id, t); if (r.fout) toast(r.fout); else vernieuw(false); };
  $("notitie-knop").onclick = nt; $("nieuwe-notitie").onkeydown = (e) => { if (e.key === "Enter") nt(); };
}

async function bijwerken(it, velden, logtekst) {
  const r = await api().werk_bij(it.id, velden, logtekst);
  if (r.fout) toast(r.fout); else vernieuw(false);
}
async function verwijder(it) {
  if (!confirm("Dit verzoek definitief verwijderen? Dit kan niet ongedaan worden gemaakt.")) return;
  const r = await api().verwijder(it.id); if (r.fout) toast(r.fout); else { st.sel = null; vernieuw(false); }
}

/* ---------- instellingen ---------- */
async function tekenInstellingen() {
  tekenNav(); zetKop("Beheer", "Instellingen");
  const c = await api().instellingen();
  $("inhoud").innerHTML = `<div class="detail"><div class="twee">
    <div class="kaart"><h2>Behandelaars</h2><p class="zacht" style="font-size:12.5px;margin:0">Eén per regel: <b>Naam = e-mailadres</b>, met de naam precies zoals op de website. Zonder e-mailadres kun je wel toewijzen, maar gaat er geen afmeldmail.</p>
      <textarea id="i-beh" rows="6" style="margin-top:8px">${esc(c.behandelaars)}</textarea>
      <label>Elke hoeveel seconden ophalen</label><input id="i-int" type="number" min="10" value="${c.interval_sec}">
      <label>Na hoeveel uur is iets "te lang open"</label><input id="i-lang" type="number" min="1" value="${c.te_lang_uur}"></div>
    <div class="kaart"><h2>Mail</h2><p class="zacht" style="font-size:12.5px;margin:0">Gebruikt voor de afmeldmail en voor "Antwoorden per mail".</p>
      <div class="keuze"><label><input type="checkbox" id="i-aan" ${c.smtp.aan ? "checked" : ""}> Bij een afmelding een kale mail naar de behandelaar sturen</label></div>
      <label>Mailserver (SMTP)</label><input id="i-srv" value="${esc(c.smtp.server)}" placeholder="mail.fysiotherapie-rozengracht.nl">
      <label>Poort</label><input id="i-poort" type="number" value="${esc(c.smtp.poort)}">
      <label>Gebruikersnaam</label><input id="i-gebr" value="${esc(c.smtp.gebruiker)}">
      <label>Wachtwoord ${c.smtp_ww_ingesteld ? '<span class="chip on">&#10003; opgeslagen</span>' : ""}</label><input id="i-ww" type="password" placeholder="${c.smtp_ww_ingesteld ? "•••••••• opgeslagen (alleen invullen om te wijzigen)" : ""}">
      <label>Afzender</label><input id="i-afz" value="${esc(c.smtp.afzender)}">
      <div class="rij" style="margin-top:10px"><input id="i-test" placeholder="Testmail naar…" style="flex:1"><button class="knop" id="i-testknop">Test</button></div>
      <h2 style="margin-top:18px">Mailbox scannen op afmeldingen</h2>
      <p class="zacht" style="font-size:12.5px;margin:0">Het programma leest elke 2 minuten de inbox van dit mailaccount (alleen lezen; mails blijven staan en ongelezen). Een herkende afmelding komt versleuteld in de inbox en stuurt, als dat aan staat, de kale afmeldmail naar de behandelaar. Werkt ook met het venster dicht, zolang het programma ontgrendeld is.</p>
      <div class="keuze"><label><input type="checkbox" id="i-scan" ${c.smtp.scan ? "checked" : ""}> Mailbox scannen op afmeldingen</label></div>
      <div class="twee"><div><label>IMAP-server (leeg = zelfde als mailserver)</label><input id="i-imap" value="${esc(c.smtp.imap_server || "")}"></div>
      <div><label>IMAP-poort</label><input id="i-imappoort" type="number" value="${esc(c.smtp.imap_poort || 993)}"></div></div>
      <div class="rij" style="margin-top:10px"><button class="knop" id="i-scanknop">Nu scannen</button><span class="zacht" id="i-scaninfo" style="font-size:12px"></span></div></div></div>
    <div class="kaart"><h2>AI-concepten voor antwoorden</h2>
      <p class="zacht" style="font-size:12.5px;margin:0">Bij "Antwoorden per mail" kan de AI (Claude van Anthropic) een concept schrijven. Het programma haalt eerst naam, contactgegevens, adres en datums weg en maakt beroep, werkgever, ziekenhuis en leeftijd algemener. Alleen die geanonimiseerde vraag en de praktijkinformatie hieronder gaan naar de AI. De balie leest het concept altijd na.</p>
      <div class="keuze"><label><input type="checkbox" id="ai-aan" ${c.ai.aan ? "checked" : ""}> AI-concepten gebruiken</label></div>
      <div class="twee"><div><label>API-sleutel ${c.ai.sleutel_ingesteld ? '<span class="chip on">&#10003; opgeslagen</span>' : '<span class="chip oranje">nog niet ingesteld</span>'}</label><input id="ai-sleutel" type="password" placeholder="${c.ai.sleutel_ingesteld ? "•••••••• opgeslagen (alleen invullen om te wijzigen)" : "sk-ant-…"}"></div>
      <div><label>Model</label><input id="ai-model" value="${esc(c.ai.model)}"></div></div>
      <label>Praktijkinformatie voor de AI (tarieven, vergoedingen, openingstijden; geen patiëntgegevens)</label>
      <textarea id="ai-info" rows="7">${esc(c.ai.info)}</textarea></div>
    <div class="kaart"><h2>${c.modus === "demo" ? "Koppelen aan de website" : "Websitekoppeling wijzigen"}</h2>
      <p class="zacht" style="font-size:12.5px;margin:0">${c.modus === "demo"
        ? "Je oefent nu met demo-gegevens. Koppel dit programma aan de echte website; je naam, sleutel en wachtwoord blijven hetzelfde. De demo-verzoeken worden verwijderd."
        : "Pas het websiteadres of het token aan. Daarna pingt het programma de site, en registreert het de sleutels van deze pc opnieuw. Let op: nieuwe sleutels staan op de site uit tot een beheerder ze aanzet (WordPress › Instellingen › Rozengracht Inbox)."}</p>
      <div class="twee" style="margin-top:6px"><div><label>Websiteadres</label><input id="k-url" value="${c.modus === "demo" ? "" : esc(c.site_url || "")}" placeholder="https://www.fysiotherapie-rozengracht.nl"></div>
      <div><label>API-token</label><input id="k-token" type="password" placeholder="${c.modus === "demo" ? "" : "Vul het (nieuwe) token in"}"></div></div>
      <div class="rij" style="margin-top:12px"><button class="knop p" id="k-knop">${c.modus === "demo" ? "Koppelen" : "Opslaan en opnieuw koppelen"}</button><span id="k-fout" class="fout" style="margin:0"></span></div></div>
    <div class="rij"><button class="knop p" id="i-bewaar">Opslaan</button><button class="knop" id="i-lnk">Snelkoppeling op bureaublad</button><span class="zacht" style="font-size:12px">Gegevens van deze pc staan in ${esc(c.map)} · sleutel ${esc(c.kid)} · ${c.modus === "demo" ? "demo-modus" : esc(c.site_url)}</span></div></div>`;
  const verzamel = () => ({ behandelaars: $("i-beh").value, interval_sec: $("i-int").value, te_lang_uur: $("i-lang").value,
    ai: { aan: $("ai-aan").checked, sleutel: $("ai-sleutel").value, model: $("ai-model").value.trim(), info: $("ai-info").value },
    smtp: { aan: $("i-aan").checked, server: $("i-srv").value.trim(), poort: parseInt($("i-poort").value) || 587, gebruiker: $("i-gebr").value.trim(), wachtwoord: $("i-ww").value, afzender: $("i-afz").value.trim(),
      scan: $("i-scan").checked, imap_server: $("i-imap").value.trim(), imap_poort: parseInt($("i-imappoort").value) || 993 } });
  $("i-bewaar").onclick = async () => { const r = await api().bewaar_instellingen(verzamel()); if (r.fout) toast(r.fout); else { st.interval = Math.max(10, parseInt($("i-int").value) || 30); toast("Opgeslagen"); tekenInstellingen(); } };
  if ($("k-knop")) $("k-knop").onclick = async () => {
    $("k-fout").textContent = ""; $("k-knop").textContent = "Koppelen…";
    const r = await api().koppel_website($("k-url").value, $("k-token").value);
    $("k-knop").textContent = "Koppelen";
    if (r.fout) { $("k-fout").textContent = r.fout; return; }
    st.toestand = await api().toestand(); $("demo-label").classList.add("verborgen");
    st.items = []; st.gezien = null; st.pagina = "dagstart"; toast("Gekoppeld aan de website"); vernieuw(true);
  };
  $("i-lnk").onclick = async () => { const r = await api().snelkoppeling(); toast(r.fout || "Snelkoppeling staat op het bureaublad"); };
  $("i-scanknop").onclick = async () => {
    await api().bewaar_instellingen(verzamel()); $("i-scaninfo").textContent = "Bezig…";
    const r = await api().scan_nu();
    $("i-scaninfo").textContent = r.fout || `${r.bekeken} mails bekeken, ${r.nieuw} nieuwe afmelding(en) gevonden.`;
    if (!r.fout && r.nieuw) vernieuw(false);
  };
  $("i-testknop").onclick = async () => { await api().bewaar_instellingen(verzamel()); const r = await api().test_mail($("i-test").value.trim()); toast(r.fout || "Testmail verstuurd"); };
}

async function tekenSleutels() {
  tekenNav(); zetKop("Beheer", "Sleutels");
  const r = await api().sleutels();
  if (r.fout) { $("inhoud").innerHTML = `<div class="leeg">${esc(r.fout)}</div>`; return; }
  $("inhoud").innerHTML = `<div class="detail"><div class="kaart"><h2>Actieve sleutels</h2>
    <p class="zacht" style="font-size:12.5px">Het formulier op de website versleutelt voor alle actieve sleutels. Gaat een collega weg of raakt een pc kwijt? Zet die sleutel uit; nieuwe verzoeken zijn dan niet meer leesbaar met die sleutel. Een nieuwe pc of collega installeert dit programma en maakt zelf een sleutel aan; die leest alleen verzoeken van daarna.</p>
    <table class="sl"><tr><th>Naam</th><th>Sleutel</th><th>Sinds</th><th>Status</th><th></th></tr>
    ${r.keys.map((k) => `<tr><td><b>${esc(k.naam)}</b>${(r.eigen || []).includes(k.kid) ? ' <span class="chip on">deze pc</span>' : ""}</td><td style="font-family:monospace">${esc(k.kid)}</td><td>${k.created_at ? tijd(k.created_at) : ""}</td><td>${k.actief ? "Actief" : "Uit"}</td>
      <td>${(r.eigen || []).includes(k.kid) || st.toestand.rol !== "beheerder" ? "" : `<button class="knop klein" data-kid="${esc(k.kid)}" data-a="${k.actief ? 0 : 1}">${k.actief ? "Uitzetten" : "Aanzetten"}</button>`}</td></tr>`).join("")}</table></div></div>`;
  $("inhoud").querySelectorAll("button[data-kid]").forEach((b) => b.onclick = async () => {
    const uitzetten = b.dataset.a === "0";
    if (uitzetten && !confirm("Deze sleutel uitzetten? Er komen dan geen nieuwe verzoeken of berichten meer binnen voor deze pc of collega. Wat al binnen is, blijft leesbaar voor wie de privésleutel heeft. Een uitgezette sleutel kun je weer aanzetten.")) return;
    const x = await api().zet_sleutel(b.dataset.kid, b.dataset.a === "1"); if (x.fout) toast(x.fout); tekenSleutels();
  });
}


/* ---------- berichten en herinneringen ---------- */
function isDue(b) { return b.herinnering && !b.klaar && new Date(b.herinner_op) <= new Date(); }
function ongelezen(b) { return b.voor_mij && !b.van_mij && !b.gelezen && !b.klaar; }
function aantalBerichten() { return st.berichten.filter((b) => ongelezen(b) || isDue(b)).length; }
function wieTekst(b) {
  if (b.herinnering) return "Herinnering";
  if (b.van_mij) return "Aan " + (b.aan === "*" ? "iedereen" : b.aan);
  return b.van + (b.aan === "*" ? " → iedereen" : "");
}
function wanneer(iso) {
  const d = new Date(iso);
  return d.toLocaleDateString("nl-NL", { weekday: "short", day: "numeric", month: "short" }) + " " + d.toLocaleTimeString("nl-NL", { hour: "2-digit", minute: "2-digit" });
}

async function haalBerichten(eerste) {
  const r = await api().berichten();
  if (r.fout) return;
  const nieuw = r.berichten.filter((b) => ongelezen(b) && st.berGezien && !st.berGezien.has(b.id));
  if (!eerste && nieuw.length) { api().piep(); toast(nieuw.length === 1 ? `Bericht van ${nieuw[0].van}: ${nieuw[0].tekst.slice(0, 60)}` : `${nieuw.length} nieuwe berichten`); }
  st.berGezien = new Set(r.berichten.map((b) => b.id));
  for (const b of r.berichten) {
    if (isDue(b) && !st.herGemeld.has(b.id)) { st.herGemeld.add(b.id); api().piep(); toast("Herinnering: " + b.tekst.slice(0, 80)); }
  }
  st.berichten = r.berichten;
}

function kaartBerichten() {
  const lijst = st.berichten.filter((b) => ongelezen(b) || isDue(b) || (b.herinnering && !b.klaar && new Date(b.herinner_op).toDateString() === new Date().toDateString()));
  if (!lijst.length) return "";
  return `<div class="kaart"><h2>&#128172; Berichten en herinneringen voor jou</h2>${lijst.slice(0, 6).map((b) => `
    <div class="regel" data-bid="${b.id}"><span class="dot${isDue(b) ? " oranje" : ""}"></span><span style="flex:1"><b>${esc(wieTekst(b))}</b> · ${esc(b.tekst.slice(0, 90))}</span>
    <span style="font-size:12px;color:#8a8a8a">${b.herinnering ? wanneer(b.herinner_op) : tijd(b.created_at)}</span></div>`).join("")}</div>`;
}

async function tekenBerichten() {
  zetKop("Team", "Berichten en herinneringen");
  if (!st.namen.length) { const n = await api().namen(); if (!n.fout) st.namen = n.namen; }
  const f = st.berFilter;
  const lijst = st.berichten.filter((b) => f === "voor" ? b.voor_mij && !b.herinnering && !b.van_mij
    : f === "verstuurd" ? b.van_mij && !b.herinnering
    : f === "herinneringen" ? b.herinnering : true)
    .sort((a, b) => f === "herinneringen" ? new Date(a.herinner_op) - new Date(b.herinner_op) : 0);
  const chip = (k, l) => `<button class="knop klein${f === k ? " p" : ""}" data-f="${k}">${l}</button>`;
  $("inhoud").innerHTML = `<div class="lijst">
      <div class="zoek" style="flex-wrap:wrap">${chip("voor", "Voor mij")}${chip("verstuurd", "Verstuurd")}${chip("herinneringen", "Herinneringen")}
        <button class="knop p" id="ber-nieuw" style="margin-left:auto">+ Nieuw</button></div>
      <div class="items">${lijst.length ? lijst.map((b) => `
        <div class="item${b.id === st.berSel ? " sel" : ""}${b.klaar ? " af" : ""}" data-bid="${b.id}">
          <div class="av" style="${b.herinnering ? "background:#fdf0db;color:#9a5f0c" : kleur(b.van)}">${b.herinnering ? "&#9200;" : esc(initialen(b.van_mij ? b.aan : b.van))}</div>
          <div style="flex:1;min-width:0"><div class="r1">${ongelezen(b) || isDue(b) ? `<span class="dot${isDue(b) ? " oranje" : ""}"></span>` : ""}
            <span class="${ongelezen(b) ? "vet" : ""}">${esc(wieTekst(b))}</span>${b.item_id ? '<span class="tag k-terugbel">Verzoek</span>' : ""}
            <span class="t">${b.herinnering ? wanneer(b.herinner_op) : tijd(b.created_at)}</span></div>
          <div class="r2">${esc(b.tekst)}</div></div></div>`).join("") : '<div class="leeg">Niets hier.</div>'}</div></div>
    <div class="detail" id="ber-detail"></div>`;
  $("inhoud").querySelectorAll("button[data-f]").forEach((b) => b.onclick = () => { st.berFilter = b.dataset.f; st.berSel = null; tekenBerichten(); });
  $("ber-nieuw").onclick = () => { st.berSel = null; st.nieuwBericht = { aan: st.berFilter === "herinneringen" ? "__ik" : "", tekst: "" }; tekenBerichten(); };
  $("inhoud").querySelectorAll(".item[data-bid]").forEach((el) => el.onclick = () => { st.berSel = el.dataset.bid; st.nieuwBericht = null; tekenBerichten(); });
  const b = st.berichten.find((x) => x.id === st.berSel);
  if (b) tekenBericht(b); else tekenNieuwBericht();
}

async function tekenBericht(b) {
  if (ongelezen(b)) { await api().bericht_bij(b.id, { gelezen: true }); b.gelezen = true; tekenNav(); }
  const it = b.item_id && st.items.find((i) => i.id === b.item_id);
  $("ber-detail").innerHTML = `
    <div class="dkop"><div class="av groot" style="${b.herinnering ? "background:#fdf0db;color:#9a5f0c" : kleur(b.van)}">${b.herinnering ? "&#9200;" : esc(initialen(b.van))}</div>
      <div><div class="eyebrow">${b.herinnering ? "Herinnering" : "Bericht"}</div><h1>${esc(wieTekst(b))}</h1>
      <div class="zacht" style="font-size:13px">${b.herinnering ? "Voor " + wanneer(b.herinner_op) : "Verstuurd " + wanneer(b.created_at)}</div></div></div>
    ${isDue(b) ? '<div class="banner">&#9200; Deze herinnering staat klaar</div>' : ""}
    <div class="kaart" style="white-space:pre-wrap;line-height:1.6">${esc(b.tekst)}</div>
    ${it ? `<div class="kaart rij"><span class="tag k-${it.kind}">${KIND[it.kind]}</span><span style="flex:1">${esc(naam(it))}</span><button class="knop klein" id="ber-item">Verzoek openen</button></div>` : ""}
    ${b.van_mij && !b.herinnering ? `<div class="zacht" style="font-size:12.5px">Gelezen door: ${b.gelezen_door.length ? esc(b.gelezen_door.join(", ")) : "nog niemand"}</div>` : ""}
    <div class="rij">
      ${!b.van_mij ? `<button class="knop p" id="ber-antw">Antwoorden</button>` : ""}
      <button class="knop" id="ber-klaar">${b.klaar ? "Weer openzetten" : "&#10003; Klaar"}</button>
      ${b.van_mij ? '<button class="knop gevaar" id="ber-weg">Verwijderen</button>' : ""}</div>`;
  if ($("ber-item")) $("ber-item").onclick = () => { st.pagina = "lijst"; st.filter = "alles"; st.sel = it.id; teken(); };
  if ($("ber-antw")) $("ber-antw").onclick = () => { st.berSel = null; st.nieuwBericht = { aan: b.van, item_id: b.item_id, tekst: "" }; tekenBerichten(); };
  $("ber-klaar").onclick = async () => { const r = await api().bericht_bij(b.id, { klaar: !b.klaar }); if (r.fout) toast(r.fout); await haalBerichten(true); teken(); };
  if ($("ber-weg")) $("ber-weg").onclick = async () => {
    if (!confirm("Dit bericht verwijderen?")) return;
    const r = await api().verwijder_bericht(b.id); if (r.fout) toast(r.fout); st.berSel = null; await haalBerichten(true); teken();
  };
}

function tekenNieuwBericht() {
  const nb = st.nieuwBericht || { aan: "", tekst: "" };
  const it = nb.item_id && st.items.find((i) => i.id === nb.item_id);
  const opties = [`<option value="">Kies…</option>`, `<option value="__ik"${nb.aan === "__ik" ? " selected" : ""}>Mezelf (herinnering)</option>`,
    `<option value="*"${nb.aan === "*" ? " selected" : ""}>Iedereen</option>`,
    ...st.namen.map((n) => `<option${n === nb.aan ? " selected" : ""}>${esc(n)}</option>`)].join("");
  const morgen = new Date(Date.now() + 864e5); morgen.setHours(9, 0, 0, 0);
  const pad = (x) => String(x).padStart(2, "0");
  const lokaal = `${morgen.getFullYear()}-${pad(morgen.getMonth() + 1)}-${pad(morgen.getDate())}T09:00`;
  $("ber-detail").innerHTML = `<div class="kaart" style="max-width:640px">
    <h2>Nieuw bericht</h2>
    <label for="nb-aan">Aan</label><select id="nb-aan">${opties}</select>
    <div id="nb-her-veld"><label for="nb-her">Herinner mij op</label><input id="nb-her" type="datetime-local" value="${lokaal}"></div>
    ${it ? `<label>Gekoppeld verzoek</label><div class="rij"><span class="tag k-${it.kind}">${KIND[it.kind]}</span><span>${esc(naam(it))}</span><button class="knop klein" id="nb-ontkoppel">Ontkoppelen</button></div>` : ""}
    <label for="nb-tekst">Bericht</label><textarea id="nb-tekst" rows="5" placeholder="Bijv. Wil je mevrouw Visser terugbellen? Ze is na 15:00 bereikbaar.">${esc(nb.tekst || "")}</textarea>
    <div id="nb-fout" class="fout"></div>
    <div class="rij"><button class="knop p" id="nb-stuur">Versturen</button><span class="zacht" style="font-size:12px">&#128274; Versleuteld; alleen ontvanger en jij kunnen het lezen.</span></div>
    ${!st.namen.length ? '<p class="klein">Er zijn nog geen andere collega\'s met een sleutel. Zodra iemand het programma installeert, verschijnt die hier.</p>' : ""}</div>`;
  const toonHer = () => $("nb-her-veld").classList.toggle("verborgen", $("nb-aan").value !== "__ik");
  $("nb-aan").onchange = () => { $("nb-fout").textContent = ""; toonHer(); }; toonHer();
  $("nb-tekst").oninput = () => { $("nb-fout").textContent = ""; if (st.nieuwBericht) st.nieuwBericht.tekst = $("nb-tekst").value; };
  if ($("nb-ontkoppel")) $("nb-ontkoppel").onclick = () => { nb.item_id = null; st.nieuwBericht = { ...nb, tekst: $("nb-tekst").value }; tekenNieuwBericht(); };
  $("nb-stuur").onclick = async () => {
    const aanKeuze = $("nb-aan").value, tekst = $("nb-tekst").value.trim();
    if (!aanKeuze) { $("nb-fout").textContent = "Kies aan wie het bericht is."; return; }
    if (!tekst) { $("nb-fout").textContent = "Typ een bericht."; return; }
    let her = null;
    if (aanKeuze === "__ik") {
      if (!$("nb-her").value) { $("nb-fout").textContent = "Kies wanneer je herinnerd wilt worden."; return; }
      her = new Date($("nb-her").value).toISOString();
    }
    const aan = aanKeuze === "__ik" ? st.toestand.naam : aanKeuze;
    $("nb-stuur").disabled = true;
    const r = await api().stuur_bericht(aan, tekst, nb.item_id || null, her);
    $("nb-stuur").disabled = false;
    if (r.fout) { $("nb-fout").textContent = r.fout; return; }
    st.nieuwBericht = null; st.berFilter = aanKeuze === "__ik" ? "herinneringen" : "verstuurd";
    toast(aanKeuze === "__ik" ? "Herinnering opgeslagen" : "Bericht verstuurd");
    await haalBerichten(true); tekenBerichten();
  };
}


/* ---------- updates ---------- */
async function controleerUpdate() {
  const r = await api().controleer_update();
  const el = $("update-balk");
  if (!r.beschikbaar) { if (el) el.remove(); return; }
  if (el) return;
  const balk = document.createElement("div");
  balk.id = "update-balk"; balk.className = "update-balk";
  balk.innerHTML = `<span>&#11015; Nieuwe versie <b>${esc(r.nieuw)}</b> beschikbaar (je hebt ${esc(r.huidig)}).</span><button class="knop p klein" id="update-knop">Bijwerken</button>`;
  document.querySelector(".kopbalk").after(balk);
  $("update-knop").onclick = async () => {
    $("update-knop").disabled = true; $("update-knop").textContent = "Bezig…";
    const x = await api().bijwerken();
    if (x.fout) { toast(x.fout); $("update-knop").disabled = false; $("update-knop").textContent = "Bijwerken"; return; }
    clearTimeout(st.timer);
    document.body.innerHTML = `<div class="volscherm"><div class="kaart midden" style="width:440px;text-align:center"><img src="logo.png" class="logo-groot"><h1>Bijgewerkt naar ${esc(x.versie)}</h1><p class="zacht">Het programma start opnieuw in een nieuw venster. Dit venster mag je sluiten.</p></div></div>`;
    setTimeout(() => window.close(), 4000);
  };
}


/* ---------- antwoorden per mail (met AI-concept) ---------- */
async function openAntwoord(it) {
  const r = await api().antwoord_voorbereiden(it.id);
  if (r.fout) { toast(r.fout); return; }
  st.antwoord = { id: it.id, ...r, tekst: `Beste ${r.naam},\n\n\n\nMet vriendelijke groet,\nFysiotherapie Rozengracht`, ai_gebruikt: false, afhandelen: true };
  tekenAntwoord(it);
  $("antwoord-paneel").scrollIntoView({ behavior: "smooth", block: "start" });
}

function markeer(t) {
  return esc(t).replace(/\[[A-Z-]+\]/g, (m) => `<span class="ph">${m}</span>`)
    .replace(/(iemand (?:in|bij|die)[^.,;]*?|kantoormedewerker|beroepschauffeur|een ziekenhuis|een school|werk bij een werkgever|in de (?:twintig|dertig|veertig|vijftig|zestig|zeventig|tachtig|negentig)|rond de twintig|minderjarig)(?=[\s.,;]|$)/g, (m) => `<span class="alg">${m}</span>`);
}

function tekenAntwoord(it) {
  const a = st.antwoord, p = $("antwoord-paneel");
  if (!p || !a) return;
  p.innerHTML = `<div class="kaart" style="display:flex;flex-direction:column;gap:10px">
    <div class="rij"><h2 style="margin:0">Antwoorden per mail</h2><span class="zacht" style="font-size:12.5px">aan ${esc(a.aan)}${a.afzender ? " · vanaf " + esc(a.afzender) : ""}</span>
      <button class="knop klein" id="aw-sluit" style="margin-left:auto">Sluiten</button></div>
    ${a.ai_aan ? `<div class="ai-blok"><div class="rij" style="margin-bottom:6px"><b style="font-size:13px">&#128737; Dit gaat naar de AI</b>
        <span class="zacht" style="font-size:12px">${a.wijzigingen.length} gegevens weggehaald of algemener gemaakt</span></div>
      <div style="font-size:13px;line-height:1.6;white-space:pre-wrap">${markeer(a.tekst_ai)}</div>
      ${a.waarschuwing ? `<div class="banner" style="margin-top:8px">${esc(a.waarschuwing)}</div>` : ""}
      <button class="knop p klein" id="aw-ai" style="margin-top:8px">&#10024; Concept laten maken</button></div>` : ""}
    <label style="margin:0">Onderwerp</label><input id="aw-onderwerp" value="${esc(a.onderwerp)}">
    <label style="margin:0">Bericht</label><textarea id="aw-tekst" rows="10">${esc(a.tekst)}</textarea>
    <div class="keuze"><label><input type="checkbox" id="aw-af" ${a.afhandelen ? "checked" : ""}> Daarna op "Afgehandeld" zetten</label></div>
    <div id="aw-fout" class="fout" style="margin:0"></div>
    ${a.mail_klaar ? "" : '<div class="banner">De mailserver is nog niet ingesteld. Doe dat eerst bij Instellingen → Mail.</div>'}
    <div class="rij"><button class="knop p" id="aw-stuur">Versturen</button><span class="zacht" style="font-size:12px">Gewone mail: zet er geen medische details in.</span></div></div>`;
  $("aw-sluit").onclick = () => { st.antwoord = null; p.innerHTML = ""; };
  $("aw-onderwerp").oninput = (e) => a.onderwerp = e.target.value;
  $("aw-tekst").oninput = (e) => { a.tekst = e.target.value; $("aw-fout").textContent = ""; };
  $("aw-af").onchange = (e) => a.afhandelen = e.target.checked;
  if ($("aw-ai")) $("aw-ai").onclick = async () => {
    $("aw-ai").disabled = true; $("aw-ai").textContent = "Concept wordt gemaakt…";
    const r = await api().ai_concept(a.id, a.tekst_ai);
    $("aw-ai").disabled = false; $("aw-ai").innerHTML = "&#10024; Opnieuw maken";
    if (r.fout) { $("aw-fout").textContent = r.fout; return; }
    a.tekst = r.concept; a.ai_gebruikt = true; $("aw-tekst").value = r.concept; $("aw-tekst").focus();
  };
  $("aw-stuur").onclick = async () => {
    if (!confirm(`Dit antwoord versturen naar ${a.aan}?`)) return;
    $("aw-stuur").disabled = true;
    const r = await api().verstuur_antwoord(a.id, a.onderwerp, $("aw-tekst").value, a.afhandelen, a.ai_gebruikt);
    $("aw-stuur").disabled = false;
    if (r.fout) { $("aw-fout").textContent = r.fout; return; }
    toast("Antwoord verstuurd"); st.antwoord = null; vernieuw(false);
  };
}

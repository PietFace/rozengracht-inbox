import { SECTIES, verwerk, opmaak } from "./soep.js";

const $ = (id) => document.getElementById(id);
const SR = 16000;
const ta = Object.fromEntries(SECTIES.map((s) => [s, $("ta-" + s)]));

// ---------- contact met het programma (alleen deze pc) ----------
async function api(pad, post = false) {
  const r = await fetch(pad, post ? { method: "POST", headers: { "X-RV": "1" }, body: "[]" } : {});
  if (!r.ok) throw new Error("Programma gaf een fout (" + r.status + ")");
  return r.json();
}

function toon(id) {
  for (const x of ["setup", "laden", "hoofd"]) $(x).classList.toggle("verborgen", x !== id);
}
function fout(t) { $("fout").textContent = t || ""; }
function pct(vul, x) { vul.style.width = Math.max(0, Math.min(100, x)) + "%"; }
function mb(b) { return Math.round(b / 1048576) + " MB"; }

setInterval(() => api("/api/hartslag", true).catch(() => {}), 10000);
api("/api/hartslag", true).catch(() => {});
$("sluit").onclick = async () => { try { await api("/api/stop", true); } catch {} window.close(); };

// ---------- opstarten: model downloaden en laden ----------
let modelNaam = "whisper-small";

async function opstarten() {
  const s = await api("/api/status");
  $("versie").textContent = "v" + s.versie;
  modelNaam = s.model_naam;
  if (s.model) return laadModel();
  toon("setup");
  if (s.download.staat === "bezig") volgDownload();
}

$("download").onclick = async () => {
  fout("");
  $("download").disabled = true;
  await api("/api/download", true);
  volgDownload();
};

function volgDownload() {
  $("dl-balk").classList.remove("verborgen");
  const t = setInterval(async () => {
    const d = (await api("/api/status")).download;
    pct($("dl-vul"), d.totaal ? (d.gedaan / d.totaal) * 100 : 0);
    $("dl-tekst").textContent = d.staat === "bezig" ? `${d.bestand}: ${mb(d.gedaan)} van ${mb(d.totaal)}…` : "";
    if (d.staat === "klaar") { clearInterval(t); opstarten(); }
    if (d.staat === "fout") {
      clearInterval(t);
      $("download").disabled = false;
      $("dl-tekst").textContent = d.fout;
    }
  }, 1000);
}

let worker = null;
function laadModel() {
  toon("laden");
  worker = new Worker("/worker.js", { type: "module" });
  const bestanden = {};
  worker.onmessage = (e) => {
    const m = e.data;
    if (m.type === "voortgang" && m.p && m.p.file) {
      if (m.p.status === "progress") bestanden[m.p.file] = m.p.progress || 0;
      const w = Object.values(bestanden);
      if (w.length) pct($("laden-vul"), w.reduce((a, b) => a + b, 0) / Math.max(w.length, 3));
    } else if (m.type === "klaar") {
      toon("hoofd");
    } else if (m.type === "tekst") {
      klaarMetFragment(m.id, m.tekst);
    } else if (m.type === "fout") {
      if (m.id) klaarMetFragment(m.id, "", m.fout);
      else { $("laden-fout").textContent = "Laden mislukt: " + m.fout; }
    }
  };
  worker.onerror = (e) => { $("laden-fout").textContent = "Laden mislukt: " + (e.message || "onbekende fout"); };
  worker.postMessage({ type: "laad", model: modelNaam });
}

// ---------- opname en indelen in stukjes ----------
let ctx = null, stroom = null, bron = null, node = null;
let spreekt = false, stilte = 0, noise = 0.004;
let blokken = [], pre = [], spraakSec = 0, segSec = 0;
const wachtrij = [];
let bezig = false, volgnr = 0;
const fragmenten = new Map();
let huidige = "S";
const zinnen = [];

$("toestemming").onchange = () => { $("opname").disabled = !$("toestemming").checked && !ctx; };

$("opname").onclick = () => (ctx ? stopOpname() : startOpname());

async function startOpname() {
  fout("");
  try {
    stroom = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
  } catch (e) {
    return fout("Geen toegang tot de microfoon. Sta de microfoon toe in Edge en probeer opnieuw. (" + e.name + ")");
  }
  ctx = new AudioContext({ sampleRate: SR });
  await ctx.audioWorklet.addModule("/rec-processor.js");
  bron = ctx.createMediaStreamSource(stroom);
  node = new AudioWorkletNode(ctx, "opname");
  node.port.onmessage = (e) => blok(e.data);
  bron.connect(node);
  $("opname").textContent = "■ Stop opname";
  $("opname").classList.add("rec");
  $("toestemming").disabled = true;
  status("Luistert…", "rood");
}

async function stopOpname() {
  afronden();
  try { node.disconnect(); bron.disconnect(); } catch {}
  stroom.getTracks().forEach((t) => t.stop());
  await ctx.close();
  ctx = stroom = bron = node = null;
  $("opname").textContent = "● Start opname";
  $("opname").classList.remove("rec");
  $("toestemming").disabled = false;
  $("niveau").style.width = "0";
  status(wachtrij.length || bezig ? "Verwerkt nog…" : "Klaar", "oranje");
}

function status(t, soort) { const s = $("status"); s.textContent = t; s.className = "chip" + (soort ? " " + soort : ""); }

function blok(x) {
  let som = 0;
  for (let i = 0; i < x.length; i++) som += x[i] * x[i];
  const rms = Math.sqrt(som / x.length);
  const sec = x.length / SR;
  $("niveau").style.width = Math.min(100, rms * 600) + "%";
  const drempel = Math.max(0.012, noise * 3);
  if (rms > drempel) {
    if (!spreekt) { spreekt = true; blokken = pre.splice(0); segSec = blokken.length * sec; spraakSec = 0; }
    blokken.push(x); segSec += sec; spraakSec += sec; stilte = 0;
  } else if (spreekt) {
    blokken.push(x); segSec += sec; stilte += sec;
    if (stilte >= 0.9) afronden();
  } else {
    noise = 0.98 * noise + 0.02 * rms;
    pre.push(x);
    if (pre.length > 3) pre.shift();
  }
  if (spreekt && segSec >= 25) afronden();
}

function afronden() {
  if (!spreekt) return;
  spreekt = false; stilte = 0;
  const lengte = blokken.reduce((a, b) => a + b.length, 0);
  const audio = new Float32Array(lengte);
  let p = 0;
  for (const b of blokken) { audio.set(b, p); p += b.length; }
  blokken = [];
  if (spraakSec < 0.5) return;   // kuch of klik
  const id = ++volgnr;
  fragmenten.set(id, voegPlaatshouderToe());
  wachtrij.push({ id, audio });
  volgende();
}

function volgende() {
  if (bezig || !wachtrij.length) return;
  bezig = true;
  const w = wachtrij.shift();
  status(`Verwerkt (${wachtrij.length + 1})…`, "oranje");
  worker.postMessage({ type: "herken", id: w.id, audio: w.audio }, [w.audio.buffer]);
}

function klaarMetFragment(id, tekst, fouttekst) {
  bezig = false;
  const rij = fragmenten.get(id);
  fragmenten.delete(id);
  if (fouttekst) { fout("Herkennen mislukt: " + fouttekst); rij && rij.remove(); }
  else voegToe(tekst, rij);
  if (wachtrij.length) volgende();
  else status(ctx ? "Luistert…" : "Klaar", ctx ? "rood" : "");
}

// ---------- zinnen en SOEP-velden ----------
function voegPlaatshouderToe() {
  $("leeg").classList.add("verborgen");
  const d = document.createElement("div");
  d.className = "zin bezig";
  d.textContent = "…";
  $("zinnen").appendChild(d);
  $("zinnen").scrollTop = 1e9;
  return d;
}

function voegToe(tekst, rij) {
  const uit = verwerk(tekst, huidige);
  huidige = uit.huidige;
  if (!uit.zinnen.length) { rij && rij.remove(); return; }
  let eerste = true;
  for (const z of uit.zinnen) {
    const el = eerste && rij ? rij : document.createElement("div");
    eerste = false;
    $("zinnen").appendChild(el);
    maakZin(el, z);
    voegAanVeld(z.sectie, z.tekst);
  }
  $("zinnen").scrollTop = 1e9;
}

function maakZin(el, z) {
  el.className = "zin";
  el.textContent = "";
  const t = document.createElement("span");
  t.className = "tekst";
  t.textContent = z.tekst;
  const k = document.createElement("span");
  k.className = "keuzes" + (z.via === "vorige" ? " onzeker" : "");
  for (const s of SECTIES) {
    const b = document.createElement("button");
    b.textContent = s;
    b.title = s === z.sectie && z.via === "vorige" ? "Geen trefwoord herkend: bleef bij de vorige sectie" : "Zet in " + s;
    if (s === z.sectie) b.classList.add("act");
    b.onclick = () => {
      if (s === z.sectie) return;
      haalUitVeld(z.sectie, z.tekst);
      voegAanVeld(s, z.tekst);
      z.sectie = s; z.via = "kop";
      maakZin(el, z);
    };
    k.appendChild(b);
  }
  el.append(t, k);
}

function voegAanVeld(s, tekst) {
  const v = ta[s].value;
  ta[s].value = v && !v.endsWith("\n") ? v + "\n" + tekst : v + tekst;
}

function haalUitVeld(s, tekst) {
  const v = ta[s].value;
  const i = v.indexOf(tekst);
  if (i < 0) return;   // al met de hand aangepast: laat staan
  ta[s].value = (v.slice(0, i) + v.slice(i + tekst.length)).replace(/\n{2,}/g, "\n").replace(/^\n|\n$/g, "");
}

// ---------- kopiëren en wissen ----------
let klembordTimer = null;
$("kopieer").onclick = async () => {
  const waarden = Object.fromEntries(SECTIES.map((s) => [s, ta[s].value]));
  try {
    await navigator.clipboard.writeText(opmaak(waarden));
  } catch (e) {
    return ($("melding").textContent = "Kopiëren lukte niet: " + e.message);
  }
  $("melding").textContent = "Gekopieerd. Plak het in het dossier en controleer het.";
  clearTimeout(klembordTimer);
  if ($("klembord-leeg").checked) {
    klembordTimer = setTimeout(() => {
      navigator.clipboard.writeText(" ").then(() => { $("melding").textContent = "Klembord is leeggemaakt."; }, () => {});
    }, 90000);
  }
};

$("wis").onclick = () => {
  const heeftTekst = SECTIES.some((s) => ta[s].value.trim());
  if (heeftTekst && !confirm("Alles wissen? Dit kan niet ongedaan worden gemaakt.")) return;
  for (const s of SECTIES) ta[s].value = "";
  $("zinnen").innerHTML = '<p class="zacht" id="leeg">Nog niets opgenomen.</p>';
  huidige = "S";
  $("toestemming").checked = false;
  $("opname").disabled = !ctx;
  $("melding").textContent = "";
  fout("");
};

window.addEventListener("beforeunload", (e) => {
  if (SECTIES.some((s) => ta[s].value.trim())) { e.preventDefault(); e.returnValue = ""; }
});

opstarten().catch((e) => fout("Opstarten mislukt: " + e.message));

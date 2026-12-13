/* La pagina: legge le API di web-app/server.py e disegna riepilogo, gruppi e pannello di dettaglio.
   Ogni `aggiornamento_s` secondi rilegge giorni, elenco e dettaglio aperto, e ridisegna solo ciò che è cambiato:
   così il pannello resta aperto, la descrizione aperta resta aperta e il focus resta sulla riga. */
"use strict";

const GRUPPI = [
  { chiave: "in_lavorazione", nome: "In lavorazione", sempre: true },
  { chiave: "in_attesa", nome: "In attesa" },
  { chiave: "finiti", nome: "Finiti", sempre: true },
  { chiave: "errori", nome: "Errori" },
  { chiave: "scartati", nome: "Scartati", richiudibile: true },
];
const RIEPILOGO = [["in_lavorazione", "In lavorazione"], ["in_attesa", "In attesa"], ["finiti", "Finiti"],
                   ["scartati", "Scartati"], ["errori", "Errori"]];
const NOMI_STATO = { in_corso: "In lavorazione", nuovo: "In attesa", valutato: "Finito", scartato: "Scartato",
                     errore: "Errore" };
const ICONA_LETTERA = '<svg class="icona icona-lettera" role="img" aria-label="con cover letter"><use href="#i-lettera"/></svg>';
const ICONA_ESTERNO = '<svg class="icona" aria-hidden="true"><use href="#i-esterno"/></svg>';

const stato = {
  impostazioni: { aggiornamento_s: 5, soglia_score: 60, max_tentativi: 3 },
  giorni: [],
  giorno: null,
  giornoScelto: false,   // false: si segue il giorno più recente, anche quando ne arriva uno nuovo
  elenco: null,
  firmaElenco: "",
  aperto: null,          // { id, giorno } dell'annuncio nel pannello
  firmaDettaglio: "",
  chiusi: new Set(["scartati"]),
  ultimoOk: null,
  timer: null,
  inCorso: false,
  ancora: false,
};

const $ = (id) => document.getElementById(id);

function esc(testo) {
  return String(testo ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

/* Solo link http(s): i dati vengono dagli annunci, un "javascript:" non deve diventare cliccabile. */
function linkSicuro(url) {
  return /^https?:\/\//i.test(url || "") ? esc(url) : null;
}

/* Con il timeout un server bloccato diventa un errore visibile invece di una pagina ferma senza avvisi. */
async function api(percorso) {
  const r = await fetch(percorso, { cache: "no-store", signal: AbortSignal.timeout(10000) });
  if (!r.ok) {
    const e = new Error(`${r.status} su ${percorso}`);
    e.status = r.status;
    throw e;
  }
  return r.json();
}

function giornoLeggibile(g) {
  const [a, m, d] = g.split("-").map(Number);
  return new Date(a, m - 1, d).toLocaleDateString("it-IT", { day: "numeric", month: "long", year: "numeric" });
}

function daQuanto(iso) {
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 60) return `da ${s} s`;
  const m = Math.floor(s / 60);
  return m < 60 ? `da ${m} min` : `da ${Math.floor(m / 60)} h ${m % 60} min`;
}

/* Verde dalla soglia della lettera in su, arancione nei 20 punti sotto, grigio il resto. */
function badgeScore(score) {
  const soglia = stato.impostazioni.soglia_score;
  const classe = score == null ? "basso" : score >= soglia ? "alto" : score >= soglia - 20 ? "medio" : "basso";
  return `<span class="score ${classe}">${score ?? "–"}</span>`;
}

function tentativi(n) {
  return `tentativo ${n} di ${stato.impostazioni.max_tentativi}`;
}

/* --- elenco --- */

function riga(r, gruppo) {
  let sotto = [r.azienda, r.localita].filter(Boolean).join(" · ");
  let fine = "";
  if (gruppo === "in_lavorazione") {
    fine = `<span data-dal="${esc(r.aggiornato)}">${daQuanto(r.aggiornato)}</span>`
         + '<span class="rotella" role="img" aria-label="in lavorazione"></span>';
  } else if (gruppo === "in_attesa") {
    fine = esc(r.sito);
  } else if (gruppo === "finiti") {
    fine = (r.con_lettera ? ICONA_LETTERA : "") + badgeScore(r.score);
  } else if (gruppo === "errori") {
    sotto = r.errore || sotto;
    fine = `<span class="tag errore">${tentativi(r.tentativi)}</span>`;
  } else if (gruppo === "scartati") {
    sotto = [r.motivo, r.azienda].filter(Boolean).join(" · ");
    fine = r.pre_llm ? '<span class="tag">filtro pre-LLM</span>' : "";
  }
  const corrente = stato.aperto?.id === r.id ? ' aria-current="true"' : "";
  return `<li><button class="riga" data-id="${esc(r.id)}"${corrente}>`
       + `<span class="riga-testo"><span class="titolo">${esc(r.titolo)}</span><span class="sotto">${esc(sotto)}</span></span>`
       + `<span class="riga-fine">${fine}</span></button></li>`;
}

function gruppo(g, righe) {
  const chiuso = g.richiudibile && stato.chiusi.has(g.chiave);
  const conta = `<span class="conta">${righe.length}</span>`;
  const titolo = g.richiudibile
    ? `<button class="gruppo-titolo" data-gruppo="${g.chiave}" aria-expanded="${!chiuso}">${g.nome} ${conta}`
      + '<svg class="icona chevron" aria-hidden="true"><use href="#i-chevron"/></svg></button>'
    : `<h2 class="gruppo-titolo">${g.nome} ${conta}</h2>`;
  const vuoto = g.chiave === "in_lavorazione" ? "Nessun annuncio in lavorazione" : "Nessuno";
  const lista = righe.length ? righe.map((r) => riga(r, g.chiave)).join("") : `<li class="vuoto">${vuoto}</li>`;
  return `<section class="gruppo${chiuso ? " chiuso" : ""}">${titolo}<ul class="lista">${lista}</ul></section>`;
}

function disegnaElenco() {
  const g = stato.elenco;
  const focus = document.activeElement?.dataset?.id;
  $("riepilogo").innerHTML = RIEPILOGO.map(([k, nome]) =>
    `<div class="numero${k === "errori" && g[k].length ? " errore" : ""}"><strong>${g[k].length}</strong><span>${nome}</span></div>`
  ).join("");
  $("gruppi").innerHTML = GRUPPI.filter((x) => x.sempre || g[x.chiave].length).map((x) => gruppo(x, g[x.chiave])).join("");
  if (focus) document.querySelector(`.riga[data-id="${CSS.escape(focus)}"]`)?.focus();
}

function disegnaVuoto() {
  $("riepilogo").innerHTML = "";
  $("gruppi").innerHTML = '<p class="vuoto">Nessun annuncio: la coda è vuota e non ci sono scartati.</p>';
}

function aggiornaTempi() {
  for (const el of document.querySelectorAll("[data-dal]")) el.textContent = daQuanto(el.dataset.dal);
}

function segnaCorrente() {
  for (const el of document.querySelectorAll(".riga")) {
    if (el.dataset.id === stato.aperto?.id) el.setAttribute("aria-current", "true");
    else el.removeAttribute("aria-current");
  }
}

/* --- giorni e stato in alto --- */

async function aggiornaGiorni() {
  const r = await api("/api/giorni");
  const { giorni, ...impostazioni } = r;
  stato.impostazioni = impostazioni;
  if (giorni.join() !== stato.giorni.join()) {
    stato.giorni = giorni;
    $("giorno").innerHTML = giorni.map((g) => `<option value="${esc(g)}">${esc(giornoLeggibile(g))}</option>`).join("");
  }
  if (!stato.giornoScelto || !giorni.includes(stato.giorno)) {
    stato.giorno = giorni[0] ?? null;
    stato.giornoScelto = false;
  }
  if (stato.giorno) $("giorno").value = stato.giorno;
}

function disegnaStato(ok) {
  const el = $("aggiornato");
  const ora = stato.ultimoOk ? stato.ultimoOk.toLocaleTimeString("it-IT") : "–";
  const lavora = ok && (stato.elenco?.in_lavorazione.length ?? 0) > 0;
  el.classList.toggle("vecchio", !ok);
  el.querySelector(".punto").classList.toggle("attivo", lavora);
  el.querySelector(".testo").textContent = ok
    ? `${lavora ? "Al lavoro" : "Fermo"} · aggiornato alle ${ora}`
    : `Server non raggiungibile · ultimo aggiornamento alle ${ora}`;
}

/* --- pannello --- */

function avviso(titolo, testo, classe = "") {
  return `<div class="avviso ${classe}"><strong>${esc(titolo)}</strong>${esc(testo)}</div>`;
}

function htmlDettaglio(d) {
  const luogo = [d.azienda, d.localita].filter(Boolean).join(" · ");
  const tag = [
    d.score != null ? badgeScore(d.score) : "",
    `<span class="tag">${esc(NOMI_STATO[d.stato] || d.stato)}</span>`,
    d.sito ? `<span class="tag">${esc(d.sito)}</span>` : "",
    d.pre_llm ? '<span class="tag">filtro pre-LLM</span>' : "",
    d.stato === "in_corso" ? '<span class="rotella" role="img" aria-label="in lavorazione"></span>' : "",
  ].join("");

  const url = linkSicuro(d.url);
  const notion = linkSicuro(d.notion_url);
  const azioni = [
    url ? `<a class="bottone pieno" href="${url}" target="_blank" rel="noopener noreferrer">Apri annuncio ${ICONA_ESTERNO}</a>` : "",
    notion ? `<a class="bottone" href="${notion}" target="_blank" rel="noopener noreferrer">Pagina Notion ${ICONA_ESTERNO}</a>` : "",
  ].join("");

  const avvisi = [
    d.stato === "scartato" && d.motivo ? avviso(d.pre_llm ? "Scartato dal filtro prima dell'LLM" : "Scartato", d.motivo) : "",
    d.errore ? avviso(`Errore · ${tentativi(d.tentativi)}`, d.errore, "errore") : "",
    d.problemi_lettera.length ? avviso("Lettera non scritta", d.problemi_lettera.join("; ")) : "",
  ].join("");

  const campi = d.campi.map(([k, v]) => `<div class="campo"><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("");
  const lettera = d.lettera ? `<h3 class="sezione-titolo">Cover letter</h3><div class="lettera">${esc(d.lettera)}</div>` : "";
  const descrizione = d.descrizione
    ? `<details class="descrizione"><summary>Descrizione dell'annuncio</summary><div>${esc(d.descrizione)}</div></details>`
    : "";

  return `<h2>${esc(d.titolo)}</h2><p class="azienda">${esc(luogo)}</p>`
       + `<div class="stato-dettaglio">${tag}</div>`
       + (azioni ? `<div class="azioni">${azioni}</div>` : "")
       + avvisi
       + `<h3 class="sezione-titolo">Campi</h3><dl class="campi">${campi}</dl>`
       + lettera + descrizione;
}

async function caricaDettaglio() {
  const { id, giorno } = stato.aperto;
  let d;
  try {
    d = await api(`/api/annuncio?id=${encodeURIComponent(id)}&giorno=${encodeURIComponent(giorno)}`);
  } catch (e) {
    if (e.status !== 404) throw e;
    d = null;
  }
  if (stato.aperto?.id !== id) return;   // nel frattempo è stato aperto un altro annuncio
  const firma = JSON.stringify(d);
  if (firma === stato.firmaDettaglio) return;
  stato.firmaDettaglio = firma;
  const corpo = $("dettaglio");
  const descrizioneAperta = corpo.querySelector("details")?.open;
  corpo.innerHTML = d ? htmlDettaglio(d) : '<p class="vuoto">Annuncio non trovato.</p>';
  if (descrizioneAperta) corpo.querySelector("details")?.setAttribute("open", "");
}

async function apri(id) {
  stato.aperto = { id, giorno: stato.giorno };
  stato.firmaDettaglio = "";
  $("layout").classList.add("con-dettaglio");
  $("pannello").scrollTop = 0;
  $("dettaglio").innerHTML = '<p class="vuoto">Caricamento…</p>';
  segnaCorrente();
  try {
    await caricaDettaglio();
  } catch (e) {
    $("dettaglio").innerHTML = `<p class="vuoto">Dettaglio non disponibile (${esc(e.message)}).</p>`;
  }
}

function chiudi() {
  const id = stato.aperto?.id;
  stato.aperto = null;
  stato.firmaDettaglio = "";
  $("layout").classList.remove("con-dettaglio");
  segnaCorrente();
  if (id) document.querySelector(`.riga[data-id="${CSS.escape(id)}"]`)?.focus();
}

/* --- ciclo di aggiornamento --- */

async function ciclo() {
  if (stato.inCorso) {   // una richiesta è già in volo: si ripete appena finisce
    stato.ancora = true;
    return;
  }
  stato.inCorso = true;
  clearTimeout(stato.timer);
  try {
    await aggiornaGiorni();
    if (stato.giorno) {
      const elenco = await api(`/api/annunci?giorno=${encodeURIComponent(stato.giorno)}`);
      const firma = JSON.stringify(elenco);
      if (firma !== stato.firmaElenco) {
        stato.firmaElenco = firma;
        stato.elenco = elenco;
        disegnaElenco();
      } else {
        aggiornaTempi();
      }
    } else {
      stato.elenco = null;
      stato.firmaElenco = "";
      disegnaVuoto();
    }
    if (stato.aperto) await caricaDettaglio();
    stato.ultimoOk = new Date();
    disegnaStato(true);
  } catch (e) {
    console.error(e);
    disegnaStato(false);
  } finally {
    stato.inCorso = false;
  }
  if (stato.ancora) {
    stato.ancora = false;
    return ciclo();
  }
  /* a scheda nascosta non si chiede nulla: riparte quando torna visibile */
  if (!document.hidden) stato.timer = setTimeout(ciclo, stato.impostazioni.aggiornamento_s * 1000);
}

/* --- eventi --- */

$("gruppi").addEventListener("click", (ev) => {
  const r = ev.target.closest(".riga");
  if (r) return apri(r.dataset.id);
  const t = ev.target.closest("[data-gruppo]");
  if (t) {
    const chiave = t.dataset.gruppo;
    const chiuso = !stato.chiusi.has(chiave);
    if (chiuso) stato.chiusi.add(chiave); else stato.chiusi.delete(chiave);
    t.closest(".gruppo").classList.toggle("chiuso", chiuso);
    t.setAttribute("aria-expanded", String(!chiuso));
  }
});

$("giorno").addEventListener("change", (ev) => {
  stato.giorno = ev.target.value;
  stato.giornoScelto = stato.giorno !== stato.giorni[0];
  stato.firmaElenco = "";
  ciclo();
});

$("chiudi").addEventListener("click", chiudi);

document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && stato.aperto) chiudi();
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) clearTimeout(stato.timer);
  else ciclo();
});

ciclo();

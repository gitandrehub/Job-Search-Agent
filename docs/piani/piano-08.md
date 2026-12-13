# Piano 08 — UI web per seguire l'agente

**Stato:** in corso

**Passo della pipeline:** trasversale: guarda la coda tra il passo 1 e i passi 2a → 6

## Goal

Una pagina web locale, sola lettura e in stile Apple. Mostra gli annunci in lavorazione, quelli finiti e quelli
scartati con il motivo. Cliccando un annuncio si apre a destra il dettaglio, con i campi di Notion e la cover letter.

## Descrizione

1. **Server** (`web-app/server.py`). Usa `http.server` della libreria standard. Si lancia a parte con
   `python web-app/server.py`, mentre lo scheduler gira, oppure insieme allo scheduler con
   `python scheduler.py --app` (task 6), che avvia il server in un thread e apre il browser.
   - Ascolta solo su `127.0.0.1`, alla porta `web_app.porta` di `config.yaml`.
   - Serve la pagina statica e tre endpoint JSON:
     - `GET /api/giorni`: i giorni che hanno dati (dalla coda e dai file degli scartati), dal più recente, con
     le impostazioni che servono alla pagina (`aggiornamento_s`, `soglia_score`, `max_tentativi`);
     - `GET /api/annunci?giorno=AAAA-MM-GG`: l'elenco compatto degli annunci di quel giorno, divisi per gruppo;
     - `GET /api/annuncio?id=...&giorno=...`: il dettaglio di un annuncio.
2. **Lettura dei dati** (`web-app/dati.py`). Funzioni senza HTTP, testabili da sole.
   - `coda.db` si apre in sola lettura (`file:...?mode=ro`, URI SQLite). Con il WAL già attivo, chi legge non
     blocca i lavoratori.
   - Si leggono anche gli scartati prima dell'LLM da `dati/scartati/<giorno>.json`.
   - Percorsi da `config.yaml`: `scraping.cartella_dati` e `coda.file`.
3. **Gruppi dell'elenco**:

   | Gruppo | Da dove | Cosa mostra nella riga |
   |--------|---------|------------------------|
   | In lavorazione | coda, `in_corso` | titolo, azienda, da quanto |
   | In attesa | coda, `nuovo` | titolo, azienda |
   | Finiti | coda, `valutato` | titolo, azienda, score, se ha la lettera |
   | Scartati | coda, `scartato` + `scartati/<giorno>.json` | titolo, azienda, motivo, tag "filtro pre-LLM" per quelli dal file |
   | Errori | coda, `errore` | titolo, azienda, messaggio, tentativi |

   I finiti sono ordinati per score, dal più alto; gli altri gruppi per ora di inserimento.
4. **Pannello di dettaglio**, a destra, al clic su una riga.
   - Annuncio valutato: i campi della pagina Notion (tabella del piano 06: score, zona, modalità, perché, cosa
     manca, anni richiesti, RAL, benefit, lingua, fonte, pubblicato…). Sotto, la cover letter se c'è, o i
     `problemi_lettera` se non è passata. Infine i link all'annuncio e alla pagina Notion.
   - Annuncio scartato o in errore: i campi dell'annuncio e il motivo (o il messaggio d'errore).
   - In tutti i casi la descrizione dell'annuncio, chiusa di default.
5. **Pagina** (`web-app/static/`): HTML, CSS e JavaScript senza librerie e senza build. In alto si sceglie il giorno
   (di default il più recente). La pagina rilegge `/api/annunci` ogni pochi secondi e aggiorna i gruppi senza
   chiudere il pannello aperto.
6. **Design** con la skill `/ui-ux-pro-max:design`: semplice, stile Apple, una sola pagina.

**Fuori da questo piano:**
- azioni sulla coda (rimettere in coda, cancellare): la UI solo legge;
- il passo del grafo a cui è arrivato un annuncio: "in lavorazione" vuol dire solo che un lavoratore l'ha preso;
- leggere `checkpoint.db` o chiamare Notion;
- accesso da altri computer o autenticazione.

### Struttura dei file

```
web-app/
  server.py        http.server: pagina statica + /api/giorni, /api/annunci, /api/annuncio
  dati.py          lettura di coda.db (sola lettura) e di dati/scartati/<giorno>.json
  static/
    index.html     la pagina
    style.css      token di design e stili
    app.js         chiamate alle API, gruppi, pannello, aggiornamento periodico
config.yaml        + web_app: porta, aggiornamento_s
tests/test_web_app.py
```

## Scelte

- **Server con `http.server` della libreria standard e pagina statica** — scelta dell'utente. Zero dipendenze
  nuove, e per tre endpoint in sola lettura basta. Scartati: FastAPI + uvicorn (due dipendenze solo per leggere
  una tabella) e Streamlit (pesante, e il suo layout va contro il pannello laterale in stile Apple).
- **"In lavorazione" = righe `in_corso`** — scelta dell'utente: basta sapere se un lavoratore ci sta lavorando, il
  passo non interessa.
- **Gli scartati prima dell'LLM si vedono, con un tag** — scelta dell'utente. Sono nel file del giorno, non nella
  coda.
- **Sola lettura, senza pulsanti che cambiano la coda** — mia scelta: per vedere cosa fa il sistema non serve
  altro, e così la UI non può rompere la coda.
- **Aggiornamento automatico ogni `web_app.aggiornamento_s` secondi (default 5)** — mia scelta: la pagina deve
  mostrare il lavoro mentre succede. Il polling è più semplice dei server-sent events e per una pagina locale
  basta.
- **Gruppi "In attesa" ed "Errori" oltre a quelli chiesti** — mia scelta: sono stati reali della coda, e senza
  questi gruppi un annuncio sparirebbe dalla pagina.
- **Scelta del giorno in alto, di default il più recente** — mia scelta: la coda tiene tutti i giorni, e la vista
  utile è quella dell'ultima ricerca.
- **Solo `127.0.0.1`** — mia scelta: la pagina mostra CV, lettere e annunci, e non deve essere visibile dalla rete.
- **Il dettaglio viene dall'`esito` nella coda, non da Notion** — l'`esito` è lo `Stato` del grafo e contiene già
  tutti i campi della pagina e la lettera.
- **Cartella `web-app/` con il trattino** — scelta dell'utente. Non è un nome importabile in Python, quindi
  `server.py` importa `dati.py` dalla sua cartella e i test lo caricano con `importlib`.

- **`python scheduler.py --app`** — chiesto dall'utente dopo l'approvazione del piano (task 6): un solo comando
  per scheduler e UI. Il server gira in un thread di `scheduler.py`; se la porta è occupata (per esempio c'è già
  `python web-app/server.py` acceso) lo scheduler parte lo stesso e lo scrive nel log. Con `--ora` la UI si
  chiude quando il programma esce.

Dipendenze: nessuna (`webbrowser` è della libreria standard).

Rischi noti:

- se il programma si ferma a metà, le righe restano `in_corso` fino alla ripartenza e la UI le mostra ancora "in
  lavorazione";
- gli scartati prima dell'LLM compaiono solo a fine scraping, quando si scrive il file del giorno;
- a ogni aggiornamento il server legge tutta la coda del giorno: con poche decine di annunci al giorno non è un
  problema.

## Esperimento

Non previsto.

## Task

Ogni task è un commit (`piano 8, task M: <breve descrizione>`) e si fa solo dopo il via dell'utente.

Casi delicati da controllare in revisione: `coda.db` aperto davvero in sola lettura (task 1); righe con `esito`
vuoto o file degli scartati mancante (task 1); id che non esiste e parametri mancanti → 404/400, non un errore
500 (task 2); il pannello aperto resta aperto dopo un aggiornamento (task 4).

- [x] **Task 0 — brainstorming e piano**
  - Descrizione: scelte e piano messi per iscritto e approvati prima di scrivere codice.
  - File: `docs/piani/piano-08.md`, `docs/piani/README.md` (indice).
  - Verifica: piano approvato dall'utente.

- [x] **Task 1 — lettura dei dati**
  - Descrizione: `dati.py` legge la coda in sola lettura e il file degli scartati, e restituisce i giorni,
    l'elenco del giorno diviso in gruppi e il dettaglio di un annuncio, come dizionari pronti per il JSON.
  - File: `web-app/dati.py`, `tests/test_web_app.py`.
  - Interfacce: `giorni(coda: Path, scartati: Path) -> list[str]`;
    `annunci(coda: Path, scartati: Path, giorno: str) -> dict[str, list[dict]]` (chiavi: `in_lavorazione`,
    `in_attesa`, `finiti`, `scartati`, `errori`); `annuncio(coda: Path, scartati: Path, giorno: str, id: str) ->
    dict | None`.
  - Test, su una coda finta creata con `Coda` in `tmp_path`:
    - `test_annunci_divisi_per_stato`;
    - `test_finiti_ordinati_per_score`;
    - `test_scartati_pre_llm_con_tag`;
    - `test_giorno_senza_file_scartati`;
    - `test_dettaglio_valutato_con_lettera`;
    - `test_dettaglio_id_sconosciuto_e_none`;
    - `test_coda_aperta_in_sola_lettura` (una scrittura dalla connessione di `dati.py` fallisce).
  - Verifica: `pytest -q` verde.

- [x] **Task 2 — server**
  - Descrizione: `server.py` con `ThreadingHTTPServer` su `127.0.0.1`. Serve i file di `static/` e i tre
    endpoint, e risponde 400 se manca un parametro e 404 se l'annuncio non esiste. Porta e intervallo di
    aggiornamento vengono da `config.yaml`.
  - File: `web-app/server.py`, `config.yaml`, `tests/test_web_app.py`.
  - Test, con il server avviato su una porta libera:
    - `test_api_annunci_risponde_json`;
    - `test_api_annuncio_sconosciuto_404`;
    - `test_parametro_mancante_400`;
    - `test_pagina_statica_servita`.
  - Verifica: `pytest -q` verde. Poi `python web-app/server.py` e `curl` su `/api/giorni` e `/api/annunci` con la
    vera `dati/coda.db`: rispondono con gli annunci del giorno.

- [x] **Task 3 — design**
  - Descrizione: con `/ui-ux-pro-max:design` si decidono token (colori, tipografia, spaziature, raggi) e layout:
    elenco a gruppi a sinistra, pannello a destra, scelta del giorno in alto. Prima di collegare le API, la pagina
    si fa con dati finti scritti nel file.
  - File: `web-app/static/index.html`, `web-app/static/style.css`.
  - Verifica: controllo a mano dell'utente. Si apre la pagina, si guardano i gruppi e il pannello aperto, e
    l'utente approva l'aspetto o chiede modifiche.

- [ ] **Task 4 — pagina collegata alle API**
  - Descrizione: `app.js` carica i giorni e gli annunci, disegna i gruppi, apre il pannello al clic e rilegge gli
    annunci ogni `aggiornamento_s` secondi senza chiudere il pannello. Via i dati finti del task 3.
  - File: `web-app/static/app.js`, `web-app/static/index.html`.
  - Verifica: controllo a mano dell'utente con `python web-app/server.py` e `python scheduler.py --ora` acceso:
    1. un annuncio passa da "In attesa" a "In lavorazione" e poi a "Finiti" o "Scartati" senza ricaricare la pagina;
    2. un valutato mostra i campi di Notion e la lettera;
    3. uno scartato prima dell'LLM ha il tag;
    4. il pannello aperto resta aperto durante l'aggiornamento.

- [ ] **Task 5 — README**
  - Descrizione: una sezione su come lanciare la UI.
  - File: `README.md`.
  - Verifica: i comandi del README, eseguiti come sono scritti, aprono la pagina.

- [ ] **Task 6 — `scheduler.py --app`** (aggiunto dopo l'approvazione, su richiesta dell'utente)
  - Descrizione: con `--app` lo scheduler avvia il server della UI in un thread (`web-app` ha il trattino: il
    file si carica con `importlib`) e apre il browser sulla pagina. Porta occupata: avviso nel log, lo scheduler
    va avanti. Si può usare con e senza `--ora`.
  - File: `scheduler.py`, `tests/test_scheduler.py`, `README.md`.
  - Test: `test_app_avvia_il_server_e_apre_il_browser` (browser finto, porta libera, `/api/giorni` risponde);
    `test_app_con_porta_occupata_non_ferma_lo_scheduler`.
  - Verifica: `pytest -q` verde; `python scheduler.py --app` apre il browser sulla pagina (controllo a mano
    dell'utente).

## Esito

Da scrivere a piano finito.

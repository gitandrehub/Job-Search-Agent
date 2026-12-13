# Piano 06 — Pagina Notion, coda e grafo fisso

**Stato:** in corso — parte A (task 0–5) approvata; parte B (task 6–12) aggiunta il 13/12/2026, da approvare

**Passo della pipeline:** 6 — Notion; orchestrazione dei passi 1 → 6

## Goal

Per ogni annuncio valutato c'è una pagina nel database "Job" con i campi e, sopra la soglia, la cover letter.
`scheduler.py` lancia tutto: lo scraping mette gli annunci nuovi in una coda SQLite e K lavoratori li fanno passare
per un grafo LangGraph fisso, che dopo un errore riparte dal nodo fallito.

## Descrizione

### Parte A — Notion (task 1–5)

1. **Client Notion** (`agente/notion.py`): una classe piccola sopra l'API REST di Notion, come quella del vecchio
   `job_search.py` (commit `f62b682`).
   - Chiave `api_notion` dal `.env`, id del database da `config.yaml` (`notion.database_id`, già presente).
   - Versione API `2022-06-28`, la stessa del vecchio codice (provata il 12/12/2026 in lettura sul database).
   - Nuovi tentativi su 429 e 5xx, aspettando `Retry-After`. Su 404 un messaggio che dice di condividere il
     database con l'integrazione.
2. **La pagina, in due chiamate**, nell'ordine chiesto dall'utente:
   1. `POST /v1/pages`: crea la pagina nel database con i campi riempiti. La risposta dà `id` e `url` della pagina.
   2. Solo se la lettera c'è: `PATCH /v1/blocks/{id}/children` aggiunge al corpo un titolo "Cover letter" e un
      paragrafo per ogni paragrafo della lettera.
3. **Campi**: quelli che il database ha già, senza cambiarli. Vengono da annuncio, estrazione e punteggio:

   | Campo | Tipo | Valore |
   |-------|------|--------|
   | Titolo | title | `Annuncio.titolo` |
   | Score | number | `Punteggio.score` (con i bonus) |
   | Stato | select | "Da vedere" |
   | Azienda | rich_text | `Annuncio.azienda` |
   | Località | rich_text | `Annuncio.localita` |
   | Zona | select | `Punteggio.zona` |
   | Modalità | select | `Estrazione.modalita` |
   | Link | url | `Annuncio.url` |
   | Perché | rich_text | `Valutazione.perche` |
   | Cosa manca | rich_text | `Valutazione.cosa_manca` |
   | Anni richiesti | rich_text | `Estrazione.anni_esperienza_testo` |
   | RAL | rich_text | `Estrazione.ral_testo`, o "non indicata" |
   | Benefit | rich_text | `Estrazione.benefit` |
   | Lingua | select | `Estrazione.lingua_annuncio` |
   | Trovato | date | il giorno dell'esecuzione |
   | Job ID | rich_text | `Annuncio.id` |
   | Fonte | select | `Annuncio.sito` ("LinkedIn", "Indeed", "Glassdoor": gli stessi nomi delle opzioni) |
   | Pubblicato | date | `Annuncio.data_pubblicazione`, solo se c'è |

   I testi si troncano a 2000 caratteri, il limite di Notion per un pezzo di testo.
4. **Tool `salva_notion(id_annuncio)`**.
   - Riceve solo l'`id`, come gli altri tool. Annuncio, estrazione, punteggio e lettera li prende dal `Contesto`.
     La lettera, oggi solo nell'artifact di `cover_letter`, va anche in un dizionario del contesto.
   - Se l'annuncio è scartato o non ha punteggio risponde con un errore, senza chiamare Notion.
   - Se nel database c'è già una pagina con lo stesso Job ID non ne crea un'altra e lo dice.
   - Restituisce come artifact una `PaginaNotion` (id, url, se ha la lettera).
5. **Agente.** *(superato dalla parte B: il grafo fisso prende il posto dell'agente centrale)*
   - Il system prompt ha un passo 4: dopo la valutazione, e dopo la cover letter se c'era da scriverla, chiama
     `salva_notion`.
   - Il passo 3 non dice più "sotto la soglia hai finito": sotto la soglia si salta solo la lettera.
   - Il riassunto di `valutazione_annuncio` sotto la soglia dice "chiama salva_notion" invece di "hai finito".
   - `EsitoAnnuncio` ha un campo `pagina`.
6. **Prova a mano.** Lo script di prova crea il client e scrive nel log l'URL di ogni pagina. Il controllo delle
   pagine su Notion lo fa l'utente.

### Parte B — coda, grafo fisso e parallelismo (task 6–12)

7. **Coda tra scraping e agente** (`coda.py`, fatto il 13/12/2026, task 6). Una tabella SQLite in
   `dati/coda.db`, una riga per annuncio: `id`, `giorno`, `annuncio` (JSON), `stato`, `esito` (JSON), `inserito`,
   `aggiornato`.
   - Lo scraping (`esegui`, nuovo parametro `pubblica`) mette in coda ogni annuncio nuovo appena ha la
     descrizione.
   - L'agente prende il più vecchio "nuovo" e lo chiude come `scartato`, `valutato` o `errore`.
   - Stati: `nuovo` → `in_corso` → `scartato` | `valutato` | `errore`. Alla partenza gli `in_corso` tornano `nuovo`.
   - `python scheduler.py` resta acceso, cerca alle 18 e l'agente lavora in un thread suo. `--ora` fa una ricerca,
     aspetta che la coda si svuoti ed esce.
8. **Grafo fisso al posto dell'agente centrale.**
   - Quattro nodi: `estrai` (2a), `valuta` (3), `lettera` (5), `notion` (6).
   - Gli archi:
     - `START → estrai`;
     - `estrai → END` se l'annuncio è scartato, `estrai → valuta` altrimenti;
     - `valuta → lettera` se lo score è almeno la soglia, `valuta → notion` altrimenti;
     - `lettera → notion`;
     - `notion → END`.
   - Ogni nodo chiama il modello con il prompt che oggi usa il tool corrispondente: `PROMPT_ESTRAZIONE`, il prompt
     di valutazione, i messaggi della lettera. Restano uguali `chiedi_strutturato`, i filtri, i bonus e i
     controlli della lettera.
   - Spariscono `create_agent`, `SYSTEM_PROMPT`, `LIMITE_PASSI`, i `@tool`, gli artifact e i riassunti scritti per
     l'agente.
   - I controlli che oggi i tool fanno contro un agente che sbaglia ordine diventano gli archi.
9. **Lo stato del grafo, in Pydantic.**
   - Ogni annuncio ha il suo `Stato` (`BaseModel`) con questi campi:
     - `annuncio`;
     - `estrazione`;
     - `motivo_scarto`;
     - `punteggio`;
     - `lettera`;
     - `problemi_lettera`;
     - `pagina`.
   - Ogni nodo riceve lo stato e restituisce solo i campi che ha prodotto; LangGraph li unisce allo stato.
   - `Punteggio`, `Lettera` e `PaginaNotion` diventano `BaseModel`, come `Estrazione` e `Valutazione`.
   - Il `Contesto` tiene solo le parti fisse: modello, CV, sezioni di config, esempi, cartella delle lettere,
     client Notion. Non ha più `annunci`, `esiti`, `punteggi`, `lettere`. Arriva ai nodi da `runtime.context`.
   - Il JSON resta solo ai bordi:
     - l'`esito` della coda diventa `Stato.model_dump(mode="json")`;
     - il checkpoint lo serializza LangGraph.
10. **Checkpoint su SQLite e ripresa** (`langgraph-checkpoint-sqlite`).
    - Il grafo si compila con un `SqliteSaver` su `dati/checkpoint.db`, con `thread_id` = id dell'annuncio. Dopo
      ogni nodo lo stato è salvato.
    - Annuncio chiuso come `scartato` o `valutato`: il suo checkpoint si cancella (`delete_thread`).
    - Annuncio chiuso come `errore`: il checkpoint resta. La coda conta i `tentativi`. Alla partenza del programma
      e prima di ogni ricerca giornaliera, gli annunci in `errore` con meno di `coda.max_tentativi` tentativi
      tornano `nuovo`.
    - Quando un lavoratore prende un annuncio con un checkpoint a metà (`get_state(...).next` non vuoto), riparte
      con `invoke(None, ...)` dal nodo fallito. Gli altri si avviano con lo stato iniziale.
    - Il serializzatore ha la lista dei tipi ammessi (`allowed_msgpack_modules`) con i modelli di `agente.schema` e
      `Annuncio`.
11. **K lavoratori in parallelo** (`coda.lavoratori` in `config.yaml`).
    - K thread, ognuno con il ciclo `prendi() → grafo → chiudi()`, ognuno con il suo `Contesto` (modello e client
      Notion suoi).
    - Il grafo compilato e il checkpointer sono condivisi. `SqliteSaver` usa un lock interno; `prendi` è atomico.
    - Il formato del log ha il nome del thread, perché le righe di annunci diversi si alternano.
12. **Errori nei nodi.**
    - Risposta strutturata non valida dopo i tentativi, errore di DeepSeek, Notion irraggiungibile prima di creare
      la pagina: il nodo solleva l'eccezione. L'annuncio va in `errore` con il checkpoint e si riprende più tardi.
    - Lettera che non passa i controlli dopo i tentativi: `lettera` resta vuota, `problemi_lettera` dice perché, e
      si va su Notion senza lettera.
    - Pagina creata ma lettera non aggiunta: come oggi, la pagina resta con `con_lettera=False`, senza eccezione.

**Fuori da questo piano:**
- passi 2b e 4: si aggiungono come nodi quando ci sono (2a e 2b come rami in parallelo);
- la UI che legge `dati/coda.db`;
- passo 4 (CV adattato) nel corpo della pagina;
- aggiornare una pagina già esistente (per esempio con una lettera riscritta);
- nuovi campi nel database;
- nuovi tentativi immediati sugli errori: si riprova alla ripartenza o alla ricerca successiva.

### Struttura dei file

```
coda.py                      coda SQLite tra scraping e grafo; + tentativi e rimessa in coda degli errori
scheduler.py                 scraping, checkpointer e K lavoratori; --ora aspetta che la coda si svuoti
scraping/esecuzione.py       + pubblica (annunci nuovi in coda)
config.yaml                  + coda: file, attesa_s, lavoratori, max_tentativi; + checkpoint_file
requirements.txt             + langgraph-checkpoint-sqlite
agente/
  notion.py                  client Notion: crea_pagina(), aggiungi_blocchi(), esiste(); proprieta_pagina(), blocchi_lettera()
  schema.py                  + Stato, Punteggio, Lettera, PaginaNotion in Pydantic
  nodi.py                    da tools.py: prompt, chiedi_strutturato, Contesto e i quattro nodi
  grafo.py                   da agente.py: crea_grafo() con archi e checkpointer, elabora()
  lavoratore.py              ciclo di un lavoratore sulla coda, con ripresa dal checkpoint
  test_estrazione.py         prova a mano e misure dell'esperimento, con il grafo
tests/
  test_notion.py, test_coda.py, test_lavoratore.py, test_esecuzione.py
  test_nodi.py               da test_tools.py
  test_grafo.py              da test_agente.py
```

## Scelte

- **Un tool dell'agente, non codice dopo l'agente** — *(parte A; superata dalla parte B, dove Notion è un nodo)*
- **Prima la pagina con i campi, poi la lettera nel corpo** — scelta dell'utente. Si è verificato che l'API lo
  permette: creazione della pagina e aggiunta di blocchi sono due chiamate separate.
- **Campi del database invariati** — scelta dell'utente. I 18 campi letti dal database il 12/12/2026 sono quelli
  che il vecchio codice riempiva.
- **Una pagina per ogni annuncio valutato, anche sotto la soglia della lettera** *(proposta)* — come faceva il
  vecchio script: sotto la soglia la pagina c'è ma senza lettera. Gli annunci scartati dai filtri non vanno su
  Notion.
- **Il controllo su scartati e non valutati lo fa il codice nel tool** *(proposta)* — come la soglia nel piano 05:
  anche se l'agente sbaglia, Notion non riceve pagine vuote. Nella parte B lo fanno gli archi.
- **Niente doppioni: prima di creare si cerca il Job ID nel database** *(proposta)* — lo script di prova si lancia
  più volte sullo stesso file del giorno; senza controllo ogni prova creerebbe pagine nuove. Costa una chiamata di
  ricerca per annuncio.
- **Se l'aggiunta della lettera fallisce la pagina resta, e il tool lo dice** *(proposta)* — la pagina con i campi
  è già utile; il messaggio d'errore riporta l'URL, così la lettera si può incollare a mano dal file in
  `cv/modifiche/letter/`.
- **Client fatto a mano con `requests`, non l'SDK `notion-client`** *(proposta)* — servono tre chiamate, il vecchio
  codice funzionava così, e non si aggiunge una libreria.
- **Client nel `Contesto`** *(proposta)* — come i modelli: nei test si passa un client finto che non chiama Notion.
- **`LIMITE_PASSI` da 10 a 12** *(proposta; sparisce nella parte B)* — con quattro tool i passi diventano 9
  (agente e tool per quattro volte, poi l'agente): 10 lascerebbe un solo passo di margine.

Parte B:

- **Il sistema parte da `scheduler.py` e scraping e agente si parlano tramite una coda SQLite** — scelta
  dell'utente. SQLite è nella libreria standard. Regge scraping e agente che scrivono insieme da thread diversi, e
  una UI può leggerlo da un altro processo.
- **Grafo fisso al posto dell'agente centrale** — scelta dell'utente.
  - Nella prova del 12/12 (60 annunci) l'agente centrale ha fatto 144 delle 219 chiamate al modello, senza un
    errore di smistamento.
  - Le sue decisioni le garantiva già il codice dei tool.
  - Un grafo con stato, nodi e archi condizionali è l'orchestrazione che il `CLAUDE.md` mette tra gli obiettivi.
- **I prompt dei nodi sono quelli dei tool di oggi** — scelta dell'utente. Così l'esperimento cambia solo
  l'orchestrazione.
- **Stato in Pydantic, non dizionari o JSON** — scelta dell'utente. I campi sono noti e i tipi si validano; il JSON
  resta solo ai bordi (coda e checkpoint). Provato su LangGraph 1.3.3: tra un nodo e l'altro gli oggetti restano
  `BaseModel`.
- **Parallelismo tra annunci (K lavoratori), non per passo** — scelta dell'utente. Una coda per passo non avrebbe
  i passi sempre occupati: 5 annunci su 6 si fermano dopo l'estrazione.
- **K thread sulla coda invece di `grafo.batch`** — `batch` vuole una lista già pronta, mentre gli annunci
  arrivano man mano dallo scraping. Il risultato è lo stesso: K annunci insieme, ognuno lungo tutto il grafo.
- **Checkpoint su SQLite** — scelta dell'utente: la ripresa dal nodo fallito sopravvive al riavvio del programma.
  Provato con `InMemorySaver`: dopo un errore su Notion il grafo riparte da `notion` e tiene la lettera già
  scritta.
- **Checkpoint in un file suo (`dati/checkpoint.db`)** *(proposta)* — le tabelle le gestisce LangGraph; `coda.db`
  resta solo nostro e semplice da leggere per la UI.
- **Un `Contesto` per lavoratore** *(proposta)* — la `requests.Session` del client Notion non è garantita sicura
  tra thread. Con un contesto per thread non si condivide nulla che possa dare problemi.
- **Lista dei tipi ammessi nel serializzatore** *(proposta)* — nella prova LangGraph avvisa che deserializzare
  tipi non registrati "sarà bloccato in una versione futura".
- **Checkpoint cancellato quando l'annuncio è chiuso bene** *(proposta)* — serve solo a riprendere gli errori;
  così il file non cresce senza fine.
- **Errori ritentati alla partenza e prima di ogni ricerca, al massimo `max_tentativi` volte** *(proposta)* —
  un annuncio che fallisce sempre non gira per sempre. Si riprova più tardi, non subito: gli errori tipici (API
  giù, limite di frequenza) non passano in pochi secondi.
- **Lettera che non passa i controlli: pagina Notion senza lettera** *(proposta)* — oggi l'agente, ricevuto
  l'errore della lettera, si ferma e la pagina non viene creata. La pagina con i campi è utile comunque, e
  `problemi_lettera` dice perché la lettera manca.
- **File rinominati: `tools.py` → `nodi.py`, `agente.py` → `grafo.py`** *(proposta)* — i nomi dicono cosa c'è
  dentro: non ci sono più tool né agente.

Dipendenze:
- `requests` (parte A), già installato perché lo usa JobSpy. Si aggiunge a `requirements.txt` perché ora il
  progetto lo usa direttamente.
- `langgraph-checkpoint-sqlite` (parte B, scelta dell'utente), versione 3.2.0 installata il 13/12/2026: non ha
  cambiato le versioni di `langgraph` (1.3.3) e `langgraph-checkpoint` (4.3.2).

Rischi noti:

- **La prova a mano scrive sul database vero**: le pagine di prova restano su Notion e vanno cancellate a mano.
- **Un'opzione di select che non esiste** (per esempio una zona nuova): Notion la crea da sola, senza errore.
- **Pagina creata ma lettera non aggiunta** (errore di rete tra le due chiamate): la pagina resta senza lettera,
  vedi le scelte.
- **Versione API vecchia** (`2022-06-28`): oggi funziona; se Notion la ritira va aggiornato il client.
- **Limite di frequenza di Notion**: con K lavoratori arrivano più richieste insieme. Il client riprova già su 429.
- **Cache di DeepSeek con richieste in parallelo**: due richieste partite insieme non possono usare l'una la cache
  dell'altra. Il primo giro di K chiamate può avere meno token in cache: si misura (esperimento B).
- **Il checkpoint deserializza oggetti Python**: `dati/checkpoint.db` non deve arrivare da fuori. La lista dei
  tipi ammessi limita il rischio.
- **`Annuncio` è un dataclass dentro uno stato Pydantic**: va verificato che passi dal checkpoint e torni uguale
  (task 7).
- **Annunci già nel file del 12/12**: sono in `seen.json` ma non in coda, quindi la ricerca non li riprende. Si
  elaborano solo con lo script di prova.

## Esperimento

Due confronti, una componente alla volta.

- **Problema:** l'agente centrale fa la maggior parte delle chiamate al modello (144 su 219 nella prova del 12/12)
  senza prendere decisioni che il codice non garantisca già.
- **Ipotesi A (grafo fisso):**
  - le chiamate al modello scendono a quelle dei nodi (circa 75 sugli stessi annunci);
  - i token in ingresso scendono di circa la metà, quelli in uscita di circa l'11%;
  - il tempo per annuncio scende;
  - gli esiti (scartati, valutati, lettere) restano uguali, a parte la variabilità del modello.
- **Ipotesi B (K lavoratori):** il tempo totale scende quasi di K volte. I token non cambiano, a parte un po' meno
  cache all'inizio.
- **Componente modificata:**
  - A: l'orchestrazione (agente centrale → grafo fisso), con K = 1;
  - B: il numero di lavoratori (K = 1 → K = 3), con il grafo.
- **Baseline** (prova del 12/12/2026, file `dati/annunci/2026-12-12.json`, `--n 60`, agente centrale):
  - 60 annunci in 5 min 43 s;
  - esiti: 50 scartati dai filtri, 10 valutati, 4 cover letter, 10 pagine Notion;
  - 0 errori di smistamento.

  | | Chiamate | Token in ingresso (in cache) | Token in uscita (ragionamento) |
  |---|---|---|---|
  | Agente centrale | 144 | 206.731 (180.352) | 8.513 (3.497) |
  | Modelli nei tool | 75 | 217.639 (192.763) | 67.602 (32.681) |
- **Metriche:** chiamate al modello e token per nodo (ingresso, in cache, uscita, ragionamento), tempo totale e per
  annuncio, esiti (scartati, valutati, lettere, pagine), annunci con esito diverso dalla baseline.
- **Variabili tenute fisse:** gli stessi 60 annunci; modello e parametri di `config.yaml`; prompt, filtri, soglie
  e bonus.
- **Limiti noti:**
  - le pagine Notion della baseline esistono già, quindi nelle nuove prove `notion` trova il doppione e non crea
    nulla: il tempo di quel nodo non è confrontabile. Si riporta il tempo anche senza il nodo `notion`;
  - una sola prova per configurazione: le differenze piccole possono venire dalla variabilità del modello.

## Task

Ogni task è un commit (`piano 6, task M: <breve descrizione>`) e si fa solo dopo il via dell'utente.

Casi delicati da controllare in revisione:
- 429 o 5xx da Notion: nuovo tentativo, poi errore (task 1);
- testo oltre 2000 caratteri troncato (task 2);
- `Pubblicato` assente se la data non c'è, RAL "non indicata" se manca (task 2);
- lettera aggiunta solo dopo la creazione della pagina, e solo se c'è (task 3);
- annuncio scartato o non valutato: nessuna chiamata a Notion (task 3, poi task 9);
- Job ID già nel database: nessuna pagina nuova (task 3);
- aggiunta della lettera fallita: errore con l'URL della pagina creata (task 3);
- sotto la soglia l'agente salva lo stesso su Notion (task 4, poi task 9);
- due thread non prendono mai lo stesso annuncio dalla coda (task 6, task 11);
- `Annuncio` e i modelli Pydantic passano dal checkpoint e tornano uguali, senza avvisi (task 7);
- scartato: nessuna chiamata a valutazione, lettera e Notion (task 9);
- lettera che non passa i controlli: pagina senza lettera e `problemi_lettera` (task 8);
- errore su un nodo: alla ripresa non si rifanno i nodi già fatti, anche dopo un riavvio (task 10);
- annuncio sempre in errore: dopo `max_tentativi` resta in `errore` (task 10).

- [x] **Task 0 — brainstorming e piano**
  - Descrizione: scelte e piano messi per iscritto e approvati prima di scrivere codice. Il 13/12/2026 si è
    aggiunta la parte B (scelte e task 6–12), da approvare.
  - File: `docs/piani/piano-06.md`, `docs/piani/README.md` (indice).
  - Verifica: piano approvato dall'utente.

- [x] **Task 1 — client Notion**
  - Descrizione: la classe che parla con l'API di Notion, con i nuovi tentativi e il messaggio sul 404.
  - File: `agente/notion.py`, `requirements.txt`, `tests/test_notion.py`.
  - Interfacce:
    - `Notion(token: str, database_id: str, sessione: requests.Session | None = None)`.
    - `crea_pagina(proprieta: dict) -> dict` — la pagina creata (`id`, `url`).
    - `aggiungi_blocchi(id_pagina: str, blocchi: list[dict]) -> None`.
    - `esiste(job_id: str) -> str | None` — l'URL della pagina con quel Job ID, se c'è.
  - Test (sessione finta, nessuna chiamata vera): `test_crea_pagina_manda_database_e_proprieta`,
    `test_aggiungi_blocchi_sulla_pagina_giusta`, `test_esiste_cerca_per_job_id`, `test_riprova_su_429`,
    `test_errore_dopo_troppi_tentativi`, `test_404_spiega_di_condividere_il_database`.
  - Verifica: `pytest tests/test_notion.py -v` verde.
  - Fatto: `Notion` riceve anche `attesa` (di default `time.sleep`), così i test dei nuovi tentativi non
    aspettano. Gli errori di Notion diventano `ErroreNotion`, con lo stato e il messaggio di Notion ma mai la
    chiave. Test in più: `test_errore_di_notion_riporta_il_messaggio_senza_la_chiave`. 7 test verdi.

- [x] **Task 2 — campi e blocchi della pagina**
  - Descrizione: le funzioni pure che trasformano annuncio, estrazione e punteggio nei 18 campi, e la lettera nei
    blocchi del corpo.
  - File: `agente/notion.py`, `tests/test_notion.py`.
  - Interfacce:
    - `proprieta_pagina(annuncio: Annuncio, e: Estrazione, p: Punteggio, oggi: date) -> dict`.
    - `blocchi_lettera(testo: str) -> list[dict]` — un titolo "Cover letter" e un paragrafo per ogni paragrafo.
  - Test: `test_proprieta_ha_tutti_i_campi_del_database`, `test_score_con_i_bonus`,
    `test_stato_da_vedere`, `test_ral_non_indicata`, `test_pubblicato_assente_senza_data`,
    `test_testo_lungo_troncato`, `test_blocchi_lettera_titolo_e_paragrafi`.
  - Verifica: `pytest tests/test_notion.py -v` verde.
  - Fatto: i paragrafi della lettera sono separati da righe vuote; l'a capo dopo il saluto resta nel primo
    paragrafo. Un paragrafo oltre 2000 caratteri si divide in più pezzi invece di troncarlo (i campi della pagina,
    invece, si troncano). I tipi di `agente.tools` si importano solo per i type hint, perché `tools.py` importerà
    questo modulo. Test in più: `test_blocchi_lettera_paragrafo_lungo_diviso`. 15 test verdi.

- [x] **Task 3 — tool `salva_notion`**
  - Descrizione: il tool controlla che l'annuncio sia valutato, cerca doppioni, crea la pagina e poi, se c'è,
    aggiunge la lettera. `cover_letter` salva la lettera anche nel contesto.
  - File: `agente/tools.py`, `tests/test_tools.py`.
  - Interfacce:
    - `Contesto` + `notion: Notion`, `lettere: dict[str, Lettera]`.
    - `salva_notion(id_annuncio: str, runtime: ToolRuntime[Contesto])` → artifact `PaginaNotion` (`id: str`,
      `url: str`, `con_lettera: bool`).
    - `TOOLS = [estrazione_feature, valutazione_annuncio, cover_letter, salva_notion]`.
  - Test (client finto): `test_pagina_creata_con_i_campi`, `test_lettera_aggiunta_dopo_la_pagina`,
    `test_senza_lettera_nessun_blocco`, `test_notion_rifiutato_se_annuncio_scartato`,
    `test_notion_rifiutato_senza_valutazione`, `test_notion_non_crea_doppioni`,
    `test_aggiunta_lettera_fallita_riporta_l_url`, `test_cover_letter_salva_la_lettera_nel_contesto`.
  - Verifica: `pytest tests/test_tools.py -v` verde.
  - Fatto: anche gli errori di rete di `requests` (non solo `ErroreNotion`) diventano un messaggio d'errore per
    l'agente. Se la lettera non si aggiunge, l'artifact c'è lo stesso (`con_lettera=False`), perché la pagina
    esiste. Test in più: `test_notion_id_inesistente`, `test_creazione_fallita_risponde_con_errore`. Suite: 189
    test verdi. Lo script di prova non parte finché il task 5 non gli passa il client (`Contesto.notion` è
    obbligatorio).

- [x] **Task 4 — agente con il passo Notion**
  - Descrizione: system prompt con il passo 4; il passo 3 non chiude più l'esecuzione sotto la soglia;
    `EsitoAnnuncio.pagina`; `LIMITE_PASSI` a 12.
  - File: `agente/agente.py`, `agente/tools.py` (riassunto della valutazione), `tests/test_agente.py`.
  - Interfacce: `EsitoAnnuncio` + `pagina: PaginaNotion | None`.
  - Test (agente finto): `test_elabora_sopra_soglia_salva_pagina_con_lettera`,
    `test_elabora_sotto_soglia_salva_pagina_senza_lettera`, `test_system_prompt_ha_il_passo_notion`,
    `test_riassunto_sotto_soglia_dice_di_salvare_su_notion`.
  - Verifica: `pytest -v` verde (tutta la suite).
  - Fatto: sotto la soglia il riassunto della valutazione dice "niente lettera, chiama salva_notion". Test in più:
    `test_elabora_scartato_senza_pagina`, `test_limite_passi_con_margine_per_quattro_tool`; in `test_tools.py`
    `test_riassunto_valutazione_dice_sotto_soglia` ora controlla "salva_notion" invece di "hai finito". Suite: 195
    test verdi.

- [ ] **Task 5 — prova a mano sul database vero**
  - Descrizione: lo script di prova crea il client Notion e scrive nel log l'URL di ogni pagina; il riepilogo
    finale indica quali annunci hanno la pagina.
  - File: `agente/test_estrazione.py`.
  - Verifica: `python -m agente.test_estrazione --n 60` termina senza errori; ogni annuncio valutato ha una pagina
    nel database "Job". Rilanciato una seconda volta, non crea doppioni. **Controllo dell'utente:** aprire le
    pagine su Notion e dire se:
    - i campi sono giusti e al posto giusto;
    - la cover letter è nel corpo delle pagine sopra la soglia, leggibile, con i paragrafi separati;
    - le pagine sotto la soglia non hanno la lettera.
  - Prima prova (12/12/2026, file del 12/12, `--n 60`):
    - 60 estrazioni, 50 scartati dai filtri, 10 valutati, 4 cover letter, 10 pagine Notion create, 4 con la
      lettera. Nessun errore di Notion.
    - Sopra la soglia: Aubay Italia (80), Hays (78), Humans.tech (78), Shakers (64). Una lettera (Aubay) è stata
      riscritta una volta: la prima era di 119 parole.
    - Doppioni: invece di rilanciare tutto (altre 60 chiamate a DeepSeek), si è interrogato il database per i 10 Job
      ID: una sola pagina per ciascuno, e `esiste` la trova. Il tool non crea la pagina quando `esiste` la trova
      (`test_notion_non_crea_doppioni`).
    - Riletta da Notion la pagina di Hays: i 18 campi hanno i valori attesi; nel corpo ci sono il titolo "Cover
      letter" e due paragrafi, con l'a capo dopo "Buongiorno," dentro il primo.
    - La prova ha riscritto le lettere in `cv/modifiche/letter/`, ora con il prompt del piano 05, task 6.
    - Controllo dell'utente in attesa.

- [x] **Task 6 — coda SQLite e avvio da `scheduler.py`**
  - Descrizione: lo scraping mette gli annunci nuovi in una coda SQLite; un thread dell'agente li prende uno alla
    volta e li chiude con stato ed esito. `scheduler.py` lancia tutto. Fatto il 13/12/2026, prima della parte B
    del piano, su richiesta dell'utente.
  - File: `coda.py`, `agente/lavoratore.py`, `scheduler.py`, `scraping/esecuzione.py`, `config.yaml` (sezione
    `coda`), `agente/test_estrazione.py` (usa `crea_contesto`), `tests/test_coda.py`, `tests/test_lavoratore.py`,
    `tests/test_esecuzione.py`.
  - Interfacce:
    - `Coda(percorso)` con `aggiungi(a, giorno) -> bool`, `prendi() -> Annuncio | None`,
      `chiudi(id, stato, esito)`, `riprendi_interrotti() -> int`, `stato(id)`.
    - `esegui(..., pubblica: Callable[[Annuncio], object] | None = None)`.
    - `lavora(coda, elabora_uno, basta: threading.Event, attesa_s)`, `crea_contesto(cfg, env, cartella, llm)`.
  - Test: `test_due_thread_non_prendono_mai_lo_stesso_annuncio`,
    `test_annunci_rimasti_in_corso_tornano_nuovi_alla_ripartenza`,
    `test_in_coda_vanno_solo_gli_annunci_nuovi_con_descrizione`,
    `test_lavora_prende_gli_annunci_che_arrivano_mentre_aspetta`,
    `test_errore_su_un_annuncio_lo_chiude_come_errore_e_si_passa_al_successivo` e altri 14.
  - Verifica: `pytest -q` verde. Controllo a mano: il thread dell'agente si avvia con `config.yaml` e `.env` veri
    ed esce a coda vuota; `python scheduler.py --help` funziona sul terminale di Windows.
  - Fatto: 214 test verdi. Lo stdout di `scheduler.py` è forzato in UTF-8: con il terminale cp1252 `--help` andava
    in errore sul carattere "→". Le tracce dell'agente vanno in `dati/tracce.log`, un file al giorno (30 tenuti).

- [x] **Task 7 — dipendenza e modelli Pydantic dello stato**
  - Descrizione: `langgraph-checkpoint-sqlite` in `requirements.txt`. `Punteggio`, `Lettera` e `PaginaNotion`
    diventano `BaseModel` in `agente/schema.py`, con lo `Stato` del grafo. Si verifica che lo stato passi dal
    checkpoint SQLite e torni uguale.
  - File: `requirements.txt`, `agente/schema.py`, `agente/tools.py` (import), `tests/test_schema.py`.
  - Interfacce:
    - `Stato(BaseModel)`: `annuncio: Annuncio`, `estrazione: Estrazione | None`, `motivo_scarto: str | None`,
      `punteggio: Punteggio | None`, `lettera: Lettera | None`, `problemi_lettera: list[str]`,
      `pagina: PaginaNotion | None`.
    - `TIPI_CHECKPOINT`: la lista per `allowed_msgpack_modules`.
  - Test: `test_stato_si_crea_con_solo_l_annuncio`, `test_stato_passa_dal_checkpoint_sqlite_e_torna_uguale`,
    `test_checkpoint_senza_avvisi_sui_tipi`.
  - Verifica: `pytest -q` verde.
  - Fatto: `Stato` ha in più `pagina_gia_presente` (l'URL della pagina che c'era già), perché l'esito nella coda
    dica perché non c'è una pagina nuova. `tools.py` usa già i nuovi modelli; `notion.py` li importa da
    `agente.schema`. `Path` passa dal checkpoint senza essere nella lista dei tipi ammessi. Il test sugli avvisi
    fallisce se si toglie la lista (provato). Suite: 217 test verdi.

- [x] **Task 8 — i nodi**
  - Descrizione: `tools.py` diventa `nodi.py`. Ogni tool diventa un nodo che legge lo `Stato` e il `Contesto` e
    restituisce i campi che produce. Prompt, `chiedi_strutturato`, filtri e controlli della lettera restano
    uguali. Il `Contesto` perde `annunci`, `esiti`, `punteggi` e `lettere`.
  - File: `agente/nodi.py` (da `agente/tools.py`), `agente/lavoratore.py`, `tests/test_nodi.py` (da
    `tests/test_tools.py`).
  - Interfacce: `estrai`, `valuta`, `lettera`, `notion`, tutti `(s: Stato, runtime: Runtime[Contesto]) -> dict`.
  - Test: quelli di `test_tools.py` portati sui nodi, più `test_lettera_che_non_passa_i_controlli_lascia_i_problemi`,
    `test_notion_senza_lettera_se_la_lettera_manca`, `test_errore_strutturato_solleva`.
  - Verifica: `pytest -q` verde.
  - Fatto:
    - prompt e funzioni comuni copiati senza modifiche: un controllo li ha confrontati con quelli di `tools.py`;
    - `tools.py` e `test_tools.py` restano fino al task 9, che li toglie insieme all'agente, e anche il
      lavoratore passa al nuovo `Contesto` nel task 9;
    - casi che ora finiscono in un'eccezione: annuncio senza descrizione (`ValueError`) e pagina Notion non
      creata (`ErroreNotion`);
    - doppione su Notion: lo stato riceve `pagina_gia_presente`;
    - suite: 249 test verdi (32 in `test_nodi.py`).

- [x] **Task 9 — il grafo fisso**
  - Descrizione: `agente.py` diventa `grafo.py`, con `StateGraph(Stato, context_schema=Contesto)`, i quattro nodi
    e gli archi condizionali. Spariscono `create_agent`, `SYSTEM_PROMPT`, `LIMITE_PASSI` e i `@tool`. Il
    lavoratore e lo script di prova usano il grafo; l'`esito` nella coda diventa `Stato.model_dump(mode="json")`.
  - File: `agente/grafo.py` (da `agente/agente.py`), `agente/lavoratore.py`, `agente/test_estrazione.py`,
    `scheduler.py`, `tests/test_grafo.py` (da `tests/test_agente.py`), `tests/test_lavoratore.py`.
  - Interfacce: `crea_grafo(checkpointer=None)`, `elabora(grafo, annuncio, contesto, callbacks) -> Stato`.
  - Test (modelli finti): `test_scartato_finisce_dopo_l_estrazione_senza_altre_chiamate`,
    `test_sotto_soglia_va_su_notion_senza_lettera`, `test_sopra_soglia_lettera_poi_notion`,
    `test_esito_in_coda_e_lo_stato_in_json`.
  - Verifica: `pytest -q` verde; `python -m agente.test_estrazione --n 3` gira fino alla fine sui dati veri.
  - Fatto:
    - tolti `agente/agente.py`, `agente/tools.py`, `tests/test_agente.py`, `tests/test_tools.py`; i test ancora
      validi sono in `test_nodi.py` e `test_grafo.py`;
    - fuori dal piano: `log_tracce.py` scrive i nodi (ingresso, campi prodotti, errore) al posto dei tool, che col
      grafo non ci sono più; test aggiornati;
    - fuori dal piano: in `requirements.txt` `langgraph` prende il posto di `langchain`, che il codice non importa
      più;
    - test in più: `test_alla_soglia_si_scrive_la_lettera`, `test_pagina_gia_presente_nessuna_pagina_nuova`,
      `test_errore_in_un_nodo_esce_da_elabora`, `test_lo_stesso_grafo_serve_annunci_diversi`;
    - suite: 193 test verdi (erano 249: tolti i test di agente e tool, cioè smistamento, `riassumi`, pulizia del
      contesto e id sbagliati);
    - prova sui dati veri (`--file dati/annunci/2026-12-12.json --n 3`): 3 estrazioni, 2 scartati, 1 valutato
      (score 40), pagina già su Notion quindi nessuna nuova. Nel log ci sono i nodi `estrai`, `valuta`, `notion` e
      le chiamate al modello dentro i nodi;
    - il log della baseline (12/12) è copiato in `dati/esperimento/baseline_agente_2026-12-12.log`, perché lo
      script sovrascrive `dati/test_estrazione.log`.

- [x] **Task 10 — checkpoint SQLite e ripresa**
  - Descrizione: il grafo si compila con `SqliteSaver` su `dati/checkpoint.db` e la lista dei tipi ammessi. La
    coda conta i tentativi e rimette in coda gli errori. Il lavoratore riparte dal checkpoint se c'è, e lo cancella
    quando l'annuncio è chiuso bene.
  - File: `coda.py`, `agente/lavoratore.py`, `scheduler.py`, `config.yaml` (`checkpoint_file`,
    `coda.max_tentativi`), `tests/test_coda.py`, `tests/test_lavoratore.py`.
  - Interfacce: `Coda.riprova_errori(max_tentativi) -> int`; colonna `tentativi`.
  - Test: `test_errore_su_notion_alla_ripresa_non_rifa_estrazione_e_valutazione` (modelli finti che contano le
    chiamate), `test_ripresa_dopo_riavvio_con_un_nuovo_checkpointer_sullo_stesso_file`,
    `test_checkpoint_cancellato_se_chiuso_bene`, `test_dopo_max_tentativi_resta_in_errore`.
  - Verifica: `pytest -q` verde.
  - Fatto:
    - `crea_checkpointer(percorso)` in `grafo.py`; la ripresa è in `elabora`, non nel lavoratore. Se il checkpoint
      ha un nodo da fare si riparte con `invoke(None)`, altrimenti si cancella un eventuale checkpoint finito e si
      parte da capo; a fine giro il checkpoint si cancella;
    - in `config.yaml` le chiavi sono `coda.checkpoint` e `coda.max_tentativi` (3), dentro la sezione `coda`;
    - `prendi` conta i tentativi. Se `Coda` trova un `coda.db` senza la colonna `tentativi`, la aggiunge;
    - `test_dopo_max_tentativi_resta_in_errore` si chiama
      `test_errori_tornano_in_coda_e_dopo_max_tentativi_restano_in_errore`;
    - test in più: `test_checkpoint_resta_se_c_e_un_errore`, `test_errore_nel_primo_nodo_si_riprende_dall_estrazione`,
      `test_prendi_conta_i_tentativi`, `test_riprova_errori_non_tocca_scartati_e_valutati`,
      `test_coda_creata_prima_dei_tentativi_riceve_la_colonna` e, in `test_lavoratore.py`, il giro completo
      `test_errore_poi_ripresa_dalla_coda_dal_nodo_fallito`;
    - suite: 203 test verdi.

- [ ] **Task 11 — K lavoratori in parallelo**
  - Descrizione: `scheduler.py` avvia `coda.lavoratori` thread, ognuno con il suo `Contesto`, sullo stesso grafo
    e sulla stessa coda. Il log riporta il nome del thread. `--ora` aspetta che finiscano tutti.
  - File: `scheduler.py`, `agente/lavoratore.py`, `config.yaml` (`coda.lavoratori`), `tests/test_lavoratore.py`.
  - Test: `test_k_lavoratori_svuotano_la_coda_senza_doppioni`, `test_ogni_lavoratore_ha_il_suo_contesto`.
  - Verifica: `pytest -q` verde; `python scheduler.py --ora` con K = 3 finisce e chiude tutti gli annunci in coda.

- [ ] **Task 12 — esperimento e prova a mano**
  - Descrizione: le misure dei due confronti sugli stessi 60 annunci del 12/12. Lo script di prova scrive per ogni
    nodo chiamate, token e tempi.
  - File: `agente/test_estrazione.py` (opzione per K), `docs/piani/piano-06.md` (risultati).
  - Verifica:
    - `python -m agente.test_estrazione --file dati/annunci/2026-12-12.json --n 60` con K = 1, poi con K = 3.
      Tabella con chiamate, token, tempi ed esiti accanto alla baseline; annunci con esito diverso elencati.
    - **Controllo dell'utente:** guardare in `dati/coda.db` gli esiti di qualche annuncio, e su Notion che le
      pagine nuove abbiano campi e lettera come prima.
  - Rinviato dall'utente il 13/12/2026: le prove sui 60 annunci (K = 1 e K = 3) non sono state lanciate. Pronto:
    - `test_estrazione.py` passa da coda, grafo con checkpoint e K lavoratori (`--k`, `--etichetta`), e scrive le
      misure per nodo in `dati/esperimento/<etichetta>.json`;
    - `agente/confronto_esperimento.py` (fuori dal piano) ricava la baseline dal log del 12/12 e scrive le tabelle.
      Dal log: 60 annunci in 343 s, di cui 11 s nel tool Notion;
    - provato su 2 annunci con K = 2 (`--etichetta controllo`).

## Esito

Da scrivere a piano finito.

- **Cosa è venuto fuori:** …
- **Cosa è cambiato rispetto al piano:** …
- **Cosa resta:** …

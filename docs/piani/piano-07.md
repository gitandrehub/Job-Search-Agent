# Piano 07 — Pulizia di agente/ e scraping/

**Stato:** concluso

**Passo della pipeline:** tutti (1 → 6), nessun cambio di comportamento tranne le tracce

## Goal

`agente/` e `scraping/` contengono solo il codice che serve al sistema per girare, con nomi in inglese e un solo
commento in testa a ogni file.

## Descrizione

1. Gli script che non servono al sistema (prove a mano, esperimento, tracce di debug) vanno in `tests/`, che è nel
   `.gitignore`: restano sul disco ma non vengono pushati. `scheduler.py` smette di usare le tracce.
2. I file di `agente/` e `scraping/` prendono nomi in inglese; gli import si aggiornano ovunque.
3. Si tolgono i due `__init__.py`: Python 3 importa le cartelle anche senza (namespace package).
4. In ogni file di `agente/` e `scraping/` restano solo una docstring in testa (cosa fa, a cosa serve) e il codice:
   via i commenti `#` e le docstring di funzioni e classi. Si sistema anche la docstring di `lettera.py`, che rimanda
   a `agente/tools.py`, cancellato nel piano 06.

**Fuori da questo piano:** `scheduler.py` e `coda.py` (solo gli import cambiano), i nomi dei file di test in
`tests/` (solo gli import cambiano), le cartelle `agente/` e `scraping/` (il nome resta), i piani già scritti (citano i
vecchi nomi: sono storia).

### Struttura dei file

```
agente/                            prima                    dopo
  cv.py                         →  cv_loader.py             CV completo senza contatti e link
  filtri.py                     →  rules.py                 scarto dopo l'estrazione, zona, bonus
  grafo.py                      →  graph.py                 il grafo e il checkpoint
  lavoratore.py                 →  workers.py               thread che prendono gli annunci dalla coda
  lettera.py                    →  cover_letter.py          prompt, lingua, nome del file e controlli della lettera
  llm.py                        =  llm.py                   modello DeepSeek e LangSmith
  nodi.py                       →  nodes.py                 i quattro nodi del grafo e il Contesto
  notion.py                     =  notion.py                client REST di Notion e campi della pagina
  schema.py                     =  schema.py                modelli Pydantic e stato del grafo
  __init__.py                   →  (tolto)
  log_tracce.py                 →  tests/log_tracce.py
  test_estrazione.py            →  tests/prova_grafo.py
  confronto_esperimento.py      →  tests/confronto_esperimento.py

scraping/
  annuncio.py                   →  job_posting.py           l'Annuncio e la chiave per i duplicati
  esecuzione.py                 →  daily_run.py             l'esecuzione completa del passo 1
  filtri.py                     →  pre_filters.py           pre-filtro su titolo e località
  linkedin.py                   =  linkedin.py              ricerca e descrizioni LinkedIn
  altri_siti.py                 →  indeed_glassdoor.py      ricerca su Indeed e Glassdoor
  __init__.py                   →  (tolto)
  test_scraping.py              →  tests/prova_scraping.py
```

## Scelte

- **Le prove a mano, l'esperimento e `log_tracce.py` in `tests/`** — non servono al sistema per girare; `tests/` è
  nel `.gitignore`, quindi restano utilizzabili in locale senza finire nel push.
- **`scheduler.py` senza `LogTracce`** — le tracce servono solo al debug: in produzione `dati/tracce.log` non si
  scrive più. Il parametro `callbacks` di `elabora`/`elabora_annuncio` resta, perché `prova_grafo.py` lo usa per
  passare `LogTracce`.
- **`test_estrazione.py` → `prova_grafo.py`, `test_scraping.py` → `prova_scraping.py`** — dentro `tests/` un file
  `test_*.py` verrebbe raccolto da pytest; sono prove a mano, non test.
- **Anche `scraping/test_scraping.py` va in `tests/`** — scelta dell'utente: non serve al sistema.
- **Nomi in inglese** — scelta dell'utente. `llm.py`, `notion.py`, `schema.py`, `linkedin.py` sono già in inglese e
  restano. `filtri.py` di `agente/` diventa `rules.py` e non `post_filters.py`, perché oltre allo scarto calcola zona
  e bonus.
- **Niente `__init__.py`** — scelta dell'utente: con Python 3.12 `from agente.graph import …` funziona anche senza.
- **Solo la docstring in testa al file** — scelta dell'utente. Va contro la regola di `CLAUDE.md` ("Commenti e
  docstring in italiano, brevi, che spiegano il perché"; "il codice che gira in un thread diverso lo dice nella
  docstring"): quello che serve davvero (thread-safety, metodi interni di JobSpy) si sposta nella docstring in testa.
  Restano le `description` dei campi Pydantic e i testi dei prompt: non sono commenti, li legge il modello.

Dipendenze: nessuna.

Rischi noti:

- Il checkpoint salva il nome del modulo dei tipi (`TIPI_CHECKPOINT`): dopo il cambio di `scraping/annuncio.py` un
  checkpoint vecchio non si rilegge. Oggi `dati/checkpoint.db` è vuoto e in coda non ci sono annunci in errore (12
  scartati, 2 valutati), quindi non si perde nulla.
- Il lavoro del piano 06 non è ancora committato: i commit di questo piano andrebbero sopra quelle modifiche.
- Togliendo le docstring si perde il "perché" di alcune scelte (es. la pausa LinkedIn, `BEGIN IMMEDIATE` nella coda):
  resta solo quello che entra nella docstring in testa.

## Esperimento

Non previsto.

## Task

Ogni task è un commit (`piano 7, task M: <breve descrizione>`) e si fa solo dopo il via dell'utente.

Casi delicati da controllare in revisione: `prova_grafo.py` e `prova_scraping.py` partono da `tests/` (task 1);
`TIPI_CHECKPOINT` con i nuovi nomi dei moduli (task 2); `python -m` e pytest senza `__init__.py` (task 3).

- [x] **Task 0 — brainstorming e piano**
  - Descrizione: scelte e piano messi per iscritto e approvati prima di scrivere codice.
  - File: `docs/piani/piano-07.md`, `docs/piani/README.md` (indice).
  - Verifica: piano approvato dall'utente.

- [x] **Task 1 — script di prova e tracce in `tests/`**
  - Descrizione: sposta i quattro script e `log_tracce.py` in `tests/` con i nomi della tabella, aggiorna i loro
    import (`tests.log_tracce`) e l'uso nelle docstring (`python -m tests.prova_grafo`). `scheduler.py` perde
    `LogTracce`, il logger `tracce` e il file `tracce.log`.
  - File: `agente/log_tracce.py`, `agente/test_estrazione.py`, `agente/confronto_esperimento.py`,
    `scraping/test_scraping.py`, `scheduler.py`, `tests/test_log_tracce.py`, `tests/test_scheduler.py` (se usa le
    tracce).
  - Verifica: `pytest -q` verde; `python scheduler.py --help`, `python -m tests.prova_grafo --help` e
    `python -m tests.prova_scraping --help` partono senza errori di import.

- [x] **Task 2 — nomi in inglese**
  - Descrizione: `git mv` dei file della tabella e import aggiornati in `agente/`, `scraping/`, `scheduler.py`,
    `coda.py` e `tests/`; `TIPI_CHECKPOINT` con `scraping.job_posting`.
  - File: tutti quelli della tabella, `scheduler.py`, `coda.py`, `tests/*.py`.
  - Verifica: `pytest -q` verde; `python scheduler.py --help` parte; `grep` dei vecchi nomi dei moduli in `*.py`
    non trova nulla.

- [x] **Task 3 — via gli `__init__.py`**
  - Descrizione: cancella `agente/__init__.py` e `scraping/__init__.py`.
  - File: `agente/__init__.py`, `scraping/__init__.py`.
  - Verifica: `pytest -q` verde; `python scheduler.py --help` e `python -m tests.prova_grafo --help` partono.

- [x] **Task 4 — solo la docstring in testa**
  - Descrizione: in ogni file di `agente/` e `scraping/` una docstring in testa che dice cosa fa il file e a cosa
    serve (con le note su thread e metodi interni di JobSpy dove servono); via i commenti `#` e le docstring di
    funzioni e classi. La docstring di `cover_letter.py` non cita più `agente/tools.py`.
  - File: tutti i `.py` di `agente/` e `scraping/`.
  - Verifica: `pytest -q` verde; `grep -n "^\s*#\|  # "` su `agente/` e `scraping/` non trova commenti; controllo
    a mano dell'utente: le docstring in testa si capiscono da sole.

## Esito

- **Cosa è venuto fuori:** `agente/` ha 9 file (`cover_letter`, `cv_loader`, `graph`, `llm`, `nodes`, `notion`,
  `rules`, `schema`, `workers`), `scraping/` ne ha 5 (`daily_run`, `indeed_glassdoor`, `job_posting`, `linkedin`,
  `pre_filters`), senza `__init__.py`, ognuno con una sola docstring in testa e nessun commento. Misurato:
  `pytest -q` 205 passati dopo ogni task (come prima del piano); `python scheduler.py --help`,
  `python -m tests.prova_grafo --help` e `python -m tests.prova_scraping --help` partono; nessun vecchio nome di
  modulo negli import.
- **Cosa è cambiato rispetto al piano:**
  - `tests/prova_scraping.py` cercava `config.yaml` nella sua stessa cartella (`scraping/config.yaml`, che non
    esiste): ora la cerca nella cartella del progetto, come `prova_grafo.py`. Serviva perché lo script partisse da
    `tests/`.
  - Commenti e docstring sono stati tolti con `tokenize`/`ast` (non con regex), per non toccare i `#` dentro
    stringhe e regex; dopo, via le righe vuote rimaste dopo `class …:`/`def …:`.
- **Cosa resta:**
  - controllo a mano dell'utente delle docstring in testa;
  - una run vera (`python scheduler.py --ora`) dopo i cambi, non fatta: chiama siti, DeepSeek e Notion;
  - `python -m tests.prova_grafo --help` con l'output rediretto su Windows dà `UnicodeEncodeError` (l'help si stampa
    prima di `sys.stdout.reconfigure`): c'era già prima del piano.

# Piano 01 — Scraping schedulato alle 18

**Stato:** approvato

**Passo della pipeline:** 1 — Scraping

## Goal

Ogni giorno alle 18 un file JSON con gli annunci nuovi delle ultime 24 ore, già con titolo e descrizione.

## Descrizione

Uno script Python (`scheduler.py`) si lancia a mano da terminale e resta acceso; in futuro potrà girare su una VM
sempre accesa. Con la libreria `schedule`, ogni giorno alle 18:00 fa partire un'esecuzione che:

1. **cerca** con JobSpy gli annunci pubblicati nelle ultime 24 ore, prima su Indeed e Glassdoor (la descrizione arriva
   già con la ricerca), poi su LinkedIn (arrivano solo titolo e id), usando le ricerche di `config.yaml`;
2. **toglie i duplicati della giornata**: lo stesso annuncio trovato su più siti si tiene una volta sola;
3. **scarta subito gli annunci che non interessano** (pre-filtro su titolo e località, come il vecchio script) e li
   salva con il motivo in `dati/scartati/AAAA-MM-GG.json`;
4. **riconosce gli annunci già visti** in giorni precedenti grazie a `dati/seen.json`: restano nel file del giorno,
   segnati come già visti e con l'`id` della prima volta, così i passi successivi non li ridanno all'LLM ma duplicano
   la loro pagina Notion;
5. **scarica la descrizione LinkedIn** solo per gli annunci nuovi rimasti, con pause e nuovi tentativi;
6. **scrive** `dati/annunci/AAAA-MM-GG.json` e aggiunge a `seen.json` gli annunci nuovi.

Ogni annuncio nel file del giorno ha: `id`, `sito`, `url`, `titolo`, `azienda`, `localita`, `data_pubblicazione`,
`ricerca_remota`, `descrizione`, `gia_visto`, `id_visto`.

**Fuori da questo piano:** estrazione con l'LLM, scoring, Notion (passi 2–6); recupero delle esecuzioni saltate.

### Struttura dei file

```
scheduler.py                 avvio: legge config.yaml, programma l'esecuzione alle 18, --ora per lanciarla subito
scraping/test_scraping.py   prova a mano: un annuncio per sito, passo per passo, in un file .log
scraping/
  __init__.py
  annuncio.py                Annuncio (dataclass) e chiave() per i duplicati
  altri_siti.py              ricerca su Indeed e Glassdoor
  linkedin.py                ricerca su LinkedIn e download delle descrizioni
  filtri.py                  pre-filtro su titolo e località
  esecuzione.py              duplicati, pre-filtro, già visti, descrizioni, file del giorno, seen.json
tests/                       un file di test per modulo
pytest.ini                   pythonpath = . , testpaths = tests
dati/                        fuori da git: annunci/, scartati/, seen.json, scraping.log, prova_un_annuncio.log
```

Le funzioni che aspettano (`time.sleep`) o chiamano i siti si passano come argomento: i test usano oggetti finti e
non aspettano.

## Scelte

- **JobSpy** per la ricerca — già usato nel vecchio script, copre LinkedIn, Indeed e Glassdoor. Le alternative (API di
  aggregatori, API degli ATS, servizi a pagamento, scraping fatto da noi, avvisi via email) perdono LinkedIn, costano
  o richiedono più manutenzione.
- **`schedule`** come scheduler — semplice, tutto in Python, uguale su Windows e Linux.
- **Script lanciato a mano e sempre acceso**; forse in futuro su una VM.
- **Se alle 18 il PC è spento, l'esecuzione salta** — il problema non interessa; quindi finestra fissa di 24 ore.
- **Descrizioni LinkedIn scaricate a parte**, solo per gli annunci nuovi — `fetch_description=True` di JobSpy apre
  la pagina di ogni annuncio, anche dei già visti, senza pause né nuovi tentativi.
- **Un file JSON per esecuzione** — il passo 2 legge il file del giorno.
- **Duplicati tolti solo dentro la giornata**, con la chiave del vecchio script (titolo + prima parola dell'azienda,
  normalizzati).
- **Già visti tenuti e segnati**, non scartati — ci si può ricandidare, ma l'LLM non deve riprocessarli; su Notion si
  duplicherà la pagina (o se ne creerà una identica copiando i campi: si decide nel piano del passo 6).
- **`seen.json` associa chiave → `id` della prima volta**, lo stesso `id` che andrà su Notion.
- **Pre-filtro come il vecchio `pre_filter`** (`title_exclude`, `allowed_locations`) — scarta subito e apre meno
  pagine LinkedIn.
- **Il vecchio `prove_modelli/seen.json` resta com'è** — potrebbe servire per valutare la pipeline.
- **Niente dipendenze da Windows** — possibile VM Linux.
- **`id` = quello del sito dato da JobSpy** (`li-…`, `in-…`, `gd-…`) — non si confonde tra siti, nessun id generato
  da noi.
- **Ordine: duplicati → pre-filtro → già visto → descrizione LinkedIn** — la pagina LinkedIn si apre solo per gli
  annunci nuovi che passano il filtro. Il pre-filtro vale per tutti i siti.
- **Fra i duplicati vince Indeed/Glassdoor** — così non si apre la pagina LinkedIn.
- **Annuncio LinkedIn senza descrizione dopo i tentativi** — escluso dal file e da `seen.json`, con un avviso.
- **Scartati dal pre-filtro** — non vanno in `seen.json`.
- **Seconda esecuzione nello stesso giorno** — sovrascrive il file del giorno.
- **Log** a terminale e in `dati/scraping.log`.
- **`config.yaml`** — restano `linkedin` e `other_sites`, si aggiungono `scheduler` e `scraping`.

Dipendenze: `requirements.txt` ridotto a `python-jobspy`, `pyyaml`, `schedule` (nuova, già installata 1.2.2),
`pytest` (nuova, per i test). Le librerie del vecchio script torneranno quando un piano le userà.

Rischi noti:

- `_fetch_details` e `_search_params` sono parti interne di JobSpy (1.4.1): un aggiornamento può romperle.
- Glassdoor filtra solo per giorni (`ageInDays == 0`): forse perde gli annunci del giorno prima dopo le 18 (non
  verificato).
- `config.yaml` è nel `.gitignore`: le ricerche non sono versionate.
- Un annuncio entra in `seen.json` quando il passo 1 lo scrive, non quando l'LLM lo ha processato.

## Esperimento

Non previsto: il piano non confronta né valuta niente.

## Task

Ogni task è un commit (`piano 1, task M: <breve descrizione>`) e si fa solo dopo il via dell'utente.

Casi delicati da controllare in revisione, ognuno con un test nel task indicato: stesso annuncio su Indeed e LinkedIn
(task 6); pagina LinkedIn di un già visto o scartato che non si apre (task 6); un sito in errore che non ferma gli
altri (task 2, 3); un'eccezione che non ferma lo scheduler (task 7); NaN di pandas che non finiscono nel JSON
(task 2); nessun annuncio → file con `[]` (task 6); località vuota → fuori zona (task 5).

- [x] **Task 0 — brainstorming e piano**
  - Descrizione: scelte e piano messi per iscritto e approvati prima di scrivere codice.
  - File: `docs/piani/piano-01.md`, `docs/piani/README.md` (modello e indice), `.gitignore`.
  - Verifica: piano approvato dall'utente.

- [x] **Task 1 — struttura, dipendenze, `Annuncio` e `chiave()`**
  - Descrizione: prepara il progetto (cartelle, `requirements.txt`, pytest) e definisce come è fatto un annuncio e
    come si riconosce lo stesso annuncio su siti diversi. Tutti gli altri task usano queste due cose.
  - File: `requirements.txt`, `pytest.ini`, `.gitignore` (+ `dati/`), `scraping/__init__.py`,
    `scraping/annuncio.py`, `tests/test_annuncio.py`. Installare `pytest` nel `.venv`.
  - Interfacce:
    - `@dataclass class Annuncio`: `id: str`, `sito: str` (`"LinkedIn" | "Indeed" | "Glassdoor"`), `url: str`,
      `titolo: str`, `azienda: str`, `localita: str`, `data_pubblicazione: str | None` (ISO),
      `ricerca_remota: bool`, `descrizione: str | None`, `gia_visto: bool = False`, `id_visto: str | None = None`.
    - `chiave(titolo: str, azienda: str) -> str` — regola di `dedup_key` del vecchio script.
  - Test:
    - `test_chiave_uguale_con_nome_azienda_lungo`: `chiave("AI Engineer", "BIP") == chiave("AI Engineer", "BIP - Business Integration Partners")`
    - `test_chiave_ignora_maiuscole_punteggiatura_e_parentesi`: `chiave("A.I. Engineer (m/f)", "Acme") == chiave("ai engineer", "ACME")`
    - `test_chiave_diversa_per_azienda_diversa`
    - `test_chiave_con_azienda_vuota` non solleva errori.
  - Verifica: `.venv/Scripts/python -m pytest -v` → tutti verdi.

- [x] **Task 2 — ricerca su Indeed e Glassdoor**
  - Descrizione: per ogni sito e ogni ricerca di `config.yaml` chiede a JobSpy gli annunci delle ultime 24 ore,
    descrizione compresa, e li trasforma in `Annuncio`. Se un sito non risponde, si passa agli altri.
  - File: `scraping/altri_siti.py`, `tests/test_altri_siti.py`.
  - Interfacce:
    `cerca_altri_siti(cfg: dict, ore: int, scrape: Callable[..., pd.DataFrame] = scrape_jobs, dormi: Callable[[float], None] = time.sleep) -> list[Annuncio]`
    — stessi parametri del vecchio `search_other_sites` (`fetch_description=True`, `hours_old=ore`,
    `job_type="fulltime"` se `full_time_only`), pausa di 1–3 s tra le chiamate.
  - Test (con `scrape` finto):
    - `test_converte_le_righe_in_annunci_con_descrizione`
    - `test_nan_diventano_stringhe_vuote_o_none`
    - `test_un_sito_in_errore_non_ferma_gli_altri`
    - `test_stesso_id_in_due_ricerche_compare_una_volta`
  - Verifica: `pytest tests/test_altri_siti.py -v` verde.

- [x] **Task 3 — ricerca su LinkedIn**
  - Descrizione: per ogni zona di `config.yaml` cerca su LinkedIn e raccoglie titolo, azienda, località e id, senza
    descrizione. Aggiunge i filtri che JobSpy non passa (tempo pieno, remoto) e, se LinkedIn limita le richieste
    (429), aspetta e riprende da dove si era fermato.
  - File: `scraping/linkedin.py`, `tests/test_linkedin.py`.
  - Interfacce:
    - `class RicercaLinkedIn(jobspy.linkedin.LinkedIn)` con `extra_params: dict[str, str]` aggiunti a
      `_search_params()` (`f_JT=F` se `full_time_only`, `f_WT=2` per le ricerche remote).
    - `cerca_linkedin(cfg: dict, ore: int, scraper: RicercaLinkedIn, dormi: Callable[[float], None] = time.sleep) -> list[Annuncio]`
      — su 429 aspetta `30 * tentativo + rand(0, 15)` s e riprende da `offset=len(trovati)`, massimo 4 tentativi;
      pausa `linkedin.pause_between_requests_s` tra le ricerche.
  - Test (con scraper finto):
    - `test_annunci_linkedin_senza_descrizione`
    - `test_dopo_un_429_riprende_dall_offset_raggiunto`
    - `test_ricerca_remota_aggiunge_f_WT`
    - `test_errore_non_429_passa_alla_ricerca_successiva`
  - Verifica: `pytest tests/test_linkedin.py -v` verde.

- [x] **Task 4 — descrizioni LinkedIn**
  - Descrizione: apre la pagina di un singolo annuncio LinkedIn e ne prende la descrizione, aspettando tra una
    pagina e l'altra e riprovando se la pagina torna vuota. È l'unico punto in cui si aprono pagine LinkedIn.
  - File: `scraping/linkedin.py`, `tests/test_linkedin.py`.
  - Interfacce:
    `scarica_descrizione(scraper: RicercaLinkedIn, annuncio: Annuncio, pausa: tuple[float, float], tentativi: int, dormi: Callable[[float], None] = time.sleep) -> bool`
    — chiama `scraper._fetch_details(id senza "li-")`, prima di ogni tentativo aspetta `rand(pausa) + tentativo * 30` s.
  - Test:
    - `test_descrizione_al_primo_tentativo`
    - `test_riprova_quando_la_descrizione_e_vuota`
    - `test_restituisce_false_dopo_tutti_i_tentativi`
  - Verifica: `pytest tests/test_linkedin.py -v` verde.

- [x] **Task 5 — pre-filtro**
  - Descrizione: decide se un annuncio va scartato subito e perché: titolo da escludere (senior, lead, stage…) o
    località fuori dalle zone ammesse quando la ricerca non è remota.
  - File: `scraping/filtri.py`, `tests/test_filtri.py`.
  - Interfacce:
    `motivo_scarto(annuncio: Annuncio, filtri: dict) -> str | None` — `filtri` = sezione `filters` di `config.yaml`;
    restituisce `"titolo"`, `"località fuori zona"` o `None`.
  - Test:
    - `test_titolo_senior_scartato`: `"Senior AI Engineer"` → `"titolo"`
    - `test_titolo_junior_passa`: `"Junior ML Engineer"`, `"Torino, Piedmont"` → `None`
    - `test_localita_fuori_zona_scartata`: `"Milano"`, non remota → `"località fuori zona"`
    - `test_ricerca_remota_ignora_la_localita`: `"Milano"`, remota → `None`
    - `test_localita_vuota_in_ricerca_non_remota_scartata`
  - Verifica: `pytest tests/test_filtri.py -v` verde.

- [x] **Task 6 — esecuzione completa**
  - Descrizione: mette insieme i pezzi nell'ordine della *Descrizione* (cerca → duplicati → pre-filtro → già visti →
    descrizioni LinkedIn) e scrive il file del giorno, il file degli scartati e `seen.json`.
  - File: `scraping/esecuzione.py`, `tests/test_esecuzione.py`.
  - Interfacce:
    - `deduplica(annunci: list[Annuncio]) -> list[Annuncio]` — tiene il primo per ogni `chiave()`.
    - `scrivi_json(elementi: list[dict], percorso: Path) -> None` — UTF-8, `ensure_ascii=False`, sovrascrive.
    - `leggi_seen(percorso: Path) -> dict[str, str]` (`{}` se manca) e
      `aggiorna_seen(nuovi: dict[str, str], percorso: Path) -> None` — non sovrascrive mai l'`id` di una chiave già
      presente.
    - `esegui(cerca_altri: Callable[[], list[Annuncio]], cerca_li: Callable[[], list[Annuncio]], descrivi: Callable[[Annuncio], bool], filtri: dict, cartella_dati: Path, giorno: date) -> Path`
      — restituisce il percorso del file del giorno.
  - Test (con `tmp_path` e funzioni finte):
    - `test_stesso_annuncio_su_indeed_e_linkedin_tiene_indeed_e_non_apre_linkedin`
    - `test_annuncio_scartato_dal_prefiltro_va_negli_scartati_e_non_apre_linkedin`
    - `test_annuncio_gia_visto_resta_nel_file_segnato_e_non_apre_linkedin`
    - `test_gia_visto_su_altro_sito_porta_l_id_della_prima_volta`: seen `{chiave: "li-1"}`, oggi da Indeed come
      `"in-9"` → `id == "in-9"`, `id_visto == "li-1"`, seen resta `"li-1"`.
    - `test_linkedin_senza_descrizione_esclusa_dal_file_e_dal_seen`
    - `test_nessun_annuncio_scrive_lista_vuota`
    - `test_seen_unisce_le_chiavi_dei_giorni_precedenti`
    - `test_file_del_giorno_e_json_valido_con_accenti`
  - Verifica: `pytest -v` → tutti verdi.

- [x] **Task 7 — scheduler e configurazione**
  - Descrizione: lo script da lanciare. Legge `config.yaml`, programma l'esecuzione alle 18 e resta acceso; con
    `--ora` la fa subito, utile per provarla. Un errore in un'esecuzione finisce nel log ma non ferma lo script.
  - File: `scheduler.py`, `tests/test_scheduler.py`, `config.yaml` (fuori da git).
  - Sezioni nuove in `config.yaml`:
    ```yaml
    scheduler:
      orario: "18:00"
    scraping:
      ore_finestra: 24
      cartella_dati: "dati"
      linkedin_tentativi_descrizione: 3   # la pausa è linkedin.pause_between_requests_s
    ```
  - Interfacce:
    - `esecuzione_protetta(lavoro: Callable[[], object]) -> None` — registra un'eccezione nel log senza propagarla.
    - `main(argv: list[str] | None = None) -> int` — log su terminale e `dati/scraping.log`,
      `schedule.every().day.at(orario)`, ciclo `run_pending()`; `--ora` esegue una volta ed esce.
  - Test:
    - `test_eccezione_nell_esecuzione_non_ferma_lo_scheduler`
    - `test_esecuzione_programmata_all_orario_del_config`
  - Verifica:
    - `pytest -v` → tutti verdi.
    - Controllo a mano, insieme all'utente:
      1. `scheduler.py --ora` con `results_per_query` basso → controllare `dati/annunci/<oggi>.json` (titolo e
         descrizione presenti, niente duplicati evidenti), `dati/scartati/<oggi>.json` (motivi coerenti),
         `dati/seen.json` (chiavi → `id`). Rilanciare `--ora`: gli stessi annunci risultano `gia_visto: true` con
         `id_visto`, e nel log non ci sono download di pagine LinkedIn per loro.
      2. `orario` a 2 minuti nel futuro, `scheduler.py` senza `--ora` → l'esecuzione parte all'orario e lo script
         resta acceso.
- [x] **Task 8 — prova passo passo su un annuncio per sito**
  - Descrizione: prima di chiudere il piano, vedere con dati veri su cosa lavorerà l'LLM. Lo script prende un
    annuncio per sito (LinkedIn, Indeed, Glassdoor) e scrive in un file `.log` ogni stato intermedio: la riga grezza
    di JobSpy, l'`Annuncio` che ne esce, il pre-filtro, il controllo "già visto", la pagina LinkedIn e, alla fine,
    il dizionario esatto che finirebbe nel file del giorno.
  - Scelte:
    - Usa le stesse funzioni del passo 1 (`cerca_altri_siti`, `cerca_linkedin`, `motivo_scarto`,
      `scarica_descrizione`); i dati grezzi si leggono passando versioni di `scrape` e dello scraper LinkedIn che
      scrivono nel log quello che ricevono. Il codice del passo 1 non cambia.
    - Prima ricerca di ogni sito in `config.yaml`, al massimo 10 risultati; finestra di 24 ore, `--ore N` per
      allargarla.
    - Per ogni sito si va avanti fino al primo annuncio che passa il pre-filtro e non è già visto; quelli scartati
      prima restano nel log con il motivo. Se nessuno dei 10 passa, il log lo dice.
    - Scrive solo `dati/prova_un_annuncio.log` (sovrascritto a ogni lancio): non scrive il file del giorno né
      `seen.json`, che legge soltanto. Così una prova non fa risultare "già visti" annunci veri.
  - File: `scraping/test_scraping.py`.
  - Verifica: controllo a mano dell'utente. `.venv/Scripts/python scraping/test_scraping.py` → in
    `dati/prova_un_annuncio.log`, per ogni sito, la riga grezza, l'`Annuncio`, il pre-filtro e (per LinkedIn) la
    descrizione scaricata, fino a un annuncio con "OK"; `dati/seen.json` e `dati/annunci/` non cambiano.

## Esito

Da scrivere a piano finito.

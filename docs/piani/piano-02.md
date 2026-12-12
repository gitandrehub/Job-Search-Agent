# Piano 02 — Agente LangGraph ed estrazione dall'annuncio

**Stato:** approvato

**Passo della pipeline:** 2a — Estrazione dall'annuncio (2b — Notorietà dell'azienda: da definire)

## Goal

Un agente (`create_agent` di LangChain, su LangGraph) con DeepSeek V4 Flash che, dato un annuncio del file del
giorno, chiama il tool `estrazione_feature` e ne restituisce i campi validati da Pydantic; una prova a mano che lo
esegue sui dati veri e scrive ogni passo in un file di log.

## Descrizione

1. **Modello.** `crea_llm(cfg, env)` crea il modello DeepSeek dalla sezione `llm` di `config.yaml`, con la chiave
   `deepseek_api` del `.env`. Lo stesso modello fa da agente e da estrattore.
2. **LangSmith.** `configura_langsmith(cfg, env)` imposta le variabili d'ambiente di LangSmith (chiave
   `langsmith_api` del `.env`, nome del progetto) con il tracing **spento** di default: si accende da `config.yaml`.
3. **Schema.** `Estrazione` (Pydantic) descrive i campi del passo 2a. Le regole del vecchio prompt diventano le
   `description` dei campi, così arrivano al modello insieme allo schema. I validatori controllano nel codice quello
   che lo schema da solo non garantisce.
4. **Tool.** In `agente/tools.py`, `estrazione_feature` (`@tool`) riceve l'`id` dell'annuncio, prende titolo,
   azienda, località e descrizione (ripulita e accorciata) dagli annunci passati all'agente come contesto, chiede al
   modello l'output strutturato `Estrazione` e lo restituisce: un riassunto testuale all'agente e l'oggetto validato
   come artifact per il codice. Se la validazione fallisce riprova una volta.
5. **Agente.** `crea_agente(llm, tools)` chiama `create_agent` con il system prompt: il contesto (l'agente valuta
   annunci per il candidato) e i passi da fare, ognuno con il tool da chiamare. Oggi c'è solo il passo 2a.
   `estrai(agente, annuncio, contesto)` lancia l'agente su un annuncio e restituisce l'`Estrazione` presa
   dall'artifact del tool, oppure `None` se il tool non è stato chiamato.
6. **Log delle tracce.** Un callback di LangChain scrive in un file ogni chiamata al modello (messaggi in ingresso,
   risposta, tool chiamati, token) e ogni chiamata ai tool (argomenti, risultato, errori): fa le veci di LangSmith
   finché il tracing è spento.
7. **Prova a mano.** `agente/test_estrazione.py`, sul modello di `scraping/test_scraping.py`: legge il file del giorno
   prodotto dallo scraping, prende i primi N annunci non già visti, li passa all'agente e scrive tutto in
   `dati/test_estrazione.log`. Non scrive altri file.

**Fuori da questo piano:** filtri deterministici dopo l'estrazione (il vecchio `post_filter`); salvataggio delle
estrazioni in un file; aggancio allo scheduler; passi 3–6. Il passo 2b è nella sezione in fondo, da definire dopo il
suo brainstorming.

### Struttura dei file

```
agente/
  __init__.py
  llm.py                 crea_llm(), configura_langsmith()
  schema.py              Estrazione (Pydantic) e validatori
  tools.py               tutti i tool dell'agente: oggi estrazione_feature; pulizia della descrizione
  agente.py              system prompt, Contesto, crea_agente(), estrai()  ("il main" dove si importano i tool)
  log_tracce.py          callback che scrive le tracce nel file di log
  test_estrazione.py     prova a mano: annunci veri → agente → dati/test_estrazione.log
tests/
  test_schema.py  test_tools.py  test_agente.py  test_log_tracce.py  test_llm.py
config.yaml              + sezione langsmith
requirements.txt         + langchain, langchain-deepseek, python-dotenv
```

## Scelte

- **`create_agent` di LangChain v1** — è il metodo consigliato oggi per costruire agenti (sostituisce
  `create_react_agent` di LangGraph) e gira su LangGraph. I Deep Agents (`deepagents`) aggiungono pianificazione,
  filesystem e sotto-agenti: troppo per passi fissi.
- **Tool anche se il processo è sequenziale** — scelta dell'utente: i passi diventano tool chiamati dall'agente
  seguendo il system prompt.
- **Tutti i tool in `agente/tools.py`**, importati in `agente/agente.py` e dati a `create_agent` — scelta dell'utente.
- **Il tool riceve l'`id` e fa una sua chiamata al modello con output strutturato** (opzione A) — l'agente non
  ricopia la descrizione negli argomenti (la paga una volta, non può alterarla); il tool si testa con un modello finto.
- **Schema Pydantic `Estrazione`** — campi del vecchio `SCHEMA` fino alla RAL più `benefit`, nello stesso ordine
  (prima la frase dell'annuncio, poi il valore che ne deriva), più due campi nuovi: `competenze_obbligatorie` e
  `competenze_gradite` (servono al passo 4). `perche`, `cosa_manca`, `score` restano al passo 3.
- **Validatori nel codice** — `anni_esperienza_min` tra 0 e 30, RAL positive, `ral_min_annua_eur` ≤
  `ral_max_annua_eur`; se falliscono, una nuova chiamata, poi errore.
- **Stesso modello per agente ed estrazione**, dalla sezione `llm` esistente — un solo punto da cambiare.
  *(proposta)*
- **Annunci passati all'agente come contesto di esecuzione** (`context_schema` di `create_agent`, letto dal tool) e
  risultato restituito come artifact del tool — il codice prende l'`Estrazione` validata senza rileggere il testo
  dell'agente. *(proposta; le API si verificano nel `.venv` al task 1)*
- **Un'esecuzione dell'agente per annuncio** — messaggi separati, un errore non tocca gli altri annunci.
  *(proposta)*
- **LangSmith configurato ma spento** — 5k tracce gratis: `langsmith.tracing: false` in `config.yaml`.
- **Log delle tracce con un callback di LangChain** — stesso punto in cui si aggancia LangSmith, nessuna dipendenza
  in più. *(proposta)*
- **Pulizia della descrizione** — si riprende `clean_description` del vecchio script e `max_description_chars`
  di `config.yaml`.
- **Commit unico a fine piano** — scelta dell'utente per questo piano (task semplici), al posto di un commit per task:
  `piano 2: agente ed estrazione dall'annuncio (2a)`.

Dipendenze:

- `langchain` (porta con sé `langgraph`, `langchain-core`, `langsmith`, `pydantic`) — `create_agent`, `@tool`, callback.
- `langchain-deepseek` — modello DeepSeek per LangChain, con tool calling e output strutturato.
- `python-dotenv` — legge `.env` (già installato, era nel vecchio script).

Rischi noti:

- **Modalità di ragionamento di DeepSeek con i tool**: con il ragionamento acceso l'API vuole indietro il
  ragionamento nei messaggi successivi; da verificare che `langchain-deepseek` lo gestisca (task 1), altrimenti si
  spegne il ragionamento per l'agente.
- **Output strutturato su DeepSeek**: lo schema JSON nativo non è supportato (nota in `config.yaml`); va verificato
  quale metodo di `with_structured_output` funziona (task 1). La validazione Pydantic resta comunque nel codice.
- **Tre chiamate al modello per annuncio**: l'agente decide di chiamare il tool (non legge la descrizione), il tool
  estrae i campi dalla descrizione (l'unica chiamata che fa il lavoro), l'agente riceve il risultato e chiude. La
  prima e la terza sono il costo dell'agente rispetto a un flusso fisso: brevi, ma da guardare nel log dei token.
- **L'agente può non chiamare il tool** o passare un `id` sbagliato: `estrai` restituisce `None` e lo scrive nel log.
- Non c'è ancora un file del giorno in `dati/annunci/`: per la prova va lanciato prima `python scheduler.py --ora`.

## Esperimento

Non previsto: il piano non confronta né valuta niente. La qualità delle estrazioni la controlla l'utente nel log
(task 6).

## Task

Un solo commit a fine piano (scelta dell'utente). Le caselle si spuntano a ogni task verificato.

Casi delicati da controllare in revisione: RAL minima più alta della massima (task 2); risposta non valida al primo
tentativo e valida al secondo (task 3); `id` non presente fra gli annunci (task 3); agente che non chiama il tool
(task 4); tracing LangSmith spento di default (task 1); descrizione `None` (task 3).

- [x] **Task 0 — brainstorming e piano**
  - Descrizione: scelte e piano messi per iscritto e approvati prima di scrivere codice.
  - File: `docs/piani/piano-02.md`, `docs/piani/README.md` (indice).
  - Verifica: piano approvato dall'utente.

- [x] **Task 1 — dipendenze, modello e LangSmith**
  - Descrizione: installa le librerie, crea il modello DeepSeek da `config.yaml` e prepara LangSmith spento.
    Controlla nel codice installato le API usate nei task successivi (`create_agent` con `context_schema`,
    `ToolRuntime`, `@tool` con artifact, metodi di `with_structured_output` di DeepSeek, ragionamento con i tool).
  - File: `requirements.txt`, `config.yaml` (sezione `langsmith`), `agente/__init__.py`, `agente/llm.py`,
    `tests/test_llm.py`.
  - Interfacce:
    - `leggi_env(percorso: Path) -> dict[str, str]`
    - `crea_llm(cfg: dict, env: dict) -> BaseChatModel` — errore chiaro se manca la chiave.
    - `configura_langsmith(cfg: dict, env: dict) -> None` — imposta `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`,
      `LANGSMITH_PROJECT`.
  - Config: `langsmith: { tracing: false, progetto: "job_search", api_key_env: "langsmith_api" }`.
  - Test: `test_crea_llm_senza_chiave_da_errore`, `test_crea_llm_usa_modello_e_url_della_config`,
    `test_langsmith_spento_di_default`, `test_langsmith_acceso_da_config_imposta_chiave_e_progetto`.
  - Verifica: `pytest tests/test_llm.py -v` verde; a mano, una chiamata vera di una riga al modello risponde; nel
    piano si annota l'esito dei controlli sulle API (cosa esiste, quale metodo di output strutturato funziona).
  - Esito dei controlli (12/12/2026, `langchain` 1.6.0, `langgraph` 1.3.3, `langchain-deepseek` 1.2.1):
    - `create_agent(model, tools, system_prompt, context_schema, …)` e `ToolRuntime` (parametro `runtime` del tool,
      con `.context`) esistono come previsto.
    - `ChatDeepSeek.with_structured_output`: `function_calling` (default) e `json_mode` funzionano con
      `deepseek-flash`; `json_schema` viene convertito da LangChain in `function_calling`.
    - Ragionamento acceso (`reasoning_effort: low`) + tool: chiamata al tool e risposta dopo il `ToolMessage`
      funzionano, anche se `langchain-deepseek` non rimanda `reasoning_content` nei messaggi successivi. Il rischio
      noto non si presenta.
    - `request_extra` passato come `extra_body`; aggiunti a `llm` di `config.yaml` `temperature: 0.2` (prima fisso
      nel codice) e `max_retries: 3`. Test in più: `test_langsmith_acceso_senza_chiave_da_errore`,
      `test_leggi_env_non_tocca_le_variabili_del_processo`.

- [x] **Task 2 — schema `Estrazione`**
  - Descrizione: il modello Pydantic dei campi del passo 2a, con le regole del vecchio prompt nelle `description` e
    i validatori.
  - File: `agente/schema.py`, `tests/test_schema.py`.
  - Interfacce: `class Estrazione(BaseModel)` con i campi, nell'ordine: `lingua_annuncio`, `mansioni`,
    `pertinenza_ai`, `competenze_obbligatorie`, `competenze_gradite`, `modalita_testo`, `modalita`,
    `anni_esperienza_testo`, `anni_esperienza_min`, `seniority`, `contratto_testo`, `tipo_contratto`, `ral_testo`,
    `ral_min_annua_eur`, `ral_max_annua_eur`, `benefit` (tipi ed enum come nel vecchio `SCHEMA`; liste di stringhe
    per le competenze).
  - Test: `test_estrazione_valida_dal_vecchio_formato`, `test_ral_minima_piu_alta_della_massima_rifiutata`,
    `test_anni_negativi_rifiutati`, `test_valore_fuori_enum_rifiutato`, `test_ral_e_anni_null_accettati`.
  - Verifica: `pytest tests/test_schema.py -v` verde.

- [x] **Task 3 — tool `estrazione_feature`**
  - Descrizione: il primo tool in `agente/tools.py`. Prende l'annuncio dal contesto, ripulisce e accorcia la
    descrizione, chiede l'output strutturato al modello e restituisce riassunto + `Estrazione`.
  - File: `agente/tools.py`, `tests/test_tools.py`.
  - Interfacce:
    - `@dataclass class Contesto`: `annunci: dict[str, Annuncio]`, `llm_estrazione: BaseChatModel`,
      `max_caratteri: int`.
    - `estrazione_feature(id_annuncio: str, runtime: ToolRuntime[Contesto])` → artifact `Estrazione`.
    - `pulisci_descrizione(testo: str) -> str` — il vecchio `clean_description`.
    - `TOOLS: list` — la lista che l'agente importa.
  - Test (modello finto): `test_estrazione_restituisce_estrazione_validata`,
    `test_riprova_una_volta_se_la_risposta_non_e_valida`, `test_errore_dopo_due_risposte_non_valide`,
    `test_id_inesistente_risponde_con_errore_all_agente`, `test_descrizione_ripulita_e_accorciata`,
    `test_descrizione_none_non_rompe`.
  - Verifica: `pytest tests/test_tools.py -v` verde.

- [x] **Task 4 — agente**
  - Descrizione: system prompt (contesto + passi con il tool da chiamare), `crea_agente` con `create_agent` e i tool
    di `tools.py`, `estrai` che lancia l'agente su un annuncio e prende l'`Estrazione` dall'artifact.
  - File: `agente/agente.py`, `tests/test_agente.py`.
  - Interfacce:
    - `SYSTEM_PROMPT: str`
    - `crea_agente(llm: BaseChatModel, tools: list = TOOLS)`
    - `estrai(agente, annuncio: Annuncio, contesto: Contesto, callbacks: list | None = None) -> Estrazione | None`
  - Test (modello finto che chiama il tool): `test_estrai_restituisce_l_artifact_del_tool`,
    `test_estrai_none_se_l_agente_non_chiama_il_tool`, `test_messaggio_all_agente_contiene_id_e_titolo`.
  - Verifica: `pytest tests/test_agente.py -v` verde.

- [x] **Task 5 — log delle tracce**
  - Descrizione: callback che scrive in un file ogni chiamata al modello e ai tool, con gli stessi dati che si
    vedrebbero su LangSmith.
  - File: `agente/log_tracce.py`, `tests/test_log_tracce.py`.
  - Interfacce: `class LogTracce(BaseCallbackHandler)` costruito con un `logging.Logger`.
  - Test: `test_scrive_messaggi_e_risposta_del_modello`, `test_scrive_argomenti_e_risultato_del_tool`,
    `test_scrive_l_errore_del_tool`, `test_scrive_i_token_usati`.
  - Verifica: `pytest tests/test_log_tracce.py -v` verde.

- [x] **Task 6 — prova a mano sui dati veri**
  - Descrizione: `agente/test_estrazione.py` legge il file del giorno (o quello passato con `--file`), prende i primi
    `--n` annunci non già visti (default 3), li passa all'agente e scrive in `dati/test_estrazione.log` per ogni
    annuncio: l'annuncio, le tracce del callback, l'`Estrazione` finale o l'errore.
  - File: `agente/test_estrazione.py`.
  - Verifica: tutta la suite `pytest -v` verde; poi `python -m agente.test_estrazione --n 3` termina senza errori e
    il log contiene, per ogni annuncio, la chiamata dell'agente, la chiamata al tool, la chiamata di estrazione e
    l'`Estrazione`. **Controllo dell'utente:** confrontare a mano, per i 3 annunci, i campi estratti con il testo
    dell'annuncio (anni, RAL, contratto, modalità, competenze).
  - Prima prova (12/12/2026), in attesa del file del giorno: i 3 annunci completi di `dati/prova_un_annuncio.log`
    copiati in un file temporaneo e passati con `--file`. Suite: 75 test verdi. Risultato: 3/3 estrazioni; per
    ogni annuncio 3 chiamate al modello (agente ~620 token in ingresso, estrazione ~2650 in ingresso e 540–1450 in
    uscita, agente ~750 in ingresso con 384–512 in cache); il callback riceve anche la chiamata al modello dentro il
    tool (nodo `tools`). Corretti nel log: id delle run (ultimi 8 caratteri, i primi sono uguali negli UUID
    ordinati nel tempo) e logger `httpx2` silenziato.

## Passo 2b — Notorietà dell'azienda

Da definire dopo il brainstorming del passo 2b: scelte e task si aggiungono qui, prima di cominciare.

## Esito

Da scrivere a piano finito.

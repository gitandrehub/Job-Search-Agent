# Piano 03 — Filtri dopo l'estrazione e scoring dell'annuncio

**Stato:** in corso

**Passo della pipeline:** 3 — Scoring (con i filtri deterministici rimasti fuori dal piano 2)

## Goal

Dopo `estrazione_feature` l'annuncio passa dai vecchi filtri di scarto; se li supera, l'agente chiama un nuovo tool
che, con il CV completo e gli interessi di carriera di `config.yaml`, produce `perche`, `cosa_manca` e `score`.

## Descrizione

1. **Interessi e profilo in `config.yaml`.** Una nuova sezione `candidato` contiene il profilo, che nel vecchio
   prompt era scritto a mano ("junior, laurea magistrale…, circa 1 anno…"), e gli interessi di carriera divisi in
   due livelli:
   - `interessi_alti` (computer vision, agenti AI…): fanno salire lo score;
   - `interessi_bassi` (la parte di data…): non scartano l'annuncio, ma lo score resta basso.

   La lista la completa l'utente.
2. **CV completo per il modello.** `leggi_cv(percorso)` legge `cv/originali/cv_completo_ita.yaml` e lo restituisce
   come testo senza la sezione `contatti` e senza i campi `link`. Così all'API non vanno telefono, email e link
   (regola di `CLAUDE.md`).
3. **Filtri dopo l'estrazione.** `motivo_scarto_estrazione(annuncio, estrazione, filtri)` riprende il vecchio
   `post_filter` e scarta l'annuncio se:
   - `pertinenza_ai` è "assente";
   - chiede più anni di `max_years_required`;
   - è `senior` senza anni indicati;
   - il contratto è in `contract_exclude` e la parola compare davvero nel testo (vecchio `contract_in_text`);
   - la RAL è sotto `min_ral_eur`;
   - viene da una ricerca remota ma non è remoto ed è fuori zona.

   Le soglie sono quelle già presenti in `filters` di `config.yaml`. Il filtro sul livello LinkedIn (`job_level`)
   non si riprende: `Annuncio` non ha quel campo.
4. **Dove gira il filtro.** `estrazione_feature`, dopo aver estratto i campi, applica il filtro e salva l'esito
   (estrazione + motivo di scarto) nel contesto dell'esecuzione. Il riassunto per l'agente dice "scartato: <motivo>"
   oppure "da valutare".
5. **Tool di scoring.** `valutazione_annuncio(id_annuncio)` riceve solo l'`id`, come il tool del 2a.
   - Prende l'annuncio e la sua `Estrazione` dal contesto.
   - Se l'estrazione manca o l'annuncio è scartato, risponde con un errore e non chiama il modello: anche se
     l'agente sbaglia ordine, il filtro lo garantisce il codice.
   - Altrimenti chiede al modello l'output strutturato `Valutazione` con i campi `perche`, `cosa_manca` e `score`,
     in quest'ordine (prima i motivi, poi il numero).
   - Sullo score del modello applica i bonus di `scoring` in `config.yaml`, che si sommano:
     `score = min(100, score_llm + zone_bonus[zona] + swiss_language_bonus[lingua])`. Il bonus per la lingua vale
     solo per gli annunci in Svizzera (località con una delle `swiss_words`): oggi +10 per gli annunci in italiano,
     i più interessanti per il candidato.
6. **Prompt di scoring.**
   - Messaggio di sistema, fisso e quindi in cache su DeepSeek: le regole (le fasce 90+/70–89/50–69/<50 e le
     penalità del vecchio prompt), il profilo, gli interessi e il CV.
   - Messaggio utente: l'annuncio (descrizione ripulita e accorciata come nel 2a) e l'`Estrazione` in JSON.
   - `perche` deve citare i punti del CV che corrispondono alle mansioni e dire quanto il ruolo è vicino agli
     interessi del candidato.
7. **Agente.** Il system prompt passa a due passi: 1) `estrazione_feature`; 2) se l'annuncio non è scartato,
   `valutazione_annuncio`. La funzione che lancia l'agente restituisce un esito unico per annuncio: estrazione,
   motivo di scarto, valutazione, zona e score finale.
8. **Lingua** (task 7, aggiunto con il piano 05). Si scartano anche gli annunci in una lingua di
   `filters.lingue_escluse` (tedesco e francese), riconosciuta dall'estrazione.
9. **Prova a mano.** Lo script del piano 2 scrive nel log anche il filtro e la valutazione. L'utente controlla gli
   score su alcuni annunci veri.

**Fuori da questo piano:** notorietà dell'azienda (2b) e il suo peso sullo score; scarti salvati in un file;
aggancio allo scheduler; passi 4–6; valutazione sistematica dello scoring su un set fisso di annunci.

### Struttura dei file

```
agente/
  cv.py                  leggi_cv(): CV completo YAML → testo, senza contatti e link
  filtri.py              motivo_scarto_estrazione(), zona() — i vecchi post_filter, contract_in_text, zone_of
  schema.py              + Valutazione (Pydantic)
  tools.py               + valutazione_annuncio; Contesto con CV, profilo, interessi ed esiti del 2a
  agente.py              system prompt con il passo 2; esito unico per annuncio
  test_estrazione.py     + filtro e valutazione nel log
tests/
  test_cv.py  test_filtri_estrazione.py  + test in test_schema.py, test_tools.py, test_agente.py
config.yaml              + sezione candidato; percorso del CV completo
```

## Scelte

- **Score dato dal modello, deciso da `perche` e `cosa_manca`** — scelta dell'utente: si continua nella direzione del
  vecchio script.
- **Interessi in `config.yaml`, su due livelli (alti / bassi)** — scelta dell'utente: computer vision e agenti AI
  pesano di più; la parte di data si considera ma con score basso. Le preferenze stanno in config, non nel codice.
- **Gli interessi entrano nel prompt, non come bonus/malus nel codice** *(proposta)* — per applicare un punteggio
  fisso nel codice servirebbe un campo in più che classifichi l'area dell'annuncio. Il modello vede già mansioni e
  interessi, e lo score resta deciso dai motivi scritti in `perche`.
- **Profilo del candidato spostato dal prompt a `config.yaml`** *(proposta)* — il vecchio era scritto a mano nel
  prompt; in config si aggiorna senza toccare il codice.
- **Filtri dopo l'estrazione e prima del tool di scoring** — scelta dell'utente. Calcolati in `estrazione_feature`
  e ricontrollati da `valutazione_annuncio` *(proposta)*: l'agente sa di fermarsi senza un giro in più, e anche se
  chiama il tool lo stesso il modello non parte.
- **Il tool di scoring riceve solo l'`id`; l'`Estrazione` del 2a è in un dizionario del contesto** *(proposta)* —
  è lo schema del piano 2, e l'agente non può alterare i dati che ricopierebbe negli argomenti. In alternativa, lo
  stato del grafo (`state_schema` di `create_agent`, con il tool che restituisce un `Command`) è più "LangGraph",
  ma è più codice per lo stesso risultato.
- **CV completo dal YAML, non dal PDF** *(proposta)* — è il file master (sarà la fonte del passo 4); togliere
  `contatti` e `link` da una struttura è più sicuro che farlo con le regex sul testo del PDF.
- **Al modello di scoring vanno descrizione ed `Estrazione`** *(proposta)* — le `mansioni` estratte sono solo 20
  parole e da sole non bastano a confrontare l'annuncio con il CV. La descrizione si paga una seconda volta: ~2.600
  token per annuncio.
- **Bonus di zona del vecchio script mantenuto** — `scoring.zone_bonus` e `priority_zone_words` sono già in config.
- **+10 agli annunci in italiano in Svizzera** — scelta dell'utente: sono i più interessanti. In config come
  `swiss_language_bonus` (bonus per lingua, solo in Svizzera), si somma al bonus di zona. La Svizzera si riconosce
  dalle `swiss_words` nella località, non dalla zona: "Ticino/Como" comprende Como, che è in Italia.
- **Stesso modello, stessa sezione `llm`** — come nel piano 2.
- **Un commit per task** — regola di `CLAUDE.md`; nel piano 2 l'utente aveva scelto un commit unico.

Dipendenze: nessuna nuova (`pyyaml` c'è già).

Rischi noti:

- **Score poco stabile tra esecuzioni**: è il giudizio di un LLM con temperatura 0.2. Qui non si misura, perché
  l'esperimento è fuori dal piano.
- **Interessi interpretati in modo troppo rigido o troppo morbido**: un ruolo "data scientist" con computer vision
  può finire penalizzato come "data". Va guardato nella prova a mano.
- **Costo**: una chiamata in più per annuncio, con il CV nel messaggio di sistema (in cache dalla seconda
  chiamata) e la descrizione nel messaggio utente.
- **Il contesto contiene uno stato che cambia durante l'esecuzione** (gli esiti del 2a): va scritto nella
  docstring di `Contesto`, che oggi dice "non cambia".

## Esperimento

Non previsto: il piano non confronta prompt né modelli. La qualità degli score la controlla l'utente nella prova a
mano (task 6).

## Task

Ogni task è un commit (`piano 3, task M: <breve descrizione>`) e si fa solo dopo il via dell'utente.

Casi delicati da controllare in revisione:
- contratto "stage" inventato dal modello, senza la parola nel testo (task 2);
- RAL con il solo minimo indicato (task 2);
- annuncio remoto fuori zona (task 2);
- tool di scoring chiamato su un annuncio scartato o non estratto (task 4);
- score + bonus oltre 100 (task 4);
- contatti e link assenti nel CV mandato al modello (task 1);
- l'agente si ferma dopo uno scarto (task 5);
- annuncio in italiano a Como (Italia), che non prende il bonus per la lingua (task 2 e 4).

- [x] **Task 0 — brainstorming e piano**
  - Descrizione: scelte e piano messi per iscritto e approvati prima di scrivere codice.
  - File: `docs/piani/piano-03.md`, `docs/piani/README.md` (indice).
  - Verifica: piano approvato dall'utente.

- [x] **Task 1 — interessi in config e CV completo**
  - Descrizione: aggiunge a `config.yaml` la sezione `candidato` e il percorso del CV completo; `leggi_cv` produce
    il testo del CV per il modello, senza dati di contatto.
  - File: `config.yaml` (sezioni `candidato` e `scoring`), `agente/cv.py`, `tests/test_cv.py`.
  - Config:
    ```yaml
    candidato:
      cv_completo: "cv/originali/cv_completo_ita.yaml"
      profilo: "Junior, laurea magistrale in Data Science and Engineering (2026), circa 1 anno come
                Software & AI Engineer. Cerca un ruolo legato all'AI a tempo pieno; sede, ibrido o remoto."
      interessi_alti: [computer vision, agenti AI]      # da completare dall'utente
      interessi_bassi: [data engineering, data analysis]   # da completare dall'utente
    ```
  - Interfacce: `leggi_cv(percorso: Path) -> str`.
  - Test: `test_cv_senza_contatti`, `test_cv_senza_link`, `test_cv_contiene_esperienze_e_competenze`.
  - Verifica: `pytest tests/test_cv.py -v` verde; l'utente completa le due liste di interessi.
  - Fatto (12/12/2026): oltre a togliere le chiavi, `leggi_cv` controlla il testo finale con una regex e solleva un
    errore se resta un URL o un'email (test in più: `test_cv_con_un_link_fuori_dai_campi_noti_da_errore`). Sul CV vero:
    ~4.000 caratteri, nessun contatto né link ("R@1" resta, non è un'email).

- [x] **Task 2 — filtri dopo l'estrazione**
  - Descrizione: i vecchi `post_filter`, `contract_in_text` e `zone_of`, riscritti su `Annuncio` ed `Estrazione`.
  - File: `agente/filtri.py`, `tests/test_filtri_estrazione.py`.
  - Interfacce:
    - `motivo_scarto_estrazione(annuncio: Annuncio, e: Estrazione, filtri: dict) -> str | None`
    - `zona(annuncio: Annuncio, e: Estrazione, cfg: dict) -> str` — "Ticino/Como", "Svizzera", "Remoto", "Italia".
    - `in_svizzera(annuncio: Annuncio, cfg: dict) -> bool` — località con una delle `scoring.swiss_words`.
    - Fatto con firme diverse: `zona(annuncio, e, filtri, scoring)` e `in_svizzera(annuncio, scoring)`, con le
      sezioni di config al posto di tutta la config (il `Contesto` tiene solo quelle). Il calcolo dei bonus è in
      `bonus(annuncio, e, zona, scoring)` nello stesso file. Test in più: `test_ral_con_il_solo_minimo_indicato`,
      `test_bonus_italiano_in_ticino_si_somma_alla_zona`, `test_bonus_senza_regole_in_config_e_zero`.
  - Test: `test_pertinenza_assente_scartato`, `test_troppi_anni_scartato`, `test_senior_senza_anni_scartato`,
    `test_senior_con_anni_ammessi_passa`, `test_stage_scartato_se_scritto_nel_testo`,
    `test_stage_inventato_dal_modello_passa`, `test_ral_bassa_scartata`, `test_range_ral_che_arriva_al_minimo_passa`,
    `test_ricerca_remota_non_remoto_fuori_zona_scartato`, `test_annuncio_valido_passa`, `test_zona_ticino`,
    `test_zona_svizzera`, `test_zona_remoto`, `test_lugano_in_svizzera`, `test_como_non_in_svizzera`.
  - Verifica: `pytest tests/test_filtri_estrazione.py -v` verde.

- [x] **Task 3 — schema `Valutazione`**
  - Descrizione: il modello Pydantic del passo 3. Le regole del vecchio prompt stanno nelle `description`: `perche`
    in max 25 parole, con i punti del CV e la vicinanza agli interessi; `cosa_manca` in max 20 parole, con i
    requisiti obbligatori che mancano; le fasce dello score.
  - File: `agente/schema.py`, `tests/test_schema.py`.
  - Interfacce: `class Valutazione(BaseModel)`: `perche: str`, `cosa_manca: str`, `score: int` (0–100).
  - Test: `test_valutazione_valida`, `test_score_fuori_range_rifiutato`.
  - Verifica: `pytest tests/test_schema.py -v` verde.

- [x] **Task 4 — filtro in `estrazione_feature` e tool `valutazione_annuncio`**
  - Descrizione:
    - `estrazione_feature` applica il filtro, salva estrazione e motivo nel contesto e lo dice nel riassunto.
    - Il nuovo tool costruisce i messaggi (sistema fisso con regole, profilo, interessi e CV; utente con annuncio
      ed `Estrazione`), chiede `Valutazione` con un nuovo tentativo come nel 2a, applica il bonus di zona e
      restituisce riassunto + artifact.
  - File: `agente/tools.py`, `tests/test_tools.py`.
  - Interfacce:
    - `Contesto` + `cv: str`, `candidato: dict`, `cfg_filtri: dict`, `cfg_scoring: dict`,
      `esiti: dict[str, EsitoEstrazione]` (scritto dal tool del 2a).
    - `valutazione_annuncio(id_annuncio: str, runtime: ToolRuntime[Contesto])` → artifact `Punteggio`
      (`valutazione: Valutazione`, `zona: str`, `score: int`).
    - `TOOLS = [estrazione_feature, valutazione_annuncio]`.
  - Test (modello finto): `test_estrazione_scartata_lo_dice_all_agente`, `test_esito_estrazione_salvato_nel_contesto`,
    `test_valutazione_restituisce_score_con_bonus_di_zona`, `test_italiano_in_svizzera_prende_10_in_piu`,
    `test_italiano_a_como_non_prende_bonus_lingua`, `test_score_con_bonus_non_supera_100`,
    `test_valutazione_rifiutata_se_annuncio_scartato`, `test_valutazione_rifiutata_senza_estrazione`,
    `test_prompt_di_sistema_contiene_cv_e_interessi`, `test_prompt_di_sistema_uguale_per_annunci_diversi`,
    `test_valutazione_riprova_una_volta_se_non_valida`.
  - Verifica: `pytest tests/test_tools.py -v` verde.
  - Fatto con queste differenze:
    - `Contesto` ha `llm_valutazione` separato da `llm_estrazione` (nella prova sono lo stesso modello), così i
      test usano due modelli finti. I campi si chiamano `filtri` e `scoring`, non `cfg_filtri` e `cfg_scoring`.
    - `estrai_campi` è diventato `chiedi_strutturato(llm, schema, messaggi)`, che serve a tutti e due i tool.
    - Nel prompt la regola sugli interessi bassi è "lo score non supera 60".
    - Test in più: `test_estrazione_valida_dice_da_valutare`, `test_inglese_in_svizzera_non_prende_bonus_lingua`,
      `test_messaggio_di_valutazione_contiene_annuncio_ed_estrazione`.

- [x] **Task 5 — agente con il passo di scoring**
  - Descrizione: system prompt con i due passi e la regola "se l'annuncio è scartato, fermati"; `LIMITE_PASSI` da
    rivedere (ora 5 passi: agente, tool, agente, tool, agente); `estrai` diventa `elabora` e restituisce l'esito
    unico per annuncio.
  - File: `agente/agente.py`, `tests/test_agente.py`, `tests/test_log_tracce.py` (se usa `estrai`).
  - Interfacce: `elabora(agente, annuncio, contesto, callbacks=None) -> EsitoAnnuncio | None`, dove
    `EsitoAnnuncio` contiene `estrazione`, `motivo_scarto`, `punteggio` (None se scartato).
  - Test (agente finto): `test_elabora_annuncio_valido_ha_estrazione_e_punteggio`,
    `test_elabora_annuncio_scartato_ha_motivo_e_niente_punteggio`, `test_elabora_none_se_l_agente_non_chiama_i_tool`.
  - Verifica: `pytest -v` verde (tutta la suite).
  - Fatto: `LIMITE_PASSI` resta 10, che basta per i 5 passi. Estrazione e motivo di scarto si leggono dal
    `Contesto`, il punteggio dall'artifact di `valutazione_annuncio`. Test in più:
    `test_elabora_scartato_anche_se_l_agente_chiama_lo_stesso_la_valutazione`. Suite: 116 test verdi.

- [ ] **Task 6 — prova a mano sui dati veri**
  - Descrizione: lo script del piano 2 usa `elabora` e scrive nel log, per ogni annuncio, il motivo di scarto
    oppure `perche`, `cosa_manca`, score del modello, zona e score finale; alla fine un riepilogo con gli annunci
    ordinati per score.
  - File: `agente/test_estrazione.py`.
  - Verifica: `python -m agente.test_estrazione --n 5` termina senza errori e il log contiene, per ogni annuncio, le
    chiamate ai tool e l'esito. **Controllo dell'utente:** per gli annunci valutati, leggere `perche`, `cosa_manca`
    e score e dire se sono coerenti con il CV e con gli interessi (in particolare un annuncio di computer vision o
    agenti contro uno "data").
  - Prima prova (12/12/2026, `--n 5` sul file del 12/12): 5 estrazioni su 5.
    - 4 annunci scartati dai filtri: 3 per "4+ anni", 1 per stage. I motivi corrispondono alle frasi estratte
      dagli annunci.
    - 1 annuncio valutato: Data Analyst, AXA Partners, Roma. Score 35, senza bonus. Il `perche` lo dice lontano
      dagli interessi (BI e dashboard).
    - Per l'annuncio valutato ci sono 5 chiamate al modello (agente, estrazione, agente, valutazione, agente). La
      valutazione ha ~5.500 token in ingresso, nessuno in cache alla prima chiamata.
    - Controllo dell'utente in attesa: con un solo annuncio valutato serve una prova con più annunci.

- [x] **Task 7 — scarto degli annunci in tedesco e francese**
  - Descrizione: aggiunto durante il brainstorming del piano 05. Il candidato non si candida ad annunci in tedesco o
    francese: `motivo_scarto_estrazione` li scarta in base a `lingua_annuncio`, che l'estrazione già restituisce.
    È il primo controllo del filtro, così né lo scoring né la cover letter partono. Le lingue escluse sono in
    `filters.lingue_escluse` di config.
  - File: `config.yaml`, `agente/filtri.py`, `tests/test_filtri_estrazione.py`, `tests/test_tools.py` (`FILTRI`).
  - Test: `test_annuncio_in_tedesco_scartato`, `test_annuncio_in_francese_scartato`,
    `test_annuncio_in_inglese_passa`.
  - Verifica: `pytest -v` verde (tutta la suite).
  - Fatto: il motivo di scarto è "annuncio in tedesco" / "annuncio in francese". Suite: 119 test verdi.

## Esito

Da scrivere a piano finito.

- **Cosa è venuto fuori:** …
- **Cosa è cambiato rispetto al piano:** …
- **Cosa resta:** …

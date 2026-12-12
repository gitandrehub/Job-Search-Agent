# Piano 05 — Cover letter

**Stato:** in corso

**Passo della pipeline:** 5 — Cover letter

## Goal

Per ogni annuncio con score ≥ 60 l'agente chiama un nuovo tool, `cover_letter`, che scrive una lettera breve nello
stile delle lettere del candidato, la controlla e la salva in `cv/modifiche/letter/<azienda>_<posizione>.txt`.

## Descrizione

1. **Config.** Una nuova sezione `cover_letter` in `config.yaml` contiene:
   - la soglia (60);
   - il percorso delle lettere d'esempio (`cv/originali/cover_letter.txt`) e la cartella di uscita;
   - l'apertura fissa in italiano e in inglese;
   - il limite di parole;
   - le parole vietate.
2. **La lettera ha due parti.**
   - **Apertura fissa** — saluto e descrizione del lavoro attuale. È sempre la stessa: il codice la prende da config
     nella lingua giusta e il modello non la riscrive.
   - **Seconda parte**, scritta dal modello: cosa colpisce dell'annuncio e perché interessa quel lavoro, più al
     massimo una frase di chiusura (come "mi farebbe piacere sentirci per una breve chiamata conoscitiva").
3. **Lingua.** Se l'annuncio è in italiano (`Estrazione.lingua_annuncio`) la lettera è in italiano, altrimenti in
   inglese. Tedesco e francese non arrivano: li scarta il filtro dopo l'estrazione (piano 03, task 7).
4. **Prompt per DeepSeek** (few-shot).
   - **Messaggio di sistema**, fisso e quindi in cache. Contiene:
     - il ruolo: il candidato stesso che scrive di suo pugno, non un assistente;
     - le regole di stile: linguaggio semplice e umile, niente termini gonfiati, curiosità e voglia di imparare,
       frasi brevi, niente elenchi, niente formule da lettera standard;
     - la regola di non citare esperienze, competenze o risultati;
     - il profilo e gli interessi del candidato (sezione `candidato` di config);
     - le lettere d'esempio lette dal file (oggi due), con l'indicazione di imitarne tono e lunghezza anche quando
       si scrive in inglese.
   - **Messaggio utente**: l'annuncio (lo stesso testo del 2a), la lingua, le mansioni e la seniority. Niente
     `cosa_manca` dello scoring e niente anni richiesti: il modello non deve parlare di requisiti mancanti.
5. **Controlli deterministici** sulla seconda parte, prima di salvarla:
   - non supera il limite di parole;
   - non contiene parole vietate né il trattino lungo "—";
   - non ripete l'apertura;
   - ogni numero presente si trova anche nel testo dell'annuncio.

   Se un controllo fallisce si fa una seconda chiamata, con i problemi trovati. Se fallisce anche quella, il tool
   risponde con un errore e la lettera non si salva.
6. **Tool `cover_letter(id_annuncio)`.**
   - Riceve solo l'`id`, come gli altri tool.
   - Prende annuncio, estrazione e punteggio dal `Contesto`. Il punteggio, oggi solo nell'artifact di
     `valutazione_annuncio`, va anche in un dizionario del contesto.
   - Se l'annuncio non ha punteggio o ha score < soglia, risponde con un errore senza chiamare il modello: la soglia
     la garantisce il codice, come il filtro nel piano 03.
   - Altrimenti compone apertura + seconda parte, salva il file e restituisce come artifact una `Lettera` (testo,
     lingua, percorso).
7. **Nome del file.** `<azienda>_<posizione>.txt`, da cui si tolgono i caratteri non validi su Windows
   (`<>:"/\|?*`). Gli spazi diventano `-` e il nome si tronca a 120 caratteri. Se il file esiste già si sovrascrive.
8. **Agente.**
   - Il riassunto di `valutazione_annuncio` dice "sopra la soglia" o "sotto la soglia".
   - Il system prompt ha un passo 3: se l'annuncio è sopra la soglia, chiama `cover_letter`; altrimenti hai finito.
   - `EsitoAnnuncio` ha un campo `lettera`.
9. **Prova a mano.** Lo script di prova scrive nel log la lettera e il percorso del file. Lo stile lo giudica
   l'utente.

**Fuori da questo piano:**
- passo 4 (CV adattato) e passo 2b (notorietà dell'azienda): la seconda parte resterà simile tra annunci finché non
  ci sono informazioni sull'azienda;
- Notion (passo 6) e aggancio allo scheduler;
- valutazione sistematica delle lettere su un set fisso di annunci.

### Struttura dei file

```
agente/
  lettera.py             leggi_esempi(), lingua_lettera(), nome_file(), problemi_lettera(), messaggi_lettera()
  tools.py               + cover_letter; Contesto con punteggi e config della lettera; riassunto con la soglia
  agente.py              system prompt con il passo 3; EsitoAnnuncio.lettera
  test_estrazione.py     + lettera nel log
tests/
  test_lettera.py        + test in test_tools.py, test_agente.py
config.yaml              + sezione cover_letter
```

## Scelte

- **Lettera breve, in due parti: apertura con il lavoro attuale + cosa colpisce dell'annuncio** — scelta
  dell'utente, sul modello delle sue lettere.
- **Few-shot con le lettere del candidato** — scelta dell'utente: il modello imita tono e lunghezza invece di
  partire da zero. L'utente ha tolto dal file la lettera sui "3-5 anni che non ho", perché il modello non ne copi
  lo schema.
- **Il modello non vede `cosa_manca`** — scelta dell'utente: non deve scrivere dei requisiti che mancano.
- **Lingua dell'annuncio: italiano se è in italiano, altrimenti inglese, con l'apertura inglese tradotta una volta**
  — scelta dell'utente (opzione A). Gli esempi restano in italiano.
- **Annunci in tedesco o francese scartati nel filtro dopo l'estrazione** — scelta dell'utente: la lingua la
  riconosce già l'estrazione, e così meno annunci arrivano a scoring e lettera. Fatto come task 7 del piano 03.
- **Soglia 60, in `config.yaml`** — scelta dell'utente.
- **Uscita in `cv/modifiche/letter/<azienda>_<posizione>.txt`** — scelta dell'utente. `cv/` è già nel `.gitignore`.
- **Apertura fissa in config, il modello scrive solo la seconda parte** *(proposta)* — l'utente ha detto che la
  descrizione del ruolo "sarà sempre quella". Così non può essere riscritta male, e il controllo sulle invenzioni
  riguarda solo la parte nuova.
- **Il modello non riceve il CV, solo profilo e interessi** *(proposta)* — l'esperienza è già nell'apertura. Senza
  CV il modello non ha risultati da citare, e il controllo sui numeri si può fare contro il solo annuncio. È il modo
  in cui il codice, e non il prompt, garantisce la regola di `CLAUDE.md` sulle invenzioni. *Cambiata nel task 6:
  l'utente vuole esempi concreti dai suoi progetti, quindi il modello vede il CV.*
- **Esempi letti dal file `cover_letter.txt`, separati dalle righe di trattini** *(proposta)* — per aggiungere una
  lettera non serve toccare il codice. Il percorso è in config.
- **Testo libero, non output strutturato** *(proposta)* — c'è un solo campo, e il JSON costringe a fare l'escape di
  a capo e virgolette. I controlli si fanno sul testo.
- **Una nuova chiamata se i controlli falliscono, poi errore senza salvare** *(proposta)* — come `TENTATIVI` negli
  altri tool. Meglio nessuna lettera che una con un numero inventato.
- **La soglia la controlla il codice nel tool, non solo il prompt dell'agente** *(proposta)* — come il filtro del
  piano 03: anche se l'agente sbaglia, sotto soglia il modello non parte.
- **Punteggio salvato nel `Contesto`** *(proposta)* — è lo schema già usato per l'estrazione: il tool non riceve
  dati dall'agente.
- **Se il nome del file esiste già si sovrascrive** *(proposta)* — rilanciare lo stesso annuncio aggiorna la
  lettera. Due annunci con stessa azienda e stesso titolo (es. due sedi) producono lettere quasi uguali.
- **Stesso modello e stessa sezione `llm`** — come nei piani 2 e 3; in `Contesto` c'è un campo `llm_lettera` a
  parte, così i test usano un modello finto.

Dipendenze: nessuna nuova.

Rischi noti:

- **Stile da LLM che passa i controlli**: le parole vietate prendono solo i casi evidenti. Il giudizio vero è
  dell'utente (task 5).
- **Seconda parte quasi uguale tra annunci**: senza informazioni sull'azienda (2b) è atteso, come ha detto l'utente.
- **Numeri scritti in lettere** ("tre anni") sfuggono al controllo sui numeri.
- **Temperatura 0.2** (quella di config, la stessa per tutti i passi): le lettere possono uscire poco variate. Qui
  non si cambia.
- **Costo**: una chiamata in più per gli annunci sopra la soglia, con la descrizione nel messaggio utente.

## Esperimento

Non previsto: il piano non confronta prompt né modelli. La qualità delle lettere la controlla l'utente nella prova
a mano (task 5).

## Task

Ogni task è un commit (`piano 5, task M: <breve descrizione>`) e si fa solo dopo il via dell'utente.

Casi delicati da controllare in revisione:
- numero inventato nella lettera, assente dall'annuncio (task 2);
- numero preso dall'annuncio, che passa (task 2);
- `cosa_manca` assente dal messaggio per il modello (task 2);
- apertura ripetuta dal modello nella seconda parte (task 2);
- azienda o titolo con `/` o `:` nel nome del file (task 1);
- `cover_letter` chiamato sotto soglia, su un annuncio scartato o non valutato (task 3);
- seconda risposta ancora non valida: niente file salvato (task 3);
- l'agente si ferma sotto la soglia (task 4).

- [x] **Task 0 — brainstorming e piano**
  - Descrizione: scelte e piano messi per iscritto e approvati prima di scrivere codice.
  - File: `docs/piani/piano-05.md`, `docs/piani/README.md` (indice).
  - Verifica: piano approvato dall'utente.

- [x] **Task 1 — config, esempi, lingua della lettera e nome del file**
  - Descrizione: la sezione `cover_letter` in config. Le funzioni di `agente/lettera.py` che non chiamano il
    modello: lettura degli esempi dal file, scelta della lingua, nome del file.
  - File: `config.yaml`, `agente/lettera.py`, `tests/test_lettera.py`.
  - Config (l'utente controlla la traduzione inglese e la lista di parole vietate):
    ```yaml
    cover_letter:
      soglia_score: 60
      esempi: "cv/originali/cover_letter.txt"   # lettere separate da righe di trattini
      cartella: "cv/modifiche/letter"
      max_parole: 90                            # solo la seconda parte: negli esempi è tra 45 e 75
      apertura:
        Italiano: |-
          Buongiorno,
          lavoro come Software & AI Engineer su dispositivi embedded per il conteggio delle persone. Seguo i modelli che girano a bordo e buona parte del firmware che ci sta attorno. Il fatto è che oggi l'AI è solo una parte di quello che faccio, e io vorrei che diventasse il mio lavoro principale.
        Inglese: |-
          Hello,
          I work as a Software & AI Engineer on embedded devices that count people. I look after the models that run on the device and a good part of the firmware around them. The thing is, today AI is only one part of what I do, and I would like it to become my main job.
      parole_vietate: [appassionato, entusiasta, sinergia, innovativo, all'avanguardia, dinamico, stimolante,
                       "non vedo l'ora", passionate, thrilled, excited, cutting-edge, leverage, synergy, dynamic,
                       "I am confident"]
    ```
  - Interfacce:
    - `leggi_esempi(percorso: Path) -> list[str]` — le lettere del file, senza le righe di trattini e senza vuoti.
    - `lingua_lettera(e: Estrazione) -> str` — "Italiano" o "Inglese".
    - `nome_file(azienda: str, titolo: str) -> str`.
  - Test: `test_esempi_letti_senza_separatori` (il file di prova ha due lettere),
    `test_annuncio_italiano_lettera_in_italiano`, `test_annuncio_inglese_lettera_in_inglese`,
    `test_annuncio_altra_lingua_lettera_in_inglese`, `test_nome_file_senza_caratteri_non_validi`,
    `test_nome_file_con_spazi`, `test_nome_file_troncato`.
  - Verifica: `pytest tests/test_lettera.py -v` verde.
  - Fatto: i caratteri non validi diventano "-" come gli spazi ("AI/ML Engineer" → "AI-ML-Engineer"); una parte
    vuota diventa "senza-nome". Le parole vietate sono in minuscolo in config: il confronto (task 2) ignora le
    maiuscole. Test in più: `test_esempi_senza_righe_vuote_in_fondo`, `test_nome_file_con_parte_vuota`. Sul file
    vero: 2 esempi, seconda parte di ~73 e ~43 parole. Suite: 128 test verdi.

- [x] **Task 2 — prompt e controlli deterministici**
  - Descrizione: i messaggi per il modello (sistema fisso con regole di stile, profilo, interessi ed esempi; utente
    con annuncio, lingua, mansioni e seniority, senza `cosa_manca`) e i controlli sulla seconda parte.
  - File: `agente/lettera.py`, `tests/test_lettera.py`.
  - Interfacce:
    - `messaggi_lettera(annuncio, e: Estrazione, lingua: str, esempi: list[str], candidato: dict,
      max_caratteri: int) -> list[BaseMessage]` — non riceve la `Valutazione`.
    - `problemi_lettera(testo: str, testo_annuncio: str, apertura: str, cfg: dict) -> list[str]` — lista vuota se
      va bene.
  - Test: `test_prompt_di_sistema_contiene_gli_esempi`, `test_prompt_di_sistema_uguale_per_annunci_diversi`,
    `test_prompt_di_sistema_senza_cv`, `test_messaggio_contiene_lingua_e_mansioni`, `test_lettera_valida_senza_problemi`,
    `test_lettera_troppo_lunga`, `test_parola_vietata`, `test_trattino_lungo`, `test_apertura_ripetuta`,
    `test_numero_inventato`, `test_numero_preso_dall_annuncio_passa`.
  - Verifica: `pytest tests/test_lettera.py -v` verde.
  - Fatto con queste differenze:
    - `messaggi_lettera(testo_annuncio: str, e, lingua, apertura: str, esempi, candidato, max_parole: int)`: riceve
      il testo dell'annuncio già pronto (`tools.testo_annuncio`), perché importare `tools.py` da `lettera.py`
      creerebbe un import circolare. L'apertura va nel messaggio utente, così il modello sa da dove continuare.
    - Nel messaggio di sistema c'è `interessi_alti`, non `interessi_bassi`: alla lettera serve solo cosa interessa.
    - Il controllo sull'apertura guarda il saluto iniziale e le frasi dell'apertura di almeno 5 parole.
    - Test in più: `test_messaggio_senza_anni_richiesti`, `test_lettera_vuota`, `test_saluto_ripetuto`,
      `test_numero_contenuto_in_un_altro_non_passa`.

- [x] **Task 3 — tool `cover_letter`**
  - Descrizione:
    - `valutazione_annuncio` salva il punteggio nel contesto e dice nel riassunto se è sopra o sotto la soglia.
    - Il nuovo tool controlla la soglia, chiama il modello (con una seconda chiamata se ci sono problemi), compone
      apertura + seconda parte e salva il file.
  - File: `agente/tools.py`, `tests/test_tools.py`.
  - Interfacce:
    - `Contesto` + `llm_lettera: BaseChatModel`, `lettera: dict` (sezione `cover_letter`), `esempi: list[str]`,
      `punteggi: dict[str, Punteggio]`.
    - `cover_letter(id_annuncio: str, runtime: ToolRuntime[Contesto])` → artifact `Lettera` (`testo: str`,
      `lingua: str`, `percorso: Path`).
    - `TOOLS = [estrazione_feature, valutazione_annuncio, cover_letter]`.
  - Test (modello finto, cartella temporanea): `test_messaggio_al_modello_senza_cosa_manca`,
    `test_lettera_salvata_con_apertura_e_seconda_parte`,
    `test_lettera_in_inglese_usa_apertura_inglese`, `test_lettera_rifiutata_sotto_soglia`,
    `test_lettera_rifiutata_senza_valutazione`, `test_lettera_riprova_con_i_problemi_trovati`,
    `test_lettera_non_salvata_se_la_seconda_risposta_non_va`, `test_riassunto_valutazione_dice_sopra_soglia`,
    `test_riassunto_valutazione_dice_sotto_soglia`.
  - Verifica: `pytest tests/test_tools.py -v` verde.
  - Fatto con queste differenze:
    - `Contesto` ha anche `cartella_lettere: Path`, già risolta da chi crea il contesto: la cartella di config è
      relativa al progetto, non alla cartella da cui si lancia lo script.
    - La seconda chiamata riceve la prima risposta e i problemi trovati (`scrivi_seconda_parte`).
    - La soglia è "score ≥ 60": a 60 la lettera si scrive.
    - Test in più: `test_lettera_alla_soglia_si_scrive`, `test_lettera_rifiutata_se_annuncio_scartato`,
      `test_lettera_id_inesistente`, `test_lettera_sovrascrive_il_file_esistente`, `test_lettera_crea_la_cartella`.
      Suite: 157 test verdi.

- [x] **Task 4 — agente con il passo della lettera**
  - Descrizione: system prompt con il passo 3 ("se la valutazione dice sopra la soglia chiama `cover_letter`,
    altrimenti hai finito"); `EsitoAnnuncio.lettera`. `LIMITE_PASSI` resta 10: ora servono 7 passi.
  - File: `agente/agente.py`, `tests/test_agente.py`.
  - Interfacce: `EsitoAnnuncio` + `lettera: Lettera | None` (None se sotto soglia, scartato o non scritta).
  - Test (agente finto): `test_elabora_sopra_soglia_ha_la_lettera`, `test_elabora_sotto_soglia_senza_lettera`.
  - Verifica: `pytest -v` verde (tutta la suite).
  - Fatto: punteggio e lettera si prendono dagli artifact dei tool con una funzione comune (`artifact`). Test in
    più: `test_elabora_sotto_soglia_senza_lettera_anche_se_l_agente_la_chiede`,
    `test_system_prompt_ha_il_passo_della_lettera`. Suite: 161 test verdi.

- [ ] **Task 5 — prova a mano sui dati veri**
  - Descrizione: lo script di prova costruisce il `Contesto` con la config della lettera e gli esempi. Scrive nel
    log, per ogni annuncio sopra soglia, la lettera e il percorso del file; il riepilogo finale indica quali hanno
    la lettera.
  - File: `agente/test_estrazione.py`.
  - Verifica: `python -m agente.test_estrazione --n 10` termina senza errori; per gli annunci con score ≥ 60 c'è il
    file in `cv/modifiche/letter/`. **Controllo dell'utente:** leggere le lettere e dire se:
    - suonano scritte da lui e non da un LLM;
    - sono lunghe come le sue;
    - non dicono cose false;
    - quelle in inglese hanno lo stesso tono.
  - Prima prova (12/12/2026, file del 12/12):
    - Con `--n 10` nessun annuncio supera 60 e non si scrivono lettere. Si è rifatto con `--n 60`.
    - `--n 60`: 60 estrazioni, 51 scartati dai filtri, 9 valutati, 4 sopra la soglia.
    - 3 lettere salvate, tutte in italiano: Hays (85), Humans.tech (85), Shakers (60). La seconda parte di tutte e
      tre è lunga 88 parole, appena sotto il limite di 90. Negli esempi dell'utente è di 43 e 73.
    - 1 lettera non salvata: Aubay Italia, Computer Vision Engineer (80). La prima risposta aveva 102 parole, la
      seconda 91; nessun altro problema.
    - Nessun annuncio in inglese sopra la soglia: l'apertura inglese non è ancora stata provata su dati veri.
    - Controllo dell'utente in attesa.
  - Feedback dell'utente sulle 3 lettere: lingua e sintassi vanno bene. Non va il "mi ha colpito": l'utente
    preferisce "mi interessa", "mi incuriosisce", interessi che corrispondano ai suoi ed esempi concreti dai suoi
    progetti (sistemi agentici della tesi, reti neurali al lavoro). Prove nello scratchpad: il prompt con ruolo
    definito del task 6 è quello che l'utente ha scelto di portare nel progetto.

- [x] **Task 6 — prompt con ruolo definito e CV**
  - Descrizione: cambia la scelta "il modello non riceve il CV" (decisione dell'utente dopo le prove del task 5).
    `PROMPT_LETTERA` dà al modello il ruolo del candidato (curioso, umile, concreto, scrive come parla) invece di
    elencare espressioni da usare o evitare. Il modello riceve il CV (`leggi_cv`, senza contatti e link) e cita uno o
    due progetti collegati a quello che gli interessa dell'annuncio. I numeri sono ammessi se sono nell'annuncio o
    nel CV (il prompt chiede comunque di non scriverne).
  - File: `agente/lettera.py`, `agente/tools.py`, `tests/test_lettera.py`, `tests/test_tools.py`.
  - Interfacce:
    - `messaggi_lettera(testo_annuncio, e, lingua, apertura, esempi, candidato, cv: str, max_parole)`.
    - `problemi_lettera(testo, fonti: str, apertura, cfg)`: `fonti` è annuncio + CV.
  - Test: `test_prompt_di_sistema_contiene_il_cv`, `test_numero_preso_dal_cv_passa`,
    `test_lettera_vede_il_cv_e_accetta_i_suoi_numeri`.
  - Verifica: `pytest -v` verde (tutta la suite).
  - Fatto: il CV sta nel messaggio di sistema, quindi resta in cache. `scrivi_seconda_parte` riceve `fonti`
    (annuncio + CV) al posto del solo testo dell'annuncio. Suite: 164 test verdi.

## Esito

Da scrivere a piano finito.

- **Cosa è venuto fuori:** …
- **Cosa è cambiato rispetto al piano:** …
- **Cosa resta:** …

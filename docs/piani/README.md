# Piani

Un file per piano: `piano-NN.md` (es. `piano-01.md`). Il flusso è quello descritto in `CLAUDE.md`:
brainstorming → piano approvato → esecuzione, un task alla volta, un commit per task.

## Indice

| # | Piano | Stato |
|---|-------|-------|
| 01 | [Scraping schedulato alle 18](piano-01.md) | approvato |
| 02 | [Agente LangGraph ed estrazione dall'annuncio](piano-02.md) | in corso |
| 03 | [Filtri dopo l'estrazione e scoring dell'annuncio](piano-03.md) | in corso |
| 05 | [Cover letter](piano-05.md) | in corso |
| 06 | [Pagina Notion, coda e grafo fisso](piano-06.md) | in corso |
| 07 | [Pulizia di agente/ e scraping/](piano-07.md) | concluso |
| 08 | [UI web per seguire l'agente](piano-08.md) | in corso |

Stati: `bozza` · `approvato` · `in corso` · `concluso`.

---

## Come si scrive un piano

1. **Goal** — una riga: cosa c'è a piano finito.
2. **Descrizione** — come funziona, passo per passo, e cosa resta fuori dal piano. Se serve, la struttura dei file.
3. **Scelte** — tutte le decisioni prese nel brainstorming, in un solo elenco "scelta — perché". Sotto: le nuove
   dipendenze (con il motivo) e i rischi noti.
4. **Esperimento** — solo se il piano valuta o confronta qualcosa; altrimenti "Non previsto".
5. **Task** — piccoli, uno per commit. Ognuno ha una descrizione breve (cosa fa e perché), i file, la verifica e, se
   servono, le interfacce e i nomi dei test. In testa ai task, i casi delicati da controllare in revisione, con il
   task che li testa.
6. **Esito** — si scrive a piano finito.

## Modello

Copia il blocco qui sotto in un nuovo file e compila le sezioni.

````markdown
# Piano NN — <titolo>

**Stato:** bozza

**Passo della pipeline:** <es. 1 — Scraping>

## Goal

<Una riga.>

## Descrizione

<Cosa fa e come funziona, passo per passo.>

**Fuori da questo piano:** …

### Struttura dei file

```
<file e cartelle, con una riga su cosa fa ciascuno>
```

## Scelte

- **<scelta>** — <perché>
- **<scelta>** — <perché>

Dipendenze: <nuove dipendenze e perché>.

Rischi noti:

- …

## Esperimento

<Solo se il piano valuta o confronta qualcosa, altrimenti "Non previsto".>

- **Problema:** …
- **Ipotesi:** …
- **Componente modificata:** …
- **Baseline:** …
- **Metriche:** …
- **Variabili tenute fisse:** …

## Task

Ogni task è un commit (`piano N, task M: <breve descrizione>`) e si fa solo dopo il via dell'utente.

Casi delicati da controllare in revisione: <caso> (task M); …

- [ ] **Task 0 — brainstorming e piano**
  - Descrizione: scelte e piano messi per iscritto e approvati prima di scrivere codice.
  - File: `docs/piani/piano-NN.md`, `docs/piani/README.md` (indice).
  - Verifica: piano approvato dall'utente.

- [ ] **Task 1 — <titolo>**
  - Descrizione: <cosa fa e perché, in 2–3 righe>.
  - File: …
  - Interfacce: <firme che gli altri task usano, se servono>
  - Test: <nomi dei test, con i valori attesi quando contano>
  - Verifica: <comando da eseguire e risultato atteso, oppure controllo a mano descritto passo per passo>

## Esito

Da scrivere a piano finito.

- **Cosa è venuto fuori:** … (risultati misurati, separati da ipotesi e interpretazioni)
- **Cosa è cambiato rispetto al piano:** … (task aggiunti, scelte riviste, e perché)
- **Cosa resta:** …
````

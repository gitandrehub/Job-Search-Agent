# Piani

Un file per piano: `piano-NN-<nome>.md` (es. `piano-01-scheduler.md`). Il flusso è quello descritto in `CLAUDE.md`:
brainstorming → piano approvato → esecuzione, un task alla volta, un commit per task.

## Indice

| # | Piano | Stato |
|---|-------|-------|
| — | — | — |

Stati: `bozza` · `approvato` · `in corso` · `concluso`.

---

## Modello

Copia il blocco qui sotto in un nuovo file e compila le sezioni.

````markdown
# Piano NN — <titolo>

**Stato:** bozza
**Passo della pipeline:** <es. 1 — Scraping>

## Obiettivo

Cosa deve funzionare a piano finito, in due o tre righe.

## Brainstorming

Scelte fatte dall'utente, ognuna con il perché e le alternative scartate.

| Scelta | Perché | Alternative scartate |
|--------|--------|----------------------|
| … | … | … |

Nuove dipendenze (con motivazione): …

## Esperimento (solo se il piano valuta o confronta qualcosa)

- **Problema:** …
- **Ipotesi:** …
- **Componente modificata:** …
- **Baseline:** …
- **Metriche:** …
- **Variabili tenute fisse:** …

## Task

Ogni task è piccolo, ha una verifica e corrisponde a un commit
(`piano N, task M: <breve descrizione>`).

- [ ] **Task 0 — brainstorming e piano**
  - Verifica: piano approvato dall'utente.
- [ ] **Task 1 — <titolo>**
  - Cosa: …
  - File: …
  - Verifica: <test da eseguire, oppure controllo a mano descritto passo per passo>
- [ ] **Task 2 — <titolo>**
  - Cosa: …
  - File: …
  - Verifica: …

## Esito

Da scrivere a piano finito.

- **Cosa è venuto fuori:** … (risultati misurati, separati da ipotesi e interpretazioni)
- **Cosa è cambiato rispetto al piano:** … (task aggiunti, scelte riviste, e perché)
- **Cosa resta:** …
````

# Piani

Ogni piano ha il suo file, `piano-NN.md` (per esempio `piano-01.md`). Il lavoro segue il flusso di `CLAUDE.md`:
prima il brainstorming, poi il piano, che va approvato, infine l'esecuzione, un task alla volta e un commit per task.

## Come si scrive un piano

Un piano ha sei sezioni:

1. **Goal**: una riga che dice cosa c'è a piano finito.
2. **Descrizione**: come funziona, passo per passo, e cosa resta fuori. Se serve, anche la struttura dei file.
3. **Scelte**: le decisioni prese nel brainstorming, in un solo elenco, ognuna con il suo perché. Sotto vanno le
   nuove dipendenze, con il motivo, e i rischi noti.
4. **Esperimento**: c'è solo se il piano valuta o confronta qualcosa. Altrimenti si scrive "Non previsto".
5. **Task**: piccoli, uno per commit. Ogni task ha una breve descrizione (cosa fa e perché), i file e la verifica;
   quando servono, anche le interfacce e i nomi dei test. Prima dei task si elencano i casi delicati da controllare
   in revisione, ciascuno con il task che lo testa.
6. **Esito**: si scrive quando il piano è finito.

## Modello

Per un piano nuovo si copia il blocco qui sotto in un file nuovo e si compilano le sezioni.

````markdown
# Piano NN: <titolo>

**Stato:** bozza

**Passo della pipeline:** <es. 1, Scraping>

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

- **<scelta>**: <perché>
- **<scelta>**: <perché>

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

- [ ] **Task 0: brainstorming e piano**
  - Descrizione: scelte e piano messi per iscritto e approvati prima di scrivere codice.
  - File: `docs/piani/piano-NN.md`, `docs/piani/README.md` (indice).
  - Verifica: piano approvato dall'utente.

- [ ] **Task 1: <titolo>**
  - Descrizione: <cosa fa e perché, in 2 o 3 righe>.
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

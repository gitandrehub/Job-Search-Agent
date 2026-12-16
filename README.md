# job_search

Cerca annunci AI su LinkedIn, Indeed e Glassdoor (JobSpy), li valuta rispetto al CV con DeepSeek V4 Flash
(via API DeepSeek) e salva quelli valutati in un database Notion, con lo score.

## Struttura

```
job_search/
├── scheduler.py             # il programma da lasciare acceso: scraping ogni giorno all'orario in config, poi il grafo
├── coda.py                  # coda SQLite tra scraping e agente
├── requirements.txt
├── scraping/                # passo 1
│   ├── daily_run.py         # la ricerca del giorno: siti, duplicati, pre-filtro, annunci nuovi in coda
│   ├── linkedin.py          # ricerca su LinkedIn (JobSpy) e download delle descrizioni
│   ├── indeed_glassdoor.py  # ricerca su Indeed e Glassdoor (JobSpy)
│   ├── pre_filters.py       # filtri prima dell'LLM
│   └── job_posting.py       # l'annuncio e la chiave per riconoscerlo su siti diversi
├── agente/                  # passi dal 2 al 6
│   ├── graph.py             # il grafo: estrai, valuta, lettera, notion
│   ├── nodes.py             # i quattro nodi del grafo
│   ├── workers.py           # i lavoratori che prendono gli annunci dalla coda
│   ├── schema.py            # modelli Pydantic: estrazione, valutazione, stato del grafo
│   ├── rules.py             # regole fisse dopo l'estrazione e bonus allo score
│   ├── cover_letter.py      # prompt, esempi e controlli della cover letter
│   ├── cv_loader.py         # CV completo per il modello, senza contatti e link
│   ├── llm.py               # modello DeepSeek e LangSmith
│   └── notion.py            # client Notion e contenuto della pagina
├── web-app/                 # UI locale in sola lettura
│   ├── server.py
│   ├── dati.py
│   └── static/              # index.html, app.js, style.css
└── docs/piani/              # un piano per ogni passo, con scelte, task ed esito
```

## Come funziona

Ogni giorno alle 18 (orario in `config.yaml`) parte una ricerca. Ogni annuncio passa per questi passi:

1. **Scraping** JobSpy cerca gli annunci delle ultime 24 ore su LinkedIn, Indeed e Glassdoor. Quelli già visti
   si saltano.
2. **Filtri pre-llm** Regole fisse sul titolo tolgono le posizioni che non fanno per il candidato
   (senior, lead, principal, head, director, stage, tirocinio…), insieme agli annunci fuori dalle zone accettate.
3. **Valutazione con l'LLM** Il modello legge l'annuncio insieme al CV e agli interessi di carriera del candidato e
   scrive:
   - **perché** l'annuncio è valido;
   - **cosa manca** per un buon match;
   - uno **score** da 0 a 100.
4. **Cover letter** Solo se lo score supera la soglia (settabile in `config.yaml`), il modello scrive anche la cover
   letter, nella lingua dell'annuncio.
5. **Notion** Ogni annuncio valutato finisce come riga in un database Notion, con score, perché e cosa manca. Se
   c'è la cover letter, va nel corpo della pagina.

## UI

Una pagina locale, in sola lettura, per vedere cosa fa l'agente: annunci in lavorazione, in attesa, finiti (con lo
score), scartati (con il motivo; quelli tolti dai filtri prima dell'LLM hanno il tag "filtro pre-LLM") ed errori.
Cliccando un annuncio si apre a destra il dettaglio, con i campi della pagina Notion e la cover letter.
Legge `dati/coda.db` e `dati/scartati/<giorno>.json` e si aggiorna da sola.

Insieme allo scheduler, in un solo comando (apre il browser):

```
python scheduler.py --app          # scheduler acceso + UI
python scheduler.py --app --ora    # una ricerca subito + UI; la UI si chiude quando il programma esce
```

Da sola, mentre lo scheduler gira in un altro terminale:

```
python web-app/server.py           # poi apri http://127.0.0.1:8765
```

Porta e intervallo di aggiornamento sono in `config.yaml`, sezione `web_app`. Il server ascolta solo su
`127.0.0.1`.

# job_search

Cerca annunci AI su LinkedIn, Indeed e Glassdoor (JobSpy), li valuta rispetto al CV con DeepSeek V4 Flash
(via API DeepSeek) e salva quelli validi nel database Notion **Ai / Job / Job**, ordinati per score.

## Struttura




## Come funziona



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

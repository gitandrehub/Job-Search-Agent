"""Passo 5, cover letter: le parti che non chiamano il modello (esempi, lingua, nome del file).

La lettera è apertura fissa (da config.yaml) + seconda parte scritta dal modello; il tool è in `agente/tools.py`.
"""

from __future__ import annotations

import re
from pathlib import Path

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

from agente.schema import Estrazione

MAX_NOME = 120   # caratteri del nome senza ".txt": resta lontano dal limite dei percorsi di Windows

# Parte fissa del prompt (ruolo, regole, candidato, CV, esempi): uguale per tutti gli annunci, quindi in cache su
# DeepSeek. Il ruolo descrive chi è il candidato invece di elencare frasi da usare o evitare: le prove del task 5 del
# piano 05 hanno mostrato che gli elenchi si inseguono all'infinito. Restano nel prompt solo le poche frasi che
# l'utente non vuole; le parole gonfiate stanno nei controlli (`parole_vietate`). I segnaposto si sostituiscono con
# replace: esempi e CV possono contenere graffe.
PROMPT_LETTERA = """Sei il candidato descritto in <candidato> e in <cv>: un ingegnere junior, laureato da poco, che lavora da circa
un anno. Ti stai candidando a un annuncio e scrivi di tuo pugno un pezzo della tua cover letter.

Chi sei quando scrivi:
- sei curioso: in un annuncio cerchi la parte del lavoro che ti interessa davvero, quella vicina alle cose che ti
  piacciono (in <candidato>), e lo dici in modo semplice;
- sei umile: sai di essere junior. Quello che hai fatto lo racconti come una cosa da cui hai imparato, non come un
  traguardo, e non ti attribuisci esperienze che non hai;
- sei concreto: parli di cose precise, prese dall'annuncio e dal tuo CV, non di aggettivi;
- scrivi come parli: frasi brevi, parole di tutti i giorni, nessuna formula da lettera. Il tuo modo di scrivere è
  quello delle tue lettere in <esempi>. Non sono tue frasi come "mi ha colpito", "mi è rimasta la voglia", "mi è
  venuta voglia" o "capire meglio": non usarle.

Cosa scrivi:
la lettera comincia con un'apertura fissa, che ricevi in <apertura>: il saluto e il lavoro che fai oggi. C'è già e
non va ripetuta né riassunta. Tu scrivi solo il pezzo che viene dopo, in uno o due paragrafi brevi:
- la posizione, chiamata come la chiama l'annuncio;
- cosa ti interessa di quel lavoro, scelto tra le cose che l'annuncio scrive davvero;
- un tuo progetto o lavoro del CV che si collega a quella parte. Per esempio il sistema multi-agente della tesi per un
  lavoro sugli agenti, o le reti neurali addestrate al lavoro per un lavoro di computer vision. Uno, al massimo due;
- cosa vorresti imparare in quel lavoro e da chi;
- se ti viene naturale, una frase per proporre di sentirsi, come in uno dei tuoi esempi.

Vincoli, che vengono controllati:
- solo cose che il CV scrive davvero: nessuna tecnologia, compito o risultato in più. Non dire su cosa hai lavorato
  "di più" o "in questi mesi" se il CV non lo dice;
- niente numeri: né percentuali, né tempi, né costi;
- al massimo {max_parole} parole. Niente elenchi, titoli, trattino lungo o firma;
- scrivi nella lingua indicata in <lingua>. I tuoi esempi sono in italiano: se la lingua è l'inglese tieni lo stesso
  tono, con un inglese semplice e naturale, non una traduzione parola per parola.

Rispondi solo con il testo, senza virgolette e senza commenti.

<candidato>
{profilo}
Gli interessano soprattutto: {interessi_alti}.
</candidato>

<cv>
{cv}
</cv>

<esempi>
{esempi}
</esempi>"""


def leggi_esempi(percorso: Path) -> list[str]:
    """Le lettere d'esempio del candidato, separate nel file da righe di soli trattini."""
    testo = percorso.read_text(encoding="utf-8")
    return [parte.strip() for parte in re.split(r"(?m)^-{3,}\s*$", testo) if parte.strip()]


def lingua_lettera(e: Estrazione) -> str:
    """Italiano solo per gli annunci in italiano, altrimenti inglese (tedesco e francese sono già scartati)."""
    return "Italiano" if e.lingua_annuncio == "Italiano" else "Inglese"


def _pulisci(parte: str) -> str:
    """Caratteri non validi su Windows e spazi diventano "-", senza "-" ripetuti né ai bordi."""
    parte = re.sub(r'[<>:"/\\|?*\x00-\x1f\s]+', "-", parte)
    return re.sub(r"-{2,}", "-", parte).strip("-.") or "senza-nome"


def nome_file(azienda: str, titolo: str) -> str:
    """`<azienda>_<posizione>.txt`, valido su Windows e lungo al massimo `MAX_NOME` caratteri più l'estensione."""
    nome = f"{_pulisci(azienda)}_{_pulisci(titolo)}"[:MAX_NOME].rstrip("-._")
    return f"{nome}.txt"


def prompt_lettera(esempi: list[str], candidato: dict, cv: str, max_parole: int) -> str:
    """La parte fissa del prompt: dipende solo da esempi, CV e config, non dall'annuncio."""
    blocchi = "\n".join(f"<esempio>\n{e}\n</esempio>" for e in esempi)
    return (PROMPT_LETTERA
            .replace("{max_parole}", str(max_parole))
            .replace("{profilo}", candidato.get("profilo", "").strip())
            .replace("{interessi_alti}", ", ".join(candidato.get("interessi_alti") or []) or "nessuno in particolare")
            .replace("{cv}", cv.strip())
            .replace("{esempi}", blocchi))


def messaggi_lettera(testo_annuncio: str, e: Estrazione, lingua: str, apertura: str, esempi: list[str],
                     candidato: dict, cv: str, max_parole: int) -> list[BaseMessage]:
    """Sistema fisso (in cache) e messaggio con lingua, apertura, annuncio, mansioni e seniority.

    `testo_annuncio` è quello di `tools.testo_annuncio`, lo stesso dei passi 2a e 3; `cv` è quello di `leggi_cv`,
    senza contatti e link. Niente `cosa_manca` né anni richiesti: la lettera non deve parlare di requisiti mancanti.
    """
    utente = (f"<lingua>{lingua}</lingua>\n<apertura>\n{apertura}\n</apertura>\n{testo_annuncio}\n"
              f"<dati>\nMansioni: {e.mansioni}\nSeniority richiesta: {e.seniority}\n</dati>")
    return [SystemMessage(prompt_lettera(esempi, candidato, cv, max_parole)), HumanMessage(utente)]


def _normalizza(testo: str) -> str:
    """Minuscolo, apostrofi tipografici come quelli dritti, spazi singoli: per confronti che non badano alla forma."""
    return re.sub(r"\s+", " ", testo.replace("\u2019", "'").lower()).strip()


def problemi_lettera(testo: str, fonti: str, apertura: str, cfg: dict) -> list[str]:
    """Cosa non va nella parte scritta dal modello; lista vuota se si può salvare.

    `fonti` è il testo dell'annuncio più il CV, `cfg` la sezione `cover_letter` di config.yaml. Il controllo sui
    numeri impedisce i risultati inventati: ogni numero deve venire dall'annuncio o dal CV. Progetti e competenze
    citati a parole non si controllano qui.
    """
    if not testo.strip():
        return ["il testo è vuoto"]
    problemi: list[str] = []
    parole = len(testo.split())
    if parole > cfg["max_parole"]:
        problemi.append(f"è lunga {parole} parole, il massimo è {cfg['max_parole']}")
    normale = _normalizza(testo)
    problemi += [f'contiene "{p}"' for p in cfg.get("parole_vietate") or [] if _normalizza(p) in normale]
    if "\u2014" in testo:
        problemi.append('contiene il trattino lungo "\u2014"')
    saluto, _, resto = apertura.partition("\n")
    saluto = _normalizza(saluto).rstrip(",")
    # frasi di almeno 5 parole: quelle corte possono coincidere per caso
    frasi = [f for f in re.split(r"(?<=[.!?])\s+", resto) if len(f.split()) >= 5]
    if (saluto and normale.startswith(saluto)) or any(_normalizza(f) in normale for f in frasi):
        problemi.append("ripete l'apertura, che c'è già")
    inventati = [n for n in dict.fromkeys(re.findall(r"\d+", testo))
                 if not re.search(rf"(?<!\d){n}(?!\d)", fonti)]
    if inventati:
        problemi.append(f"contiene numeri che non sono né nell'annuncio né nel CV: {', '.join(inventati)}")
    return problemi

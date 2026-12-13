"""Modelli Pydantic: cosa si estrae da un annuncio, la valutazione e lo stato del grafo.

Cosa fa: definisce `Estrazione` (passo 2a), `Valutazione` e `Punteggio` (passo 3), `Lettera` (passo 5),
`PaginaNotion` (passo 6) e lo `Stato` che passa da un nodo all'altro; `TIPI_CHECKPOINT` elenca i tipi che il
checkpoint può ricreare.

A cosa serve: la risposta del modello si valida qui, nel codice (es. una RAL minima più alta della massima si
rifiuta). Le `description` dei campi arrivano al modello come regole; l'ordine dei campi conta, perché il modello
prima riporta la frase dell'annuncio (`*_testo`) e poi decide il valore.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from scraping.job_posting import Annuncio


class Estrazione(BaseModel):
    lingua_annuncio: Literal["Italiano", "Inglese", "Tedesco", "Francese", "Altro"] = Field(
        description="Lingua in cui è scritto l'annuncio.")
    mansioni: str = Field(
        description="Cosa farà ogni giorno chi viene assunto, max 20 parole. Ignora la presentazione dell'azienda "
                    "e le parole di marketing ('AI-driven', 'innovazione'): conta il lavoro concreto.")
    pertinenza_ai: Literal["centrale", "parziale", "assente"] = Field(
        description="Decisa dalle mansioni. 'centrale' = il lavoro è costruire, addestrare, valutare o integrare "
                    "modelli AI/ML (LLM, agenti, RAG, machine/deep learning, computer vision, NLP, modelli "
                    "predittivi, MLOps, AI on-device). 'parziale' = parte concreta ma non principale del lavoro (es. "
                    "data engineer che prepara dati per modelli ML, sviluppatore che integra API di LLM, computer "
                    "vision classica senza reti neurali). 'assente' = AI solo citata o assente (sviluppo "
                    "web/cloud/IT generico, data engineering/BI/ETL senza modelli, RPA/low-code, consulenza o "
                    "vendita, governance o adozione dell'AI senza sviluppo).")
    competenze_obbligatorie: list[str] = Field(
        description="Competenze tecniche richieste come requisito (linguaggi, framework, strumenti, ambiti), una "
                    "per elemento, brevi, come le scrive l'annuncio. Lista vuota se non ce ne sono.")
    competenze_gradite: list[str] = Field(
        description="Competenze indicate come preferenziali ('gradita', 'preferibile', 'nice to have', 'a plus'), "
                    "una per elemento. Lista vuota se non ce ne sono.")
    modalita_testo: str = Field(
        description="La frase dell'annuncio su sede/ibrido/remoto, max 10 parole, oppure 'non indicata'.")
    modalita: Literal["In sede", "Ibrido", "Remoto", "Non indicata"] = Field(
        description="'Remoto' solo se l'annuncio dice che si può lavorare da remoto; 'Ibrido' se alterna sede e "
                    "casa.")
    anni_esperienza_testo: str = Field(
        description="La frase sugli anni di esperienza RICHIESTI, max 10 parole, oppure 'non indicati'.")
    anni_esperienza_min: int | None = Field(
        ge=0, le=30,
        description="Il minimo di anni richiesto come requisito ('3-5 anni' -> 3, '4+' -> 4). null se non "
                    "indicato, se è solo preferenziale o se non è un numero ('qualche anno', 'esperienza "
                    "pregressa').")
    seniority: Literal["junior", "mid", "senior", "non indicata"] = Field(
        description="Livello che l'annuncio chiede. 'senior' se lo scrive (senior, lead, manager), se chiede 5+ "
                    "anni o se il ruolo deve guidare o supervisionare altre persone; 'junior' se lo scrive o cerca "
                    "neolaureati.")
    contratto_testo: str = Field(
        description="La frase sul tipo di contratto, max 10 parole, oppure 'non indicato'.")
    tipo_contratto: Literal["non indicato", "indeterminato", "determinato", "apprendistato", "stage",
                            "freelance", "altro"] = Field(
        description="Solo se scritto esplicitamente, altrimenti 'non indicato'. 'stage' o 'apprendistato' solo se "
                    "è l'UNICA forma offerta (se offre stage oppure assunzione, scegli il contratto "
                    "dell'assunzione).")
    ral_testo: str | None = Field(
        description="Retribuzione come scritta nell'annuncio, null se assente.")
    ral_min_annua_eur: int | None = Field(
        gt=0,
        description="Lordo annuo minimo in EUR (CHF circa 1,05 EUR; mensile x13; rimborso spese di stage x12); "
                    "se c'è una cifra sola, uguale al massimo; null se assente.")
    ral_max_annua_eur: int | None = Field(
        gt=0,
        description="Lordo annuo massimo in EUR, stesse regole del minimo; null se assente.")
    benefit: str = Field(
        description="Benefit citati separati da virgola, max 12 parole, oppure 'non indicati'.")

    @model_validator(mode="after")
    def _ral_in_ordine(self) -> Estrazione:
        if (self.ral_min_annua_eur is not None and self.ral_max_annua_eur is not None
                and self.ral_min_annua_eur > self.ral_max_annua_eur):
            raise ValueError("ral_min_annua_eur è più alta di ral_max_annua_eur")
        return self


class Valutazione(BaseModel):
    perche: str = Field(
        description="Max 25 parole: i punti concreti del CV che corrispondono alle mansioni e quanto il ruolo è "
                    "vicino agli interessi del candidato.")
    cosa_manca: str = Field(
        description="Max 20 parole: i requisiti obbligatori dell'annuncio che il candidato non ha; 'niente' se non "
                    "manca nulla.")
    score: int = Field(
        ge=0, le=100,
        description="0-100: quanto il candidato è adatto e ha possibilità reali, deciso da perche e cosa_manca. "
                    "90+ match quasi perfetto per un junior; 70-89 buono; 50-69 parziale; <50 poco adatto. "
                    "Penalizza molto se chiede più esperienza di quella del candidato o competenze obbligatorie "
                    "che non ha.")


class Punteggio(BaseModel):
    valutazione: Valutazione
    zona: str
    bonus: int
    score: int


class Lettera(BaseModel):
    testo: str
    lingua: str
    percorso: Path


class PaginaNotion(BaseModel):
    id: str
    url: str
    con_lettera: bool


class Stato(BaseModel):
    annuncio: Annuncio
    estrazione: Estrazione | None = None
    motivo_scarto: str | None = None
    punteggio: Punteggio | None = None
    lettera: Lettera | None = None
    problemi_lettera: list[str] = Field(default_factory=list)
    pagina: PaginaNotion | None = None
    pagina_gia_presente: str | None = None


TIPI_CHECKPOINT = [("agente.schema", nome) for nome in
                   ("Estrazione", "Valutazione", "Punteggio", "Lettera", "PaginaNotion", "Stato")] + \
                  [("scraping.job_posting", "Annuncio")]

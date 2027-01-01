Quotazioni immobiliari OMI — cache normalizzata
================================================

Fonte: Agenzia delle Entrate – OMI
Licenza: Creative Commons Attribution 4.0 (CC BY 4.0)
https://creativecommons.org/licenses/by/4.0/

File: omi_valori.csv (periodo in omi_valori.period)
Contenuto: quotazioni di compravendita EUR/m2 (min/max) per comune,
provincia, zona OMI e tipologia, normalizzate alle sole colonne usate
dallo stimatore killer-aste. Elaborazione dei dati ufficiali scaricati
dal servizio pubblico "Download quotazioni OMI":
https://fornituredatiomi.agenziaentrate.gov.it/dati-omi-fe/QI

Rigenerazione (ultimo semestre nazionale disponibile):
    python -m scripts.import_omi --official-latest

Le quotazioni OMI sono indicazioni di larga massima e non sostituiscono
una perizia puntuale.

Centroidi comuni/province — cache per geocodifica offline
===========================================================

Fonte: ISTAT, confini amministrativi (vintage 1 gennaio 2026),
ridistribuiti in GeoJSON da github.com/guglielmo/geojson-italy.
Licenza: Creative Commons Attribution 4.0 (CC BY 4.0), dati derivati
da ISTAT — citare «ISTAT».
https://creativecommons.org/licenses/by/4.0/

File:
- centroidi_comuni.csv   (7.896 comuni: nome, sigla provincia, lat, lon)
- centroidi_province.csv (110 province/città metropolitane: nome, sigla,
  lat, lon)

Contenuto: centroide geometrico (media pesata sull'area) del poligono
del comune/provincia, calcolato una tantum dai confini ISTAT.
È una posizione APPROSSIMATIVA dichiarata (coordinate_precision
"municipality"/"province" in API, pin distinto in mappa): non è
l'indirizzo dell'immobile e non sostituisce le coordinate esatte
quando la fonte le fornisce.

Rigenerazione (scarica i confini e ricalcola i centroidi):
    python -m scripts.import_centroidi --download

A runtime nessuna chiamata esterna: l'API legge solo queste cache
(app/core/geocoding.py). Copertura solo Italia: le aste estere
(es. Spagna BOE) restano senza posizione finché non esiste un
dataset analogo per quel paese.

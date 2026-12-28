"""
Dry-run fixtures for specialist sources: one synthetic Fallco listing page and
one synthetic detail page, modelled on the label/value layout fallcoaste.it
publishes (labels verified from indexed pages, 2026-12-27).  The lot itself
is invented.  Used instead of network calls in dry_run mode and by the tests;
never fetched from the real site.
"""
from __future__ import annotations

LISTING_HTML = """<html><body>
<h1>Vendite immobiliari</h1>
<a href="/vendita/appartamento-via-esempio-10-modena-9990001.html">Appartamento Modena</a>
<a href="/vendita/appartamento-via-esempio-10-modena-9990001.html">stesso lotto, link duplicato</a>
<a href="/vendita/box-via-esempio-12-modena-9990002.html">Box Modena</a>
<a href="/informazioni/condizioni-partecipazione-fallcoaste.html">Condizioni</a>
<a href="/admin/login.html">Admin</a>
</body></html>"""

DETAIL_HTML = """<html><body>
<h1>Appartamento in Via Esempio n. 10, Modena (MO) - Lotto unico</h1>
<table>
  <tr><th>Codice vendita</th><td>9990001</td></tr>
  <tr><th>ID Lotto</th><td>8880001</td></tr>
  <tr><th>Codice lotto</th><td>LOTTO UNICO</td></tr>
  <tr><th>Genere</th><td>IMMOBILI</td></tr>
  <tr><th>Categoria</th><td>IMMOBILE RESIDENZIALE</td></tr>
  <tr><th>Tribunale</th><td>Tribunale di Modena</td></tr>
  <tr><th>Procedura n.</th><td>244/2024</td></tr>
  <tr><th>Prezzo base</th><td>€ 76.500,00</td></tr>
  <tr><th>Offerta minima</th><td>€ 57.375,00</td></tr>
  <tr><th>Rialzo minimo</th><td>€ 1.000,00</td></tr>
  <tr><th>Valore di stima</th><td>€ 102.000,00</td></tr>
  <tr><th>Mq</th><td>70,06</td></tr>
  <tr><th>Indirizzo</th><td>Via Esempio, 10, 41100 Modena MO, Italia</td></tr>
  <tr><th>Data vendita</th><td>17/02/2027 10:09</td></tr>
  <tr><th>Termine presentazione offerte</th><td>16/02/2027 23:59</td></tr>
  <tr><th>Data pubblicazione</th><td>22/01/2027 17:29</td></tr>
  <tr><th>Modalità vendita</th><td>Asincrona telematica</td></tr>
  <tr><th>Stato asta</th><td>In corso</td></tr>
</table>
</body></html>"""

DETAIL_URL = "https://www.fallcoaste.it/vendita/appartamento-via-esempio-10-modena-9990001.html"
LISTING_URL = "https://www.fallcoaste.it/ricerca-immobili-esempio.html"

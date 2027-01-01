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

# ── BOE (Spain) synthetic fixtures, modelled on the public detail sheet
# labels verified from indexed pages 2027-01-01. Lot invented.
BOE_LISTING_HTML = """<html><body>
<a href="/detalleSubasta.php?idSub=SUB-JA-2027-999001&idBus=xyz">Vivienda Alicante</a>
<a href="/detalleSubasta.php?idSub=SUB-JA-2027-999001&ver=1">duplicato</a>
<a href="/detalleSubasta.php?idSub=SUB-JA-2027-999002&idLote=2">Lote 2</a>
<a href="/ayuda.php">Ayuda</a>
</body></html>"""
BOE_LISTING_URL = "https://subastas.boe.es/subastas_busqueda.php?accion=buscar"
BOE_DETAIL_URL = "https://subastas.boe.es/detalleSubasta.php?idSub=SUB-JA-2027-999001"
BOE_DETAIL_HTML = """<html><body>
<h2>Subasta SUB-JA-2027-999001</h2>
<table>
<tr><td>Identificador</td><td>SUB-JA-2027-999001</td></tr>
<tr><td>Tipo de subasta</td><td>JUDICIAL EN VÍA DE APREMIO</td></tr>
<tr><td>Fecha de inicio</td><td>10-02-2027 18:00:00 CET</td></tr>
<tr><td>Fecha de conclusión</td><td>02-03-2027 18:00:00 CET</td></tr>
<tr><td>Cantidad reclamada</td><td>80.000,00 €</td></tr>
<tr><td>Anuncio BOE</td><td>BOE-B-2027-9999</td></tr>
<tr><td>Valor subasta</td><td>120.000,00 €</td></tr>
<tr><td>Tasación</td><td>150.000,00 €</td></tr>
<tr><td>Puja mínima</td><td>Sin puja mínima</td></tr>
<tr><td>Tramos entre pujas</td><td>1.000,00 €</td></tr>
<tr><td>Importe del depósito</td><td>6.000,00 €</td></tr>
</table>
<h4>Bien 1 - Inmueble (Vivienda)</h4>
<table>
<tr><td>Descripción</td><td>Vivienda con superficie construida de 85,50 m2</td></tr>
<tr><td>Dirección</td><td>Calle Ejemplo 10</td></tr>
<tr><td>Código Postal</td><td>03001</td></tr>
<tr><td>Localidad</td><td>ALICANTE</td></tr>
<tr><td>Provincia</td><td>Alicante/Alacant</td></tr>
<tr><td>Situación posesoria</td><td>No consta</td></tr>
<tr><td>Cargas</td><td>Se cancelan las posteriores</td></tr>
</table>
</body></html>"""

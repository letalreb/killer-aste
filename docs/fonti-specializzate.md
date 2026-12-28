# Fonti specializzate: Astalegale, Aste Giudiziarie, Gobid, Fallco

Verifica di robots.txt e termini d'uso eseguita il **2026-12-27**, prima di
scrivere qualsiasi adapter. Risultato: **tre portali su quattro vietano la
raccolta automatizzata** e non hanno (e non devono avere) uno scraper in
questo progetto. Il quarto, Fallco, ha un adapter pronto ma disabilitato
finché la pagina di elenco reale non viene verificata dal vivo.

Nota di copertura: le vendite giudiziarie pubblicate da questi portali devono
essere pubblicate anche sul Portale Vendite Pubbliche (PVP), che killer-aste
già ingerisce con ROI e rischio. Quindi il ranking delle "migliori aste" non
perde quei lotti; manca solo la presentazione aggiuntiva di ciascun portale
(foto, documenti, eventuali campi extra).

## Esito per fonte

### Astalegale — ❌ scraping vietato
- `https://www.astalegale.net/robots.txt` risponde `User-agent: *` /
  `Disallow: /`: nessun agente automatizzato è ammesso, su tutto il sito.
- Alternativa lecita: copertura via PVP; per dati extra (es. Astalegale PRO)
  chiedere ad Astalegale.net S.p.A. un feed/API in convenzione. Fino ad
  allora solo link-out manuale alla ricerca del portale.

### Aste Giudiziarie — ❌ scraping vietato dai termini
- robots.txt consente il crawling, ma le *Condizioni generali d'uso*
  (https://www.astegiudiziarie.it/condizioni-generali, art. 4) limitano l'uso
  a fini personali e vietano espressamente la connessione «tramite strumenti
  di automatizzazione (ad esempio programmi, bot, script) per il prelievo
  massivo della documentazione presente nella scheda dettagliata dei beni».
- Alternativa lecita: copertura via PVP (il portale stesso è alimentato dal
  flusso PVP); chiedere ad Aste Giudiziarie Inlinea S.p.A. un feed in licenza.

### Gobid — ❌ scraping vietato dai termini
- Le *Condizioni d'uso* (https://www.gobid.it/01/cundizioni-d-uso) vietano di
  copiare, scaricare, pubblicare o distribuire le informazioni del sito senza
  permesso scritto di Gobid Group; le condizioni generali di vendita vietano
  inoltre di riprodurre il sito o metterlo a disposizione di terzi (anche via
  deep link) senza previa autorizzazione scritta. Anche `robots.txt` ha
  risposto con una challenge Cloudflare 403: l'accesso automatizzato è
  rifiutato tecnicamente.
- Alternativa lecita: richiedere permesso scritto/feed a Gobid Group
  (contatto nelle Condizioni d'uso). I lotti giudiziari Gobid compaiono anche
  su PVP; i lotti non giudiziari (Gobid Real) restano link-out manuale alla
  homepage, senza deep link, finché non arriva il permesso.

### Fallco Aste — ✅ adapter implementato, disabilitato di default
- `https://www.fallcoaste.it/robots.txt`: solo `Disallow: /admin/`.
- Le *Condizioni generali di utilizzo della piattaforma*
  (https://www.fallcoaste.it/informazioni/condizioni-partecipazione-fallcoaste.html)
  regolano la partecipazione alle vendite telematiche e non contengono
  divieti di lettura automatizzata degli annunci pubblici (testo completo
  controllato per clausole robot/automatizzazione/copia il 2026-12-27).
- Adapter: `app/ingestion/specialist/fallco.py`. Legge le pagine di elenco
  configurate, segue i link `/vendita/<slug>-<codice-vendita>.html` dei lotti
  non ancora noti e parsa il dettaglio per etichette (Prezzo base, Offerta
  minima, Procedura n., Data vendita, ID Lotto, Mq, Indirizzo, …). Passa dal
  `PoliteHTTPClient` esistente: User-Agent identificabile, pause casuali,
  tetto giornaliero condiviso, stop immediato su 403/429. I lotti duplicati
  rispetto a PVP (stessa procedura + indirizzo, o procedura + città + prezzo
  base) vengono scartati e conteggiati, non duplicati nel ranking.

## Come abilitare Fallco (verifica dal vivo richiesta)

1. Aprire fallcoaste.it e individuare la pagina di ricerca/elenco immobili
   con i filtri desiderati (es. provincia); verificare che l'HTML contenga
   link `/vendita/...-<id>.html` senza login e senza challenge anti-bot.
2. Aprire una scheda lotto e confrontare le etichette con `_LABELS` in
   `fallco.py`; correggere eventuali alias.
3. In `config/config.yaml` → `specialist_sources.fallco`: inserire l'URL in
   `list_urls`, impostare `max_items_per_run` (default 20) e `enabled: true`.
   Facoltativo: `specialist_sources.provinces` per limitare le province.
4. Prova a secco: `python -m scripts.run_ingestion --source specialist --dry-run`
   (fixture, zero rete). Poi una run reale singola e controllo dei log
   `specialist.source_done` (fetched / duplicates_of_pvp / errors) e delle
   schede in dashboard (filtro origine "Solo tribunali" include Fallco).
5. Solo dopo: aggiungere `specialist` alla run schedulata (o usare `--source all`).

## Gate di compliance nel codice

`app/ingestion/specialist/compliance.py` contiene l'esito della verifica per
fonte. Se una fonte bloccata viene abilitata in config, la run la rifiuta e
logga l'evidenza (`specialist.source_refused`): non esiste un percorso di
codice che la scarichi. Per sbloccare una fonte serve un permesso scritto del
portale o un cambio dei termini/robots, da registrare qui con data.

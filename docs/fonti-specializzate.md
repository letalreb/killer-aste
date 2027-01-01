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

### Fallco Aste — ✅ adapter implementato e abilitato (2026-12-28)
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

## Fallco: verifica dal vivo e attivazione (2026-12-28)

Verifica eseguita con poche richieste educate (User-Agent identificabile):

- La ricerca nazionale immobili è
  `https://www.fallcoaste.it/ricerca.html?filter=macro|527` (3.275 lotti
  al momento della verifica). Il filtro `tribunale|<id>` funziona con un
  singolo id (le liste separate da virgola restituiscono zero risultati),
  quindi la config contiene un URL per tribunale: 23 corti che coprono le
  province configurate (MI, MB, SV, SS inclusa Tempio Pausania per
  Olbia/Gallura, BZ, TN, AO, BO, MO, PR, RE, FI, PD, VR, VI, BS, BG, VA,
  CO, LC, RM, TO). Ogni pagina elenca i 15 lotti più recenti.
- I link dettaglio sono `/vendita/<slug>-<id>.html` su www e
  `/avviso-vendita/<slug>-<id>.html` sui sottodomini degli istituti
  (es. astebook.fallcoaste.it): l'adapter riconosce entrambi.
- Una scheda reale (Settala MI, Tribunale di Milano) è stata parsata
  correttamente: prezzo base, offerta minima, procedura, date, provincia.
- Config attiva: `enabled: true`, `max_items_per_run: 50` (peggiore caso
  23 elenchi + 50 dettagli = 73 richieste, dentro il tetto giornaliero
  safe di 200 condiviso con PVP/enti pubblici).

Limite noto: viene letta solo la prima pagina (15 lotti più recenti) per
tribunale; con run giornaliera i lotti nuovi vengono intercettati, ma un
arretrato storico non viene recuperato.

La run schedulata GitHub Actions lancia di default `pvp` poi `public`:
`specialist` rientra in `--source all`, ma il workflow schedulato non lo
usa ancora. Per includerlo nella schedulata serve modificare
`.github/workflows/ingestion.yml` (decisione separata).

## Gate di compliance nel codice

`app/ingestion/specialist/compliance.py` contiene l'esito della verifica per
fonte. Se una fonte bloccata viene abilitata in config, la run la rifiuta e
logga l'evidenza (`specialist.source_refused`): non esiste un percorso di
codice che la scarichi. Per sbloccare una fonte serve un permesso scritto del
portale o un cambio dei termini/robots, da registrare qui con data.

## Fonti estere (verifica 2027-01-01)

- **Spagna — Portal de Subastas BOE** (subastas.boe.es): condizioni di
  riuso dell'Agencia Estatal BOE (aviso legal, licenza tipo 27/06/2024)
  consentono riuso anche commerciale con estrazione e servizi a valore
  aggiunto, citando «Basado en datos de la Agencia Estatal Boletín
  Oficial del Estado» con link a boe.es. robots.txt del portale è
  `Disallow: /`: ingestione quindi piccola e cortese (10 province,
  max 20 schede/run, cap giornaliero condiviso, stop 403/429), solo
  metadati scheda + link ufficiale. Mai documenti del Registro de la
  Propiedad (incorporazione in database vietata), mai dati personali.
  Adapter `app/ingestion/specialist/boe.py`, attivo in config, rientra
  in `--source specialist`/`all` e nel refresh. URL di ricerca provincia
  da verificare alla prima run live: se i parametri cambiano, la run
  logga errori per lista senza bloccare le altre fonti.
- **Croazia — FINA e-Dražba**: termini d'uso FINA (fina.hr/eng/info/
  terms-of-use) limitano i contenuti a uso privato/non commerciale e
  vietano copia/distribuzione senza approvazione scritta. **Bloccata**:
  nessun adapter, gate di compliance la rifiuta se abilitata. Serve
  approvazione scritta/feed FINA per il registro pubblico ponip.fina.hr.

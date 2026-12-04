# Territory Designer

App per disegnare i territori di predicazione, con un archivio di dati ISTAT per stimare le famiglie presenti.

## Dati ISTAT per regione e comune (`dati/`)

I dati vengono preparati in automatico dall'automazione **Aggiorna dati ISTAT** (scheda *Actions*), che scarica le
*Basi territoriali 2021* dell'ISTAT, tiene solo le sezioni di censimento abitate e le divide per regione e comune.

| File | Contenuto |
|---|---|
| `dati/regioni.json` | Elenco delle regioni con cartella, numero di comuni e famiglie |
| `dati/Rxx/indice.json` | Comuni della regione: codice (`c`), nome (`n`), provincia (`p`), riquadro lon/lat (`b`), famiglie (`f`), sezioni (`s`) |
| `dati/Rxx/<codice>.json` | Sezioni di censimento abitate del comune |

L'app li legge da `https://raw.githubusercontent.com/mirc94/Territory_Designer/main/dati/...` e scarica solo la regione
e i comuni scelti.

### Formato del file di un comune

```json
{"v":1,"pro_com":"012014","nome":"Brinzio","prov":"VA","reg":3,"bbox":[lon_min,lat_min,lon_max,lat_max],
 "tot":{"pop":0,"fam":0,"abi":0,"edi":0},
 "campi":["sez","pop","fam","abi","edi","anelli"],
 "sez":[[1, 54, 27, 56, 33, [[x0,y0,dx1,dy1,...], ...]]]}
```

- `sez`: numero della sezione; `pop` residenti, `fam` famiglie, `abi` abitazioni, `edi` edifici (censimento 2021).
- `anelli`: confini della sezione. Ogni anello è una lista di interi: il primo punto (lon, lat × 100000), poi le
  differenze dal punto precedente. Gli anelli interni (buchi) vanno letti con la regola pari/dispari.

### Aggiornare i dati

*Actions* → **Aggiorna dati ISTAT** → *Run workflow*. Nel campo regioni si può indicare solo alcune regioni
(es. `3` per la Lombardia); vuoto = tutte.

Fonte: ISTAT, Basi territoriali e variabili censuarie 2021, licenza CC BY 4.0.

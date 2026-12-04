"""Prepara i dati ISTAT (Basi territoriali 2021) per Territory Designer.

Per ogni regione legge lo shapefile delle sezioni di censimento 2021, tiene solo le
sezioni abitate (famiglie o abitazioni > 0), semplifica i confini, li converte in
coordinate geografiche (WGS84, lon/lat) e scrive un file JSON per ogni comune.

Uso:  python tools/prepara_dati.py --sorgenti tmp --uscita dati [--regioni 3,12]
"""
import argparse, csv, io, json, os, glob, unicodedata
import shapefile                      # pyshp
from pyproj import Transformer
from shapely.geometry import Polygon
from shapely.validation import make_valid

REGIONI = {1: 'Piemonte', 2: "Valle d'Aosta/Vallée d'Aoste", 3: 'Lombardia', 4: 'Trentino-Alto Adige/Südtirol',
           5: 'Veneto', 6: 'Friuli-Venezia Giulia', 7: 'Liguria', 8: 'Emilia-Romagna', 9: 'Toscana', 10: 'Umbria',
           11: 'Marche', 12: 'Lazio', 13: 'Abruzzo', 14: 'Molise', 15: 'Campania', 16: 'Puglia', 17: 'Basilicata',
           18: 'Calabria', 19: 'Sicilia', 20: 'Sardegna'}
FONTE = 'ISTAT, Basi territoriali e variabili censuarie 2021 (CC BY 4.0)'
TOLL = 1.5          # semplificazione dei confini, in metri
Q = 100000          # coordinate salvate come interi: 1e-5 gradi (circa 1 m)
utm2ll = Transformer.from_crs(32632, 4326, always_xy=True)


def leggi_dbf(percorso):
    for enc in ('utf-8', 'latin-1'):
        try:
            r = shapefile.Reader(dbf=open(percorso, 'rb'), encoding=enc)
            campi = [x[0] for x in r.fields[1:]]
            return [dict(zip(campi, rec)) for rec in r.records()]
        except UnicodeDecodeError:
            continue
    return []


def leggi_nomi(sorgenti):
    """Nomi dei comuni: codice PRO_COM -> (nome, sigla della provincia)."""
    nomi, sigle = {}, {}
    prv = glob.glob(os.path.join(sorgenti, 'limiti', '**', 'ProvCM*.dbf'), recursive=True)
    com = glob.glob(os.path.join(sorgenti, 'limiti', '**', 'Com*.dbf'), recursive=True)
    if prv:
        for d in leggi_dbf(prv[0]):
            sigle[int(d['COD_UTS'])] = d.get('SIGLA', '') or ''
    if com:
        for d in leggi_dbf(com[0]):
            nomi[int(d['PRO_COM'])] = (d['COMUNE'], sigle.get(int(d['COD_UTS']), ''))
    el = os.path.join(sorgenti, 'elenco_comuni.csv')
    if os.path.exists(el):
        raw = open(el, 'rb').read()
        try:
            txt = raw.decode('utf-8')
        except UnicodeDecodeError:
            txt = raw.decode('latin-1')
        rows = list(csv.reader(io.StringIO(txt.lstrip('﻿')), delimiter=';'))
        h = [c.strip().lower() for c in rows[0]]
        ic = next((i for i, c in enumerate(h) if 'codice comune formato numerico' in c), None)
        inn = next((i for i, c in enumerate(h) if c.startswith('denominazione in italiano')), None)
        isg = next((i for i, c in enumerate(h) if 'sigla automobilistica' in c), None)
        if ic is not None and inn is not None:
            for row in rows[1:]:
                try:
                    k = int(row[ic])
                except (ValueError, IndexError):
                    continue
                nomi.setdefault(k, (row[inn], row[isg] if isg is not None else ''))
    return nomi


def anelli(geom):
    """Anelli esterni e interni di un poligono o multipoligono shapely."""
    if geom.is_empty:
        return []
    if geom.geom_type == 'Polygon':
        polys = [geom]
    else:
        polys = [g for g in getattr(geom, 'geoms', []) if g.geom_type == 'Polygon']
    out = []
    for p in polys:
        out.append(list(p.exterior.coords))
        out += [list(i.coords) for i in p.interiors]
    return out


def codifica(ring):
    """Anello -> lista piatta di interi con differenze: [x0, y0, dx1, dy1, ...] (gradi * 1e5)."""
    pts = []
    for x, y in ring:
        lon, lat = utm2ll.transform(x, y)
        p = (round(lon * Q), round(lat * Q))
        if not pts or p != pts[-1]:
            pts.append(p)
    if len(pts) < 4:
        return None
    flat = [pts[0][0], pts[0][1]]
    for a, b in zip(pts, pts[1:]):
        flat += [b[0] - a[0], b[1] - a[1]]
    return flat


def bbox_ll(rings_utm):
    xs = [x for r in rings_utm for x, _ in r]
    ys = [y for r in rings_utm for _, y in r]
    a = utm2ll.transform(min(xs), min(ys))
    b = utm2ll.transform(max(xs), max(ys))
    return [round(a[0], 5), round(a[1], 5), round(b[0], 5), round(b[1], 5)]


def geometria(shape):
    pts, parts = shape.points, list(shape.parts) + [len(shape.points)]
    geom = None
    for i in range(len(parts) - 1):
        ring = pts[parts[i]:parts[i + 1]]
        if len(ring) < 4:
            continue
        pg = Polygon(ring)
        if not pg.is_valid:
            pg = make_valid(pg)
        geom = pg if geom is None else geom.symmetric_difference(pg)
    if geom is None:
        return None
    if not geom.is_valid:
        geom = make_valid(geom)
    return geom.simplify(TOLL, preserve_topology=True)


def elabora_regione(cod, sorgenti, uscita, nomi):
    shp = glob.glob(os.path.join(sorgenti, f'R{cod:02d}_21', '**', f'R{cod:02d}_21_WGS84.shp'), recursive=True)
    if not shp:
        print(f'  R{cod:02d}: shapefile non trovato')
        return None
    r = shapefile.Reader(shp[0], encoding='utf-8')
    campi = [x[0] for x in r.fields[1:]]
    comuni = {}
    for sr in r.iterShapeRecords():
        d = dict(zip(campi, sr.record))
        fam, abi = int(d.get('FAM21') or 0), int(d.get('ABI21') or 0)
        if fam <= 0 and abi <= 0:
            continue
        geom = geometria(sr.shape)
        if geom is None or geom.is_empty:
            continue
        rings = anelli(geom)
        enc = [e for e in (codifica(rg) for rg in rings) if e]
        if not enc:
            continue
        pc = int(d['PRO_COM'])
        c = comuni.setdefault(pc, {'sez': [], 'utm': [], 'tot': [0, 0, 0, 0]})
        vals = [int(d.get('POP21') or 0), fam, abi, int(d.get('EDI21') or 0)]
        c['sez'].append([int(d['SEZ21']), *vals, enc])
        c['utm'] += rings
        c['tot'] = [a + b for a, b in zip(c['tot'], vals)]
    cartella = os.path.join(uscita, f'R{cod:02d}')
    os.makedirs(cartella, exist_ok=True)
    for vecchio in glob.glob(os.path.join(cartella, '*.json')):
        os.remove(vecchio)
    indice = []
    for pc, c in sorted(comuni.items()):
        nome, sigla = nomi.get(pc, (f'Comune {pc:06d}', ''))
        cod6, bb = f'{pc:06d}', bbox_ll(c['utm'])
        dati = {'v': 1, 'pro_com': cod6, 'nome': nome, 'prov': sigla, 'reg': cod, 'bbox': bb,
                'tot': dict(zip(['pop', 'fam', 'abi', 'edi'], c['tot'])),
                'campi': ['sez', 'pop', 'fam', 'abi', 'edi', 'anelli'], 'sez': c['sez'], 'fonte': FONTE}
        with open(os.path.join(cartella, cod6 + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(dati, fh, ensure_ascii=False, separators=(',', ':'))
        indice.append({'c': cod6, 'n': nome, 'p': sigla, 'b': bb, 'f': c['tot'][1], 's': len(c['sez'])})
    indice.sort(key=lambda x: unicodedata.normalize('NFKD', x['n']).encode('ascii', 'ignore').decode().lower())
    with open(os.path.join(cartella, 'indice.json'), 'w', encoding='utf-8') as fh:
        json.dump({'v': 1, 'reg': cod, 'nome': REGIONI[cod], 'fonte': FONTE, 'comuni': indice},
                  fh, ensure_ascii=False, separators=(',', ':'))
    n_sez = sum(len(c['sez']) for c in comuni.values())
    print(f'  R{cod:02d} {REGIONI[cod]}: {len(indice)} comuni, {n_sez} sezioni abitate')
    return {'cod': cod, 'nome': REGIONI[cod], 'cartella': f'R{cod:02d}', 'comuni': len(indice),
            'famiglie': sum(c['tot'][1] for c in comuni.values())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sorgenti', default='tmp')
    ap.add_argument('--uscita', default='dati')
    ap.add_argument('--regioni', default='')
    a = ap.parse_args()
    cods = [int(x) for x in a.regioni.split(',') if x.strip()] or list(REGIONI)
    nomi = leggi_nomi(a.sorgenti)
    print(f'Nomi dei comuni letti: {len(nomi)}')
    os.makedirs(a.uscita, exist_ok=True)
    pr = os.path.join(a.uscita, 'regioni.json')
    reg = {}
    if os.path.exists(pr):
        reg = {x['cod']: x for x in json.load(open(pr, encoding='utf-8'))['regioni']}
    for c in cods:
        res = elabora_regione(c, a.sorgenti, a.uscita, nomi)
        if res:
            reg[c] = res
    with open(pr, 'w', encoding='utf-8') as fh:
        json.dump({'v': 1, 'fonte': FONTE, 'regioni': [reg[k] for k in sorted(reg)]}, fh, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()

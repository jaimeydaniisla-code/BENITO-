"""Picks de jugadores para los partidos próximos con cuotas de jugador de bwin (m['pl'] en datos.json).
Solo titulares (alineación de FotMob; si aún no es oficial, se marca), con historial suficiente.
Escribe m['jp'] en datos.json: [{lab, jug, st, k, p, o, ev, n, min, ult, conf, fi}]
Uso: python modelo_jugadores/picks.py [--horas 30]"""
import os, re, sys, json, unicodedata, difflib, datetime as dt
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..')); sys.path.insert(0, HERE)
from modelo import ModeloJugadores, cargar
from historial import fm_get, LIGAS
MAD = ZoneInfo('Europe/Madrid'); DATOS = os.path.join(ROOT, 'datos.json')
NOMBRE = {'sh': 'disparos', 'sot': 'disparos a puerta', 'as': 'asistencias', 'fc': 'faltas cometidas', 'tc': 'tarjeta', 'tk': 'entradas'}
MIN_PART = 8          # partidos previos mínimos del jugador
OMIN, OMAX = 1.31, 1.65   # cambio 08/12
EVMIN, EVMAX = 0.05, 0.25   # sin referencia de mercado: más exigente que en los picks de equipo
FIABLES = set(json.loads(os.environ.get('JUG_FIABLES', '[]')) or ['sot1', 'sot2', 'sh1', 'sh2', 'sh3', 'fc1', 'fc2', 'tk1', 'tk2', 'tc1'])   # mercados que pasan el backtest 06/12 (mejor que la media del jugador y que la de la liga)


def nz(s):
    return re.sub(r'[^a-z ]', '', unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()).strip()


def nombre_bwin(n):   # 'Lisman, Kornel' -> 'kornel lisman'
    if ',' in n:
        a, b = n.split(',', 1); n = b.strip() + ' ' + a.strip()
    return nz(n)


def casar_jugador(nb, jugadores):
    """nb: nombre bwin normalizado; jugadores: {pid: nombre fotmob}. Devuelve pid o None."""
    best, bs = None, 0
    tb = nb.split()
    for pid, nf in jugadores.items():
        f = nz(nf); tf = f.split()
        if len(tb) >= 2 and len(tf) >= 2 and tb[0][0] != tf[0][0]: continue   # mismo apellido pero otro nombre (Pau Torres ≠ Ferran Torres)
        s = difflib.SequenceMatcher(None, nb, f).ratio()
        if tb and tf and tb[-1] == tf[-1]: s += 0.3          # mismo apellido
        if len(tf) == 1 and tf[0] in tb: s += 0.4            # jugador conocido por un solo nombre (Raphinha)
        if s > bs: best, bs = pid, s
    return best if bs >= 0.85 else None


def partido_fotmob(liga, m):
    lid, slug = LIGAS[liga]
    allm = fm_get(f'https://www.fotmob.com/leagues/{lid}/overview/{slug}')['fixtures']['allMatches']
    best, bs = None, 0
    for f in allm:
        try: d = dt.datetime.fromisoformat(f['status']['utcTime'].replace('Z', '+00:00')).astimezone(MAD).strftime('%Y-%m-%d')
        except Exception: continue
        if d != m['d']: continue
        s = difflib.SequenceMatcher(None, nz(m['h']), nz(f['home']['name'])).ratio() + difflib.SequenceMatcher(None, nz(m['a']), nz(f['away']['name'])).ratio()
        if s > bs: best, bs = f, s
    return best if bs >= 1.0 else None


def main():
    horas = float(sys.argv[sys.argv.index('--horas') + 1]) if '--horas' in sys.argv else 30
    app = json.load(open(DATOS, encoding='utf-8')); ahora = dt.datetime.now(MAD)
    H = cargar(); M = None; hechos = 0
    for liga in LIGAS:
        for j in app.get('ligas', {}).get(liga, {}).get('jor', []):
            for m in j['ms']:
                if not m.get('pl'): m.pop('jp', None); continue
                try: ko = dt.datetime.fromisoformat(f"{m['d']}T{m.get('t') or '23:59'}").replace(tzinfo=MAD)
                except Exception: continue
                if not (ahora <= ko <= ahora + dt.timedelta(hours=horas)): continue
                if M is None: M = ModeloJugadores().fit(H, ahora.strftime('%Y-%m-%d'))
                try:
                    f = partido_fotmob(liga, m)
                    c = fm_get('https://www.fotmob.com' + f['pageUrl'])['content'] if f else None
                except Exception as e:
                    print('AVISO FotMob', m['h'], m['a'], repr(e)[:80]); c = None
                if not c: continue
                lu = c.get('lineup') or {}; conf = 1 if (lu.get('lineupType') or '') not in ('predicted', 'probable', 'lastStarting11', '') else 0
                tit = {}
                for lado, eq in ((1, lu.get('homeTeam') or {}), (0, lu.get('awayTeam') or {})):
                    for p in eq.get('starters') or []:
                        tit[p.get('id')] = (p.get('name'), lado, m['a'] if lado else m['h'])
                if not tit: continue
                nombres = {pid: v[0] for pid, v in tit.items()}
                out = []
                for st, por in m['pl'].items():
                    for nb, lineas in por.items():
                        pid = casar_jugador(nombre_bwin(nb), nombres)
                        if pid is None or pid not in M.P.index or M.P.loc[pid, 'n'] < MIN_PART: continue
                        nm, loc, rival = tit[pid]
                        lam = M.lam(pid, st, rival, liga, loc)
                        if lam is None: continue
                        prev = H[H.pid == pid].sort_values('d').tail(5)
                        for k, o in lineas.items():
                            k = int(k); p = M.prob(lam, k, st)
                            if p is None: continue
                            ev = o * p - 1
                            if not (OMIN <= o <= OMAX and EVMIN <= ev <= EVMAX): continue
                            fi = 'media' if f'{st}{k}' in FIABLES else 'baja'
                            if fi == 'baja': continue
                            out.append({'lab': f'{nm}: {k} o más {NOMBRE[st]}' if st != 'tc' else f'{nm}: recibe tarjeta', 'jug': nm, 'st': st, 'k': k, 'p': round(p, 3), 'o': o,
                                        'ev': round(ev, 3), 'lam': round(lam, 2), 'n': int(M.P.loc[pid, 'n']), 'min': round(M.min_tit.get(pid, 75)),
                                        'ult': [int(x) if x == x else None for x in prev[st].tolist()] if st in prev else [], 'conf': conf, 'fi': fi})
                m['jp'] = sorted(out, key=lambda x: -x['ev'])[:5]; hechos += 1
                if conf and m['jp'] and ko <= ahora + dt.timedelta(hours=1.5):   # registro para medir (alineación oficial, ya cerca del inicio)
                    with open(os.path.join(HERE, 'picks_log.jsonl'), 'a', encoding='utf-8') as fh:
                        for x in m['jp']:
                            fh.write(json.dumps({'t': ahora.isoformat(timespec='minutes'), 'liga': liga, 'd': m['d'], 'h': m['h'], 'a': m['a'], **{k: x[k] for k in ('lab', 'jug', 'st', 'k', 'p', 'o', 'ev')}},
                                                ensure_ascii=False, separators=(',', ':')) + '\n')
                print(liga, m['h'], '-', m['a'], '| titulares', len(tit), '| alineación', 'oficial' if conf else 'probable', '| picks de jugador', len(m['jp']))
    json.dump(app, open(DATOS, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('Picks de jugadores:', hechos, 'partidos analizados')


if __name__ == '__main__':
    main()

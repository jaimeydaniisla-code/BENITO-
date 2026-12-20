"""Rellena los partidos de Primera que faltan en el historial de FotMob con los CSV propios (repositorio privado benitooo-datos).
Solo copia las mismas estadísticas que da FotMob (minutos, titular, tiros, a puerta, asistencias, faltas, faltas recibidas,
entradas, paradas, tarjetas): son los mismos números (comprobado 17/12: 99-100 % idénticos). Los CSV no se publican.
Guarda modelo_jugadores/datos/primera_extra.jsonl; cargar() lo usa solo para partidos que FotMob no tiene.
Uso: python modelo_jugadores/importar_csv.py /ruta/a/benitooo-datos"""
import os, re, sys, glob, json, unicodedata
from collections import Counter
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); DIR = os.path.join(HERE, 'datos')
ROOT = os.path.dirname(HERE)
# nombre del CSV -> (FotMob, football-data)
TM = {'ATHLETIC CLUB': ('Athletic Club', 'Ath Bilbao'), 'ATLETICO DE MADRID': ('Atlético Madrid', 'Ath Madrid'), 'CA OSASUNA': ('Osasuna', 'Osasuna'),
      'D. ALAVES': ('Deportivo Alavés', 'Alaves'), 'ELCHE CF': ('Elche', 'Elche'), 'FC BARCELONA': ('Barcelona', 'Barcelona'), 'GETAFE CF': ('Getafe', 'Getafe'),
      'LEVANTE UD': ('Levante', 'Levante'), 'MALAGA CF': ('Málaga', 'Malaga'), 'R. RACING CLUB': ('Racing Santander', 'Santander'),
      'RAYO VALLECANO': ('Rayo Vallecano', 'Vallecano'), 'RC CELTA': ('Celta Vigo', 'Celta'), 'RC DEPORTIVO': ('Deportivo A Coruña', 'La Coruna'),
      'RCD ESPANYOL DE BARCELONA': ('Espanyol', 'Espanol'), 'REAL BETIS': ('Real Betis', 'Betis'), 'REAL MADRID': ('Real Madrid', 'Real Madrid'),
      'REAL SOCIEDAD': ('Real Sociedad', 'Sociedad'), 'SEVILLA FC': ('Sevilla', 'Sevilla'), 'VALENCIA CF': ('Valencia', 'Valencia'), 'VILLARREAL CF': ('Villarreal', 'Villarreal')}


def nz(s): return ''.join(c for c in unicodedata.normalize('NFD', str(s).lower()) if unicodedata.category(c) != 'Mn').replace('-', ' ').replace('.', ' ')


def casa(nm, cands):
    """'A. FORES' / 'FERMIN' / 'ANTHONY GORDON' -> pid de FotMob del mismo equipo (solo si hay uno)."""
    t = nz(nm).split(); ini = None
    if len(t) > 1 and len(t[0]) == 1: ini = t[0]; t = t[1:]
    ok = {pid for pid, fn in cands if all(w in nz(fn).split() for w in t) and (ini is None or nz(fn).split()[0].startswith(ini))}
    return ok.pop() if len(ok) == 1 else None


def main(priv):
    fot = [json.loads(l) for l in open(os.path.join(DIR, 'primera.jsonl'), encoding='utf-8')]
    hay = {(r['t'], r['o'], r['d']) for r in fot}
    plantilla = {}
    for r in fot: plantilla.setdefault(r['t'], {})[r['pid']] = r['n']
    posu = {}
    for r in fot:
        if r.get('st') and r.get('pos') is not None: posu.setdefault(r['pid'], Counter())[r['pos']] += 1
    fd = pd.read_csv(os.path.join(ROOT, 'modelo', '01_datos', 'SP1_2026-27.csv'))
    fd['f'] = pd.to_datetime(fd.Date, dayfirst=True).dt.strftime('%Y-%m-%d')
    cuando = {}
    for _, r in fd.iterrows(): cuando[frozenset((r.HomeTeam, r.AwayTeam))] = cuando.get(frozenset((r.HomeTeam, r.AwayTeam)), []) + [(r.f, r.HomeTeam)]
    out, nuevos, sinj = [], set(), Counter()
    for fe in sorted(glob.glob(os.path.join(priv, 'partidos', 'primera', '*.csv'))):
        j = int(re.search(r'(\d+)( \(adelantados\))?\.csv$', fe).group(1))
        E = pd.read_csv(fe, sep=';', na_values=['n/a']).rename(columns={' ': 'Team'})
        fj = fe.replace(os.sep + 'partidos' + os.sep, os.sep + 'jugadores' + os.sep).replace('1- JORNADA ', '1 JUGADORES - ')
        if not os.path.exists(fj): continue
        J = pd.read_csv(fj, sep=';', na_values=['n/a'])
        if 'Minutos jugados' not in J: continue
        for i in range(0, len(E) - 1, 2):
            a, b = E.Team.iloc[i], E.Team.iloc[i + 1]
            if a not in TM or b not in TM: continue
            L = sorted(cuando.get(frozenset((TM[a][1], TM[b][1]))) or [])
            if not L: continue
            d, casa_fd = L[0] if j <= 19 or len(L) == 1 else L[1]
            for eq, riv in ((a, b), (b, a)):
                t, o = TM[eq][0], TM[riv][0]
                if (t, o, d) in hay: continue   # FotMob ya lo tiene: manda FotMob
                mid = f'csv-{d}-{TM[a][1]}-{TM[b][1]}'.replace(' ', '_'); loc = 1 if TM[eq][1] == casa_fd else 0
                cands = list(plantilla.get(t, {}).items())
                for _, p in J[J.Team == eq].iterrows():
                    mn = p.get('Minutos jugados')
                    if not mn or pd.isna(mn) or mn <= 0: continue
                    pid = casa(p.Player, cands)
                    if pid is None: sinj[p.Player] += 1; continue
                    v = lambda c: int(p[c]) if c in p and not pd.isna(p[c]) else 0
                    pos = posu.get(pid).most_common(1)[0][0] if posu.get(pid) else None
                    out.append({'mid': mid, 'd': d, 'lg': 'primera', 't': t, 'o': o, 'loc': loc, 'pid': int(pid), 'n': plantilla[t][pid],
                                'gk': 1 if str(p.get('Position', '')).startswith('Port') else 0, 'pos': pos, 'st': v('Partidos (Titular)'),
                                'tc': v('Tarjetas amarillas') + v('Tarjetas rojas (Directa)'), 'min': int(mn), 'sh': v('Remates totales'),
                                'sot': v('Remates a porteria'), 'as': v('Pases asistencias de gol'), 'fc': v('Faltas cometidas'),
                                'fw': v('Faltas recibidas'), 'tk': v('Entradas'), 'sv': v('Paradas'), 'src': 'csv'})
                    nuevos.add(mid)
    fn = os.path.join(DIR, 'primera_extra.jsonl')
    with open(fn, 'w', encoding='utf-8') as f:
        for r in out: f.write(json.dumps(r, ensure_ascii=False, separators=(',', ':')) + '\n')
    print(f'{len(nuevos)} partidos añadidos ({len(out)} filas de jugador); sin casar con FotMob: {sum(sinj.values())} filas, p. ej. {list(sinj)[:8]}')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser('~/benitooo-datos'))

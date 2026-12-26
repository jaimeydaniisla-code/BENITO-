"""Historial de estadísticas por jugador y partido desde FotMob (Primera, Premier, Serie A).
Guarda modelo_jugadores/datos/<liga>.jsonl (una línea por jugador y partido). Incremental: solo pide partidos nuevos.
Uso: python modelo_jugadores/historial.py [--max N] [--solo-actual]"""
import os, re, sys, json, time, urllib.request, urllib.parse, datetime as dt
from zoneinfo import ZoneInfo
MAD = ZoneInfo('Europe/Madrid')
HERE = os.path.dirname(os.path.abspath(__file__)); DIR = os.path.join(HERE, 'datos'); os.makedirs(DIR, exist_ok=True)
LIGAS = {'primera': (87, 'laliga'), 'premier': (47, 'premier-league'), 'seriea': (55, 'serie'), 'bundesliga': (54, 'bundesliga'), 'portugal': (61, 'liga-portugal'), 'belgica': (40, 'first-division-a')}
TEMPORADAS = [None]   # None = temporada actual. Las anteriores no se pueden pedir: FotMob devuelve el último partido entre los dos equipos
DIAS_ATRAS = 21       # por lo mismo, solo se piden partidos recién jugados
# título de FotMob -> nombre corto
CAMPOS = {'Minutes played': 'min', 'Total shots': 'sh', 'Shots on target': 'sot', 'Assists': 'as', 'Fouls committed': 'fc',
          'Was fouled': 'fw', 'Tackles': 'tk', 'Saves': 'sv', 'Offsides': 'off'}


def fm_get(u):
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36'})
    h = urllib.request.urlopen(req, timeout=40).read().decode('utf-8', 'ignore')
    p = json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S).group(1))['props']['pageProps']
    mid = u.partition('#')[2]; got = str((p.get('general') or {}).get('matchId') or '')   # '#número' = partido pedido
    if mid.isdigit() and got and got != mid: raise ValueError(f'FotMob devolvió otro partido ({got} en vez de {mid})')   # para la misma pareja de equipos da siempre el último
    return p


def partidos(lid, slug, temp):
    u = f'https://www.fotmob.com/leagues/{lid}/overview/{slug}' + ('' if temp is None else '?season=' + urllib.parse.quote(temp))
    fx = fm_get(u).get('fixtures') or {}
    return [f for f in (fx.get('allMatches') or []) if (f.get('status') or {}).get('finished') and f.get('pageUrl')]


def filas(c, f, liga):
    d = dt.datetime.fromisoformat(f['status']['utcTime'].replace('Z', '+00:00')).astimezone(MAD).strftime('%Y-%m-%d')
    lu = c.get('lineup') or {}; info = {}
    for lado, eq in (('h', lu.get('homeTeam') or {}), ('a', lu.get('awayTeam') or {})):
        for tit, L in ((1, eq.get('starters') or []), (0, eq.get('subs') or [])):
            for p in L:
                ev = [e.get('type') for e in ((p.get('performance') or {}).get('events') or [])]
                info[p.get('id')] = {'st': tit, 'pos': p.get('positionId') if tit else p.get('usualPlayingPositionId'), 'tc': sum(1 for e in ev if e in ('yellowCard', 'redCard', 'yellowRedCard')), 'lado': lado}
    H, A = f['home']['name'], f['away']['name']; out = []
    for pid, ps in (c.get('playerStats') or {}).items():
        s = {}
        for g in ps.get('stats') or []:
            for tit, v in (g.get('stats') or {}).items():
                k = CAMPOS.get(tit)
                if k and k not in s:
                    x = (v.get('stat') or {}).get('value')
                    if isinstance(x, (int, float)): s[k] = x
        if not s.get('min'): continue
        i = info.get(int(pid)) or info.get(pid) or {}
        lado = i.get('lado') or ('h' if ps.get('teamName') == H else 'a')
        out.append({'mid': f['id'], 'd': d, 'lg': liga, 't': H if lado == 'h' else A, 'o': A if lado == 'h' else H, 'loc': 1 if lado == 'h' else 0,
                    'pid': int(pid), 'n': ps.get('name'), 'gk': 1 if ps.get('isGoalkeeper') else 0, 'pos': i.get('pos'), 'st': i.get('st', 1 if s['min'] >= 60 else 0),
                    'tc': i.get('tc', 0), **s})
    return out


def main():
    maxp = int(sys.argv[sys.argv.index('--max') + 1]) if '--max' in sys.argv else 3000
    temps = [None] if '--solo-actual' in sys.argv else TEMPORADAS
    n = 0; limite = (dt.date.today() - dt.timedelta(days=DIAS_ATRAS)).isoformat()
    for liga, (lid, slug) in LIGAS.items():
        fn = os.path.join(DIR, f'{liga}.jsonl')
        hechos = set()
        if os.path.exists(fn):
            for ln in open(fn, encoding='utf-8'):
                try: hechos.add(json.loads(ln)['mid'])
                except Exception: pass
        nuevos = 0
        with open(fn, 'a', encoding='utf-8') as out:
            for t in temps:
                try: L = partidos(lid, slug, t)
                except Exception as e: print('AVISO', liga, t, repr(e)[:80]); continue
                for f in L:
                    if f['id'] in hechos or n >= maxp or f['status']['utcTime'][:10] < limite: continue
                    try:
                        rows = filas(fm_get('https://www.fotmob.com' + f['pageUrl'])['content'], f, liga)
                    except Exception as e:
                        print('AVISO partido', f['home']['name'], f['away']['name'], repr(e)[:60]); continue
                    n += 1; nuevos += 1; hechos.add(f['id'])
                    for r in rows: out.write(json.dumps(r, ensure_ascii=False, separators=(',', ':')) + '\n')
                    time.sleep(0.3)
        print(f'{liga}: {len(hechos)} partidos con jugadores ({nuevos} nuevos)')


if __name__ == '__main__':
    main()

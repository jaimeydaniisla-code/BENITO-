"""¿Batimos el cierre? (20/12) Para cada partido con cuotas de Pinnacle guardadas, se buscan los picks que cumplían la regla de la
Selección (cuota bwin 1,31-1,65, valor +3 % a +20 % frente a Pinnacle, el más probable del partido) en cada consulta y se comparan
con el CIERRE (última consulta de Pinnacle antes del partido):
  - valor al cierre = cuota bwin cogida × probabilidad justa de Pinnacle al cierre − 1  (positivo = el pick sigue teniendo valor)
  - bwin bajó       = cuota cogida / última cuota de bwin − 1                            (positivo = bwin la bajó después)
Se separan los de la mañana (≥ 3 h antes) y los del cierre (< 3 h). Solo lee historico_cuotas.jsonl; no cambia ningún cálculo."""
import os, json, datetime as dt
from zoneinfo import ZoneInfo
from mercado import justas

HERE = os.path.dirname(os.path.abspath(__file__)); TZ = ZoneInfo('Europe/Madrid')
OMIN, OMAX, EVMIN, EVMAX = 1.31, 1.65, 0.03, 0.20


def calcular():
    filas = []
    for l in open(os.path.join(HERE, 'historico_cuotas.jsonl'), encoding='utf-8'):
        try: filas.append(json.loads(l))
        except Exception: pass
    por = {}
    for r in filas: por.setdefault((r['liga'], r['d'], r.get('hora'), r['h'], r['a']), []).append(r)
    res = {'manana': [], 'cierre': []}
    for (lg, d, hora, h, a), L in por.items():
        try: ko = dt.datetime.fromisoformat(f'{d}T{hora or "23:59"}').replace(tzinfo=TZ)
        except ValueError: continue
        L = sorted([r for r in L if dt.datetime.fromisoformat(r['t']) <= ko], key=lambda r: r['t'])
        pins = [r for r in L if r.get('pin')]
        if not pins: continue
        cierre = justas({'pin': pins[-1]['pin'], 'h': h, 'a': a})
        bw_fin = {}
        for r in L: bw_fin.update(r.get('bw') or {})
        for r in pins:
            pj, bw = justas({'pin': r['pin'], 'h': h, 'a': a}), r.get('bw') or {}
            best = None
            for k, o in bw.items():
                p = pj.get(k)
                if not p or not (OMIN <= o <= OMAX): continue
                ev = o * p - 1
                if EVMIN <= ev <= EVMAX and (best is None or p > best[1]): best = (k, p, o, ev)
            if not best or best[0] not in cierre: continue
            k, p, o, ev = best
            horas = (ko - dt.datetime.fromisoformat(r['t'])).total_seconds() / 3600
            res['manana' if horas >= 3 else 'cierre'].append({'liga': lg, 'd': d, 'p': f'{h} - {a}', 'pick': k, 'o': o, 'ev': round(ev, 4),
                'ev_cierre': round(o * cierre[k] - 1, 4), 'bw_bajo': round(o / bw_fin[k] - 1, 4) if bw_fin.get(k) else None, 'h_antes': round(horas, 1)})
    out = {}
    for b, L in res.items():
        n = len(L)
        out[b] = {'n': n, 'valor_al_coger': round(sum(x['ev'] for x in L) / n, 4) if n else None,
                  'valor_al_cierre': round(sum(x['ev_cierre'] for x in L) / n, 4) if n else None,
                  'baten_cierre': round(sum(x['ev_cierre'] > 0 for x in L) / n, 3) if n else None,
                  'bwin_bajo': round(sum((x['bw_bajo'] or 0) > 0 for x in L) / n, 3) if n else None,
                  'ultimos': sorted(L, key=lambda x: x['d'])[-10:]}
    return out


if __name__ == '__main__':
    o = calcular()
    for b in o: print(b, {k: v for k, v in o[b].items() if k != 'ultimos'})

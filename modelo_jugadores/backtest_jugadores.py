"""Backtest sin mirar el futuro de los mercados de jugadores (titulares con ≥ 5 partidos previos).
Reajuste semanal con solo los partidos anteriores. Compara el modelo con dos referencias:
  - 'crudo': ritmo del jugador por 90 sin encogimiento ni rival (lo que haría alguien mirando su media)
  - 'media': media de la liga para su tipo de jugador
No hay cuotas históricas de jugadores: se mide acierto/calibración, no ROI.
Escribe modelo_jugadores/backtest.json"""
import os, json
import numpy as np
import pandas as pd
from scipy.stats import poisson
from modelo import ModeloJugadores, cargar, STATS

HERE = os.path.dirname(os.path.abspath(__file__))
MERCADOS = [('sot', 1), ('sot', 2), ('sh', 1), ('sh', 2), ('sh', 3), ('fc', 1), ('fc', 2), ('tc', 1), ('fw', 1), ('fw', 2), ('tk', 1), ('tk', 2), ('as', 1)]
DESDE = '2026-01-01'
MIN_PREV = 5


def ll(p, y):
    p = np.clip(p, 1e-4, 1 - 1e-4); return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def main():
    H = cargar()
    if H.empty: print('Sin historial de jugadores'); return
    H['wk'] = pd.to_datetime(H.d).dt.to_period('W-MON')
    test = H[(H.d >= DESDE) & (H.st == 1)]
    print('Historial:', len(H), 'filas,', H.mid.nunique(), 'partidos | test titulares:', len(test))
    R = []
    for wk, g in test.groupby('wk'):
        f0 = g.d.min(); M = ModeloJugadores().fit(H, f0)
        if not M.ok: continue
        prev = H[H.d < f0].groupby('pid').agg(n=('mid', 'count'), m90=('min', lambda x: x.sum() / 90), **{s: (s, 'sum') for s in STATS})
        for r in g.to_dict('records'):
            if r['pid'] not in prev.index or prev.loc[r['pid'], 'n'] < MIN_PREV: continue
            pv = prev.loc[r['pid']]; mins = M.min_tit.get(r['pid'], 75.0)
            for s in set(x for x, _ in MERCADOS):
                lam = M.lam(r['pid'], s, r['o'], r['lg'], r['loc'])
                if lam is None: continue
                raw = pv[s] / max(pv.m90, 1e-9) * mins / 90
                mu = M.mu.get('gk' if r['gk'] else 'campo', {}).get(s, 0) * mins / 90
                x = r.get(s)
                if x is None or (isinstance(x, float) and np.isnan(x)): continue
                R.append({'lg': r['lg'], 's': s, 'lam': lam, 'raw': raw, 'mu': mu, 'x': float(x), 'gk': r['gk']})
    R = pd.DataFrame(R)
    if R.empty: print('Sin filas de test'); return
    out = {'filas_test': int(len(R) / len(set(x for x, _ in MERCADOS))), 'desde': DESDE, 'mercados': {}, 'alpha': {}}
    for s in R.s.unique():   # dispersión de la binomial negativa por método de momentos
        q = R[R.s == s]; a = ((q.x - q.lam) ** 2 - q.lam).sum() / max((q.lam ** 2).sum(), 1e-9)
        out['alpha'][s] = round(float(max(a, 0.0)), 3)
    for s, k in MERCADOS:
        q = R[(R.s == s) & (R.gk == 0)]
        if len(q) < 200: continue
        y = (q.x >= k).astype(float).values; a = out['alpha'][s]
        pm = np.array([ModeloJugadores.prob(l, k, s, a) or 0 for l in q.lam])
        pr = 1 - poisson.cdf(k - 1, q.raw.clip(lower=1e-6).values)
        pu = 1 - poisson.cdf(k - 1, q.mu.clip(lower=1e-6).values)
        cal = []
        for lo, hi in ((0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.0)):
            z = (pm >= lo) & (pm < hi)
            if z.sum() >= 30: cal.append([f'{int(lo*100)}-{int(hi*100)} %', int(z.sum()), round(float(pm[z].mean()), 3), round(float(y[z].mean()), 3)])
        out['mercados'][f'{s}{k}+'] = {'n': int(len(q)), 'base': round(float(y.mean()), 3), 'll_modelo': round(ll(pm, y), 4), 'll_crudo': round(ll(pr, y), 4),
                                       'll_media': round(ll(pu, y), 4), 'calibracion': cal}
        print(f'{s} {k}+', out['mercados'][f'{s}{k}+'])
    print('alpha', out['alpha'])
    json.dump(out, open(os.path.join(HERE, 'backtest.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()

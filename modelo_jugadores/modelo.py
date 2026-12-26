"""Modelo de estadísticas individuales (disparos, a puerta, faltas, tarjetas, entradas, asistencias).
λ = ritmo por 90 del jugador (con decaimiento temporal, encogido hacia la media de su tipo) × minutos esperados
    × fuerza del rival (lo que concede o provoca) × factor local/visitante de la liga.
Cuenta ~ binomial negativa con dispersión estimada por estadística (más colas que Poisson)."""
import numpy as np
import pandas as pd
from scipy.stats import nbinom, poisson

HL = 100000       # vida media en días (backtest 06/12: sin decaimiento es lo mejor; 150 y 365 días empeoran)
# Ajustes del 26/12/2026 con el historial limpio (el anterior tenía un 59 % de partidos copiados). Elegidos con octubre y la primera mitad de
# noviembre (3.130 titulares) y confirmados del 16/11 al 22/12 (5.097): mejoran en los dos tramos.
K_JUG = {'sh': 2.0, 'sot': 3.0, 'fc': 6.0, 'fw': 6.0, 'tk': 3.0, 'as': 12.0, 'tc': 20.0, 'sv': 3.0}   # partidos de 90' ficticios con la media de su tipo: más = menos confianza en el jugador
K_RIV = 6.0       # partidos ficticios con la media de la liga para el rival
USAR_RIVAL = {'sh', 'sot', 'fc'}   # lo que concede o provoca el rival ayuda en tiros y faltas; en entradas empeora y en el resto no cambia
# estadística -> columna del rival que la explica ('c' = lo que el rival concede: suma de esa estadística de sus contrarios;
# 'p' = lo que el rival provoca: suma de otra estadística de sus propios jugadores)
RIVAL = {'sh': ('c', 'sh'), 'sot': ('c', 'sot'), 'as': ('c', 'as'), 'fc': ('p', 'fw'), 'tc': ('p', 'fw'), 'fw': ('p', 'fc'), 'tk': ('p', 'sh'), 'sv': ('p', 'sot')}
STATS = list(RIVAL)
ALPHA = {'sh': 0.01, 'sot': 0.0, 'as': 0.0, 'fc': 0.0, 'tc': 0.0, 'fw': 0.0, 'tk': 0.064, 'sv': 0.05}   # dispersión NB estimada en el backtest 06/12


def tipo(r):
    return 'gk' if r.gk else 'campo'


class ModeloJugadores:
    def fit(self, H, fecha):
        """H: filas anteriores a `fecha` (DataFrame del historial). Calcula ritmos de jugadores, rivales y liga."""
        H = H[H.d < fecha].copy()
        if H.empty: self.ok = False; return self
        edad = (pd.Timestamp(fecha) - pd.to_datetime(H.d)).dt.days.clip(lower=0)
        H['w'] = 0.5 ** (edad / HL); H['tipo'] = np.where(H.gk == 1, 'gk', 'campo')
        for s in STATS:
            if s not in H: H[s] = np.nan
        H[STATS] = H[STATS].fillna(0)
        H['m90'] = H['min'] / 90.0
        # medias por 90 de cada tipo de jugador
        self.mu = {t: {s: (g[s] * g.w).sum() / max((g.m90 * g.w).sum(), 1e-9) for s in STATS} for t, g in H.groupby('tipo')}
        # jugador: suma ponderada de cada estadística y de 90s jugados
        agg = {s: (H[s] * H.w) for s in STATS}; agg['m90'] = H.m90 * H.w; agg['pid'] = H.pid
        P = pd.DataFrame(agg).groupby('pid').sum()
        info = H.sort_values('d').groupby('pid').agg(tipo=('tipo', 'last'), n=('mid', 'count'), ult=('d', 'last'), team=('t', 'last'), nombre=('n', 'last'))
        self.P = P.join(info)
        # minutos como titular
        T = H[H.st == 1]
        self.min_tit = (T.groupby('pid')['min'].apply(lambda x: x.tail(10).mean())).to_dict()
        # rival: por partido, totales de cada estadística del equipo y de su contrario
        E = H.groupby(['mid', 't', 'o', 'lg', 'w'])[STATS].sum().reset_index()
        self.lgm = {lg: {s: g[s].mean() for s in STATS} for lg, g in E.groupby('lg')}
        R = {}
        for kind in ('c', 'p'):
            col = 'o' if kind == 'c' else 't'   # concede: lo hacen los contrarios del equipo; provoca: lo hace el propio equipo
            G = E.groupby([col, 'lg']).apply(lambda g: pd.Series({**{s: (g[s] * g.w).sum() for s in STATS}, 'w': g.w.sum()}), include_groups=False)
            R[kind] = G
        self.R = R
        # local / visitante: cociente de la media de cada estadística según el campo
        L = H.groupby(['lg', 'loc'])[STATS].sum().div(H.groupby(['lg', 'loc']).mid.nunique(), axis=0)
        self.loc = {}
        for lg in H.lg.unique():
            for s in STATS:
                try:
                    a, b = L.loc[(lg, 1), s], L.loc[(lg, 0), s]; m = (a + b) / 2
                    self.loc[(lg, s)] = (a / m if m else 1.0, b / m if m else 1.0)
                except KeyError: self.loc[(lg, s)] = (1.0, 1.0)
        self.ok = True
        return self

    def rival(self, s, opp, lg):
        kind, col = RIVAL[s]
        m = self.lgm.get(lg, {}).get(col)
        if not m: return 1.0
        try: g = self.R[kind].loc[(opp, lg)]
        except KeyError: return 1.0
        v = (g[col] + K_RIV * m) / (g['w'] + K_RIV)
        return v / m

    def lam(self, pid, s, opp, lg, loc, minutos=None, titular=True):
        """λ esperado de la estadística s para el jugador pid. None si no hay historial del jugador."""
        if not self.ok or pid not in self.P.index: return None
        p = self.P.loc[pid]; mu = self.mu.get(p.tipo, {}).get(s, 0)
        kj = K_JUG.get(s, 3.0); r90 = (p[s] + kj * mu) / (p.m90 + kj)
        if minutos is None: minutos = self.min_tit.get(pid, 75.0) if titular else 20.0
        f_loc = self.loc.get((lg, s), (1.0, 1.0))[0 if loc else 1]
        return r90 * minutos / 90.0 * (self.rival(s, opp, lg) if s in USAR_RIVAL else 1.0) * f_loc

    @staticmethod
    def prob(lam, k, s, alpha=None):
        """P(X >= k)."""
        a = ALPHA.get(s, 0.1) if alpha is None else alpha
        if lam is None or lam <= 0: return None
        if a <= 1e-6: return float(1 - poisson.cdf(k - 1, lam))
        n = 1 / a; pp = n / (n + lam)
        return float(1 - nbinom.cdf(k - 1, n, pp))


def cargar(ligas=('primera', 'premier', 'seriea', 'bundesliga', 'portugal', 'belgica')):
    import os, json
    D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'datos'); rows = []
    for lg in ligas:
        f = os.path.join(D, f'{lg}.jsonl')
        if os.path.exists(f):
            for ln in open(f, encoding='utf-8'):
                try: rows.append(json.loads(ln))
                except Exception: pass
    H = pd.DataFrame(rows)
    if H.empty: return H
    # Partidos que faltan en FotMob, rellenados con los CSV propios (importar_csv.py). Si FotMob ya tiene ese partido
    # (mismo equipo y rival con ±3 días), manda FotMob.
    for lg in ligas:
        f = os.path.join(D, f'{lg}_extra.jsonl')
        if os.path.exists(f):
            X = pd.DataFrame([json.loads(l) for l in open(f, encoding='utf-8') if l.strip()])
            if not X.empty:
                fd = pd.to_datetime(H.d); xd = pd.to_datetime(X.d); ya = set()
                for (t, o), g in H.assign(_d=fd).groupby(['t', 'o']): ya.update((t, o, x) for x in g._d)
                X = X[[not any((t, o, x + pd.Timedelta(days=k)) in ya for k in range(-3, 4)) for t, o, x in zip(X.t, X.o, xd)]]
                H = pd.concat([H, X], ignore_index=True)
    H = H.drop_duplicates(['mid', 'pid'])
    for s in STATS + ['min']:
        if s not in H: H[s] = np.nan
    H[STATS] = H[STATS].fillna(0)   # FotMob omite la estadística cuando vale 0 (p. ej. sin disparos)
    return H

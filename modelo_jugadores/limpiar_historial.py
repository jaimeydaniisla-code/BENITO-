"""Comprueba el historial de jugadores contra football-data y quita los partidos que no cuadran.
Motivo (26/12/2026): al pedir un partido antiguo, FotMob devolvía el ÚLTIMO entre esos dos equipos. Los datos quedaban con la fecha
de uno y las estadísticas de otro. Se comparan tiros, tiros a puerta y faltas de los dos equipos: los buenos difieren en 0-3 en
total y casi todos los malos, en más de 6. Uso: python modelo_jugadores/limpiar_historial.py [--borrar]   (sin --borrar, solo informa)"""
import os, sys, json, glob
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, '..')
CSV = {'primera': ['modelo/01_datos/historico/SP1_2025.csv', 'modelo/01_datos/SP1_2026-27.csv'], 'premier': ['modelo_premier/01_datos/E0_premier_2025-26.csv', 'modelo_premier/01_datos/E0_2026-27.csv'],
       'seriea': ['modelo_seriea/01_datos/I1_2025-26.csv', 'modelo_seriea/01_datos/I1_2026-27.csv'], 'bundesliga': ['modelo_ligas/bundesliga/01_datos/D1_2025-26.csv', 'modelo_ligas/bundesliga/01_datos/D1_2026-27.csv'],
       'portugal': ['modelo_ligas/portugal/01_datos/P1_2025-26.csv', 'modelo_ligas/portugal/01_datos/P1_2026-27.csv'], 'belgica': ['modelo_ligas/belgica/01_datos/B1_2025-26.csv', 'modelo_ligas/belgica/01_datos/B1_2026-27.csv']}
CORTE = 3
COL = ['HomeTeam', 'AwayTeam', 'HS', 'AS', 'HST', 'AST', 'HF', 'AF']
temp = lambda x: x.year if x.month >= 7 else x.year - 1


def comparar(lg):
    """DataFrame con un partido por fila y 'err' = diferencia total con football-data (NaN si aún no está en el CSV)."""
    H = pd.DataFrame([json.loads(l) for l in open(os.path.join(HERE, 'datos', f'{lg}.jsonl'), encoding='utf-8')]).drop_duplicates(['mid', 'pid'])
    H[['sh', 'sot', 'fc']] = H[['sh', 'sot', 'fc']].fillna(0)
    D = pd.concat([pd.read_csv(os.path.join(R, f), encoding='utf-8-sig')[['Date'] + COL] for f in CSV[lg]]).dropna(); D['d'] = pd.to_datetime(D.Date, dayfirst=True); D['s'] = D.d.apply(temp)
    G = H.groupby(['mid', 'loc']).agg(d=('d', 'first'), t=('t', 'first'), sh=('sh', 'sum'), sot=('sot', 'sum'), fc=('fc', 'sum')).reset_index()
    h = G[G['loc'] == 1].merge(G[G['loc'] == 0], on='mid', suffixes=('', '_a')); h['dd'] = pd.to_datetime(h.d); h['s'] = h.dd.apply(temp)
    # nombres: cada equipo de FotMob con el de football-data que juega sus mismos días en el mismo campo
    A, B = sorted(set(h.t) | set(h.t_a)), sorted(set(D.HomeTeam) | set(D.AwayTeam)); W = np.zeros((len(A), len(B)))
    cerca = lambda s: {x + pd.Timedelta(days=k) for x in s for k in (-1, 0, 1)}
    fh, fa = {b: cerca(D[D.HomeTeam == b].d) for b in B}, {b: cerca(D[D.AwayTeam == b].d) for b in B}
    for i, a in enumerate(A):
        x, y = set(h[h.t == a].dd), set(h[h.t_a == a].dd)
        for j, b in enumerate(B): W[i, j] = len(x & fh[b]) + len(y & fa[b])
    M = {A[i]: B[j] for i, j in zip(*linear_sum_assignment(-W))}
    h['HomeTeam'], h['AwayTeam'] = h.t.map(M), h.t_a.map(M)
    J = h.merge(D.rename(columns={'d': 'dfd'}), on=['s', 'HomeTeam', 'AwayTeam'], how='left')
    J['err'] = sum((J[a] - J[b]).abs() for a, b in (('sh', 'HS'), ('sh_a', 'AS'), ('sot', 'HST'), ('sot_a', 'AST'), ('fc', 'HF'), ('fc_a', 'AF')))
    lejos = (J.dd - J.dfd).dt.days.abs() > 4   # mismo cruce repetido en la temporada (play-off belga): cada uno con su fecha
    J.loc[lejos & J.duplicated('mid', keep=False), 'err'] = np.nan
    return J.sort_values('err', na_position='last').drop_duplicates('mid'), len(M)


def main():
    borrar = '--borrar' in sys.argv
    for lg in CSV:
        if not os.path.exists(os.path.join(HERE, 'datos', f'{lg}.jsonl')): continue
        J, n = comparar(lg); mal = set(J[J.err > CORTE].mid); sin = int(J.err.isna().sum())
        print(f"{lg}: {len(J)} partidos, {len(J) - len(mal) - sin} cuadran, {len(mal)} no cuadran, {sin} sin comprobar | temporada actual que no cuadra: {int(((J.err > CORTE) & (J.s == J.s.max())).sum())}")
        if borrar and mal:
            f = os.path.join(HERE, 'datos', f'{lg}.jsonl'); L = [l for l in open(f, encoding='utf-8') if l.strip() and json.loads(l)['mid'] not in mal]
            open(f, 'w', encoding='utf-8').writelines(L)


if __name__ == '__main__': main()

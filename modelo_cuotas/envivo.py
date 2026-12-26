"""Directo y alineaciones: robot ligero (cada ~10 min). Solo trabaja si hay partidos de la app cerca de su hora (de 100 min antes a 3 h después).
Lee FotMob (marcador, minuto, alineaciones, árbitro) y escribe envivo.json, un fichero pequeño aparte de datos.json.
No usa claves ni el cupo de OddsPapi."""
import os, sys, re, json, unicodedata, difflib, datetime as dt, urllib.request
try:
    from zoneinfo import ZoneInfo; MAD = ZoneInfo('Europe/Madrid')
except Exception:
    MAD = dt.timezone(dt.timedelta(hours=1))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
DATOS, SALIDA = os.path.join(ROOT, 'datos.json'), os.path.join(ROOT, 'envivo.json')
LIGAS = {'primera': (87, 'laliga'), 'segunda': (140, 'laliga2'), 'premier': (47, 'premier-league'), 'champions': (42, 'champions-league'), 'europa': (73, 'europa-league'), 'seriea': (55, 'serie'), 'bundesliga': (54, 'bundesliga'), 'portugal': (61, 'liga-portugal'), 'belgica': (40, 'first-division-a')}
ANTES, DESPUES = 100, 180   # minutos antes y después de la hora de inicio en los que se vigila un partido
ALIAS = {'athletic club': 'athletic', 'athletic': 'ath bilbao', 'real betis': 'betis', 'celta vigo': 'celta', 'rayo vallecano': 'vallecano', 'rayo': 'vallecano',
         'atletico madrid': 'ath madrid', 'atletico': 'ath madrid', 'deportivo la coruna': 'la coruna', 'deportivo': 'la coruna', 'racing santander': 'santander', 'racing': 'santander',
         'deportivo alaves': 'alaves', 'rcd espanyol': 'espanol', 'espanyol': 'espanol', 'ud las palmas': 'las palmas', 'sevilla fc': 'sevilla', 'real sociedad': 'sociedad',
         'real sociedad b': 'sociedad b', 'sporting gijon': 'sp gijon', 'real sporting': 'sp gijon', 'sporting': 'sp gijon', 'ad ceuta': 'ceuta', 'cd castellon': 'castellon',
         'real valladolid': 'valladolid', 'cd leganes': 'leganes', 'ud almeria': 'almeria', 'cadiz cf': 'cadiz', 'athletic club b': 'ath bilbao b', 'real racing club': 'santander',
         'granada cf': 'granada', 'malaga cf': 'malaga', 'fc andorra': 'andorra', 'burgos cf': 'burgos', 'real oviedo': 'oviedo', 'albacete balompie': 'albacete',
         'bayern munchen': 'bayern', 'paris saint germain': 'paris sg', 'borussia dortmund': 'dortmund', 'psv eindhoven': 'psv', 'rb leipzig': 'leipzig',
         'celta fortuna': 'celta b', 'manchester united': 'man united', 'manchester city': 'man city', 'newcastle united': 'newcastle', 'tottenham hotspur': 'tottenham',
         'nottingham forest': "nott'm forest", 'wolverhampton wanderers': 'wolves', 'brighton & hove albion': 'brighton', 'west ham united': 'west ham', 'leeds united': 'leeds',
         'hull city': 'hull', 'ipswich town': 'ipswich', 'leicester city': 'leicester', 'coventry city': 'coventry', 'afc bournemouth': 'bournemouth'}


def nz(t):
    return unicodedata.normalize('NFKD', str(t)).encode('ascii', 'ignore').decode().lower().replace('.', '').replace('-', ' ').strip()


def clave(n):
    k = nz(n)
    for _ in range(3):
        k2 = ALIAS.get(k, k)
        if k2 == k: break
        k = k2
    return k


def fm_get(u):
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36'})
    h = urllib.request.urlopen(req, timeout=40).read().decode('utf-8', 'ignore')
    p = json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S).group(1))['props']['pageProps']
    mid = u.partition('#')[2]; got = str((p.get('general') or {}).get('matchId') or '')   # '#número' = partido pedido
    if mid.isdigit() and got and got != mid: raise ValueError(f'FotMob devolvió otro partido ({got} en vez de {mid})')   # para la misma pareja de equipos da siempre el último
    return p


def estad(g):
    """Córners y tarjetas (amarillas + rojas) del partido completo en FotMob: ([local, visitante], [local, visitante])."""
    v = {}
    for grp in (((g.get('stats') or {}).get('Periods') or {}).get('All') or {}).get('stats') or []:
        for it in grp.get('stats') or []:
            k, x = it.get('key'), it.get('stats')
            if k in ('corners', 'yellow_cards', 'red_cards') and k not in v and isinstance(x, list) and len(x) == 2:
                try: v[k] = [int(x[0]), int(x[1])]
                except Exception: pass
    cor = v.get('corners')
    tar = [v['yellow_cards'][0] + v.get('red_cards', [0, 0])[0], v['yellow_cards'][1] + v.get('red_cards', [0, 0])[1]] if 'yellow_cards' in v else None
    return cor, tar


def alineacion(g, H, A):
    L = g.get('lineup') or {}
    if not (L.get('homeTeam') and L.get('awayTeam')): return None
    tipo = L.get('lineupType')
    baj = lambda t: ', '.join(x['name'].split(' ')[-1] for x in (t.get('unavailable') or [])[:5])
    fh, fa = L['homeTeam'].get('formation') or '?', L['awayTeam'].get('formation') or '?'
    ok = fh != '?' and fa != '?' and L['homeTeam'].get('starters') and L['awayTeam'].get('starters')
    etq = 'confirmadas' if (tipo not in ('predicted', 'lastStarting11', None) and ok) else 'NO oficiales (probables)'
    txt = f'{etq}: {fh} / {fa}' if ok else 'sin confirmar'
    bl, bv = baj(L['homeTeam']), baj(L['awayTeam'])
    if bl or bv: txt += f' · Bajas: {H}: {bl or "—"}; {A}: {bv or "—"}'
    return txt


def leer_avisos():
    """Suscripciones de los móviles, guardadas por la app en el Gist secreto compartido (secreto GIST_ID)."""
    gid = os.environ.get('GIST_ID', '').strip()
    if not gid: print('Avisos: falta el secreto GIST_ID'); return {}
    print('Avisos: GIST_ID con', len(gid), 'caracteres', '(¡parece una clave ghp_, no el código!)' if gid.startswith('gh') else '')
    m_ = re.search(r'[0-9a-f]{32}', gid)
    print('Avisos: código de 32 caracteres encontrado dentro del secreto' if m_ else 'Avisos: el secreto no contiene un código válido (32 letras/números 0-9 a-f)', '| caracteres raros:', sorted({c for c in gid if not c.isalnum()}))
    gid = m_.group(0) if m_ else gid.split('/')[-1]
    for tok in (os.environ.get('GITHUB_TOKEN', ''), ''):
        try:
            h = {'User-Agent': 'benitooo', 'Accept': 'application/vnd.github+json'}
            if tok: h['Authorization'] = 'Bearer ' + tok
            g = json.loads(urllib.request.urlopen(urllib.request.Request('https://api.github.com/gists/' + gid, headers=h), timeout=30).read().decode())
            f = (g.get('files') or {}).get('registro.json') or {}
            txt = f.get('content') if not f.get('truncated') else urllib.request.urlopen(f['raw_url'], timeout=30).read().decode()
            return (json.loads(txt or '{}').get('push') or {})
        except Exception as e:
            print('Avisos: no se pudo leer el Gist', 'con token' if tok else 'sin token', repr(e)[:80])
    return {}


PENDIENTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'avisos_pendientes.json')


def enviar(subs, titulo, cuerpo, tag, ligas=None, url='./', ya=False):
    """Con DIFERIR_AVISOS=1 no manda aún: lo guarda para enviarlo cuando la app publicada ya tenga los datos del aviso
    (enviar_pendientes.py, tras publicar). Así, al tocar la notificación, la app ya lo muestra."""
    if os.environ.get('DIFERIR_AVISOS') and not ya:
        try: L = json.load(open(PENDIENTES, encoding='utf-8'))
        except Exception: L = []
        L.append({'titulo': titulo, 'cuerpo': cuerpo, 'tag': tag, 'ligas': list(ligas) if ligas else None, 'url': url})
        json.dump(L, open(PENDIENTES, 'w', encoding='utf-8'), ensure_ascii=False)
        print('  aviso preparado (se envía al publicar):', titulo)
        return len(subs)
    try:
        from pywebpush import webpush, WebPushException
    except Exception as e:
        print('Avisos: falta pywebpush', e); return 0
    n = 0
    for k, v in subs.items():
        if v.get('off') or not v.get('sub') or not v.get('d'): continue
        sl = set(v.get('ligas') or LIGAS)
        if 'champions' in sl: sl.add('europa')   # quien sigue la Champions recibe también la Europa League
        if 'primera' in sl: sl.update(('seriea', 'bundesliga', 'portugal', 'belgica'))     # y quien sigue la Primera, las ligas nuevas (hasta que las marque o desmarque en la app)
        if ligas and not set(ligas) & sl: continue
        try:
            webpush(subscription_info=v['sub'], data=json.dumps({'title': titulo, 'body': cuerpo, 'tag': tag, 'url': url}, ensure_ascii=False),
                    vapid_private_key=v['d'], vapid_claims={'sub': 'mailto:benitooo@users.noreply.github.com'}, ttl=3600)
            n += 1
        except Exception as e:
            print('  aviso fallido para', k, v.get('nom'), repr(e)[:120])
    return n


def mejor_pick(m):
    bw = m.get('bw') or {}
    c = [x for x in m.get('s') or [] if 0.5 <= x[2] <= 0.92]
    con = [x for x in c if bw.get(x[0], 0) >= 1.25]
    if con:
        x = max(con, key=lambda x: x[2]); txt = f"{x[0]} · {round(x[2] * 100)} % · bwin {str(bw[x[0]]).replace('.', ',')}"
        if m.get('mkp'):
            val = [y for y in con if y[1] in ('gol', 'res') and 0.02 <= y[2] * bw[y[0]] - 1 <= 0.25]
            if val:
                y = max(val, key=lambda y: y[2] * bw[y[0]]); txt += f" · 💎 valor: {y[0]} +{round((y[2] * bw[y[0]] - 1) * 100)} %"
        return txt
    if c:
        x = max(c, key=lambda x: x[2]); return f"{x[0]} · {round(x[2] * 100)} % (cuota estimada)"
    return 'sin pick claro'


def pick_aviso(m):
    """El pick del aviso en datos (para guardarlo en la app): mejor por probabilidad con cuota bwin real y el de más valor frente a Pinnacle."""
    bw, pj = m.get('bw') or {}, m.get('pj') or {}
    c = [x for x in m.get('s') or [] if 0.5 <= x[2] <= 0.92]
    con = [x for x in c if bw.get(x[0], 0) >= 1.25]
    x = max(con or c, key=lambda x: x[2]) if (con or c) else None
    out = {'lab': x[0], 'p': round(x[2], 3), 'o': bw.get(x[0]), 'cat': x[1]} if x else None
    val = []
    for y in m.get('s') or []:
        ref = pj.get(y[0]) or (y[2] if m.get('mkp') and y[1] in ('gol', 'res') else None)
        if ref and bw.get(y[0], 0) > 1 and ref >= 0.4:
            ev = bw[y[0]] * ref - 1
            if 0.02 <= ev <= 0.25: val.append({'lab': y[0], 'p': round(ref, 3), 'o': bw[y[0]], 'ev': round(ev, 3), 'cat': y[1]})
    return out, (max(val, key=lambda v: v['ev']) if val else None)


def pick_cat(m, cat):
    """Mejor pick de córners ('cor') o tarjetas ('tar'): el más probable entre 60 % y 92 %, prefiriendo los que tienen cuota bwin real."""
    bw = m.get('bw') or {}
    c = [x for x in m.get('s') or [] if x[1] == cat and 0.6 <= x[2] <= 0.92 and bw.get(x[0], 1 / x[2]) >= 1.2]   # cuota (real o estimada) de al menos 1,20
    if not c: return None
    con = [x for x in c if bw.get(x[0], 0) >= 1.2]
    x = max(con or c, key=lambda x: x[2])
    return {'lab': x[0], 'p': round(x[2], 3), 'o': bw.get(x[0]), 'cat': cat}


def txt_cat(d):
    return f"{d['lab']} · {round(d['p'] * 100)} %" + (f" · bwin {str(d['o']).replace('.', ',')}" if d.get('o') else ' (cuota estimada)')


SIN_CIERRE = {'bundesliga', 'portugal', 'belgica'}
# Selección Benitooo (mismas reglas que la app): solo se avisa de picks que pasan todos los filtros
SEL_OK = {'primera': ('cor', 'tar'), 'premier': ('cor', 'tar'), 'seriea': ('cor', 'tar'), 'segunda': ('cor',), 'portugal': ('cor', 'tar'), 'bundesliga': ('tar',), 'belgica': ('tar',)}


LIGAS_ES = {'primera', 'segunda'}


def visible(liga, cat, lab):
    """Filtro de publicación (17/12): ligas españolas, todos los mercados; resto, solo córners, tarjetas y victoria ('Gana …'),
    sin jugadores. No cambia ningún cálculo: solo lo que sale en el aviso."""
    if liga in LIGAS_ES: return True
    if cat in ('cor', 'tar'): return True
    return cat == 'res' and lab.startswith('Gana ')


def sel_partido(liga, m):
    """Picks del partido que pasan los filtros: cuota bwin 1,31-1,65 y valor +3 % a +20 % frente a Pinnacle (o modelo+mercado en
    córners/tarjetas validados por liga); y picks de jugador (titular, 1,40-1,60, valor ≥ +5 %). Lista vacía = NO BET."""
    bw, pj, out = m.get('bw') or {}, m.get('pj') or {}, []
    best = None
    for lab, cat, p, *_ in m.get('s') or []:
        if not visible(liga, cat, lab): continue   # filtro de publicación 17/12
        o = bw.get(lab)
        if not o or not (1.31 <= o <= 1.65): continue   # cambio 08/12 (antes 1,40-1,60)
        if pj.get(lab): ref, fi = pj[lab], 2
        elif cat in ('gol', 'res') and m.get('mkp'): ref, fi = p, 2
        elif cat in SEL_OK.get(liga, ()) and m.get('mkc'): ref, fi = p, 1
        else: continue
        ev = o * ref - 1
        if 0.03 <= ev <= 0.20 and (best is None or (fi, ref) > (best['fi'], best['p'])):   # el más probable
            best = {'lab': lab, 'p': round(ref, 3), 'o': o, 'ev': round(ev, 3), 'cat': cat, 'fi': fi}
    if best: out.append(best)
    jp = [j for j in (m.get('jp') or []) if liga in LIGAS_ES and 1.31 <= j['o'] <= 1.65 and j['o'] * j['p'] - 1 >= 0.05]
    if jp:
        j = max(jp, key=lambda j: j['o'] * j['p']); out.append({'lab': j['lab'], 'p': j['p'], 'o': j['o'], 'ev': round(j['o'] * j['p'] - 1, 3), 'cat': 'jug', 'fi': 1})
    return out


def txt_sel(L):
    return ' | '.join(f"{x['lab']} · {round(x['p'] * 100)} % · bwin {str(x['o']).replace('.', ',')} · valor +{round(x['ev'] * 100)} %" for x in L) if L else 'NO BET (ningún pick pasa los filtros)'


def lineas_sel(S, pre=''):
    """Texto del aviso: ✅ para la Selección y 🧪 para los picks de jugadores, que van en prueba (26/12, decisión de Benito: sin ✅, pero se siguen avisando)."""
    a, b = [x for x in S if x['cat'] != 'jug'], [x for x in S if x['cat'] == 'jug']
    return ([f"✅ {pre}{txt_sel(a)}"] if a else []) + ([f"🧪 En prueba: {pre}{txt_sel(b)}"] if b else [])


def ahorrar(G, hoy):
    """Para llegar a fin de mes (27/12, decisión de Benito): la Serie A solo se pide antes del partido, no por la mañana (cuotas.yml).
    Si además se gasta más deprisa de lo que toca, en las horas en que solo juega ella se pide bwin sin Pinnacle (1 petición en vez de 2):
    sus picks de córners y tarjetas salen del modelo propio. Se guardan 30 peticiones para Pinnacle en las demás."""
    if G.LIGAS_PEDIR != ['seriea']: return False
    try: g = json.load(open(G.CONT)).get(hoy.strftime('%Y-%m'), 0)
    except Exception: return False
    dias = (hoy.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    return g > (G.LIMITE_MES - 30) * hoy.day / dias.day


def cuotas_previas(L):
    """~45 min antes: 1 petición (lote) a OddsPapi con las cuotas bwin de los partidos de esa hora, ya con alineaciones.
    Se ajustan sus probabilidades al mercado y se guardan en datos.json / cuotas.json."""
    if not os.environ.get('ODDSPAPI_KEY'): print('Cuotas previas: sin ODDSPAPI_KEY'); return
    sys.path.insert(0, HERE)
    try:
        import generar_cuotas as G, mercado
    except Exception as e:
        print('Cuotas previas: no disponibles', repr(e)[:80]); return
    G.HORAS, G.DIAS = 1.3, 1; G.PIN = True
    G.LIGAS_PEDIR = sorted({x[0] for x in L if x[0] in G.TORNEOS and x[0] not in SIN_CIERRE})   # ligas nuevas: solo cuotas de apertura (ahorro de peticiones)
    if not G.LIGAS_PEDIR: return
    if ahorrar(G, dt.datetime.now(MAD)): G.PIN = False; print('Cupo justo: Serie A sola, se pide bwin sin Pinnacle')
    try: G.pedir()
    except Exception as e: print('Cuotas previas: fallo al pedir', repr(e)[:100]); return
    cu = json.load(open(G.CUOTAS, encoding='utf-8'))
    for liga, m, q in L:
        v = cu.get(q)
        if v:
            m['bw'], m['bwact'] = v['bw'], v['act']
            if v.get('pin'): m['pin'] = v['pin']
            if v.get('pl'): m['pl'] = v['pl']
            try: mercado.ajustar(m)
            except Exception as e: print('  ajuste falló', m['h'], m['a'], e)
            if not m.get('mkc'):   # sin cuotas de la mañana (Serie A), la mezcla de córners y tarjetas aún no se ha hecho
                try: mercado.mezclar_conteos(m)
                except Exception as e: print('  mezcla falló', m['h'], m['a'], e)


def apuntar_picks(liga, m, hora):
    """Registro automático de lo que propone la app (se apueste o no) para medir el modelo con datos reales."""
    bw = m.get('bw') or {}
    pj = m.get('pj') or {}
    ref = lambda x: pj.get(x[0]) or (x[2] if m.get('mkp') and x[1] in ('gol', 'res') else None)
    ps = [[x[0], x[1], x[2], bw.get(x[0]), ref(x)] for x in (m.get('s') or []) if x[2] >= 0.5]
    if not ps: return
    with open(os.path.join(HERE, 'picks_log.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({'t': hora, 'liga': liga, 'd': m['d'], 'h': m['h'], 'a': m['a'], 'mk': 1 if m.get('mk') else 0, 'pin': 1 if m.get('mkp') else 0, 'top': mejor_pick(m).split(' · ')[0], 'ps': ps},
                           ensure_ascii=False, separators=(',', ':')) + '\n')


def rellenar(previo, ahora, maximo=8):
    """Partidos ya terminados sin córners/tarjetas (p. ej. acabaron fuera de la vigilancia): se buscan en FotMob, como mucho 8 por pasada."""
    P = previo.get('p') or {}
    faltan = [q for q, e in P.items() if e.get('e') == 'f' and 'cor' not in e and q.split('|')[1] >= (ahora.date() - dt.timedelta(days=6)).isoformat()][:maximo]
    if not faltan: return
    cache, n = {}, 0
    for q in faltan:
        liga, d, H, A = q.split('|')
        if liga not in LIGAS: continue
        try:
            if liga not in cache:
                lid, slug = LIGAS[liga]; cache[liga] = fm_get(f'https://www.fotmob.com/leagues/{lid}/overview/{slug}')['fixtures']['allMatches']
            kh, ka = clave(H), clave(A); best, f0 = 0, None
            for x in cache[liga]:
                if not x.get('status', {}).get('finished'): continue
                if x['status']['utcTime'][:10] not in (d, (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat()): continue
                sc = difflib.SequenceMatcher(None, kh, clave(x['home']['name'])).ratio() + difflib.SequenceMatcher(None, ka, clave(x['away']['name'])).ratio()
                if sc > best: best, f0 = sc, x
            if not f0 or best < 1.5: P[q]['cor'] = None; continue
            cor, tar = estad(fm_get('https://www.fotmob.com' + f0['pageUrl'])['content'])
            P[q]['cor'], P[q]['tar'] = cor, tar; n += 1
        except Exception as ex:
            print('  AVISO rellenar', q, repr(ex)[:80])
    if n:
        previo['act'] = ahora.strftime('%d/%m %H:%M')
        json.dump(previo, open(SALIDA, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        print('Estadísticas finales añadidas a', n, 'partidos')


def main():
    ahora = dt.datetime.now(MAD)
    app = json.load(open(DATOS, encoding='utf-8'))
    try: previo = json.load(open(SALIDA, encoding='utf-8'))
    except Exception: previo = {}
    cerca = {}
    for liga in LIGAS:
        for J in app.get('ligas', {}).get(liga, {}).get('jor', []):
            for m in J['ms']:
                if m.get('t') and abs((dt.datetime.fromisoformat(m['d']).date() - ahora.date()).days) <= 1:
                    ko = dt.datetime.fromisoformat(m['d'] + 'T' + m['t']).replace(tzinfo=MAD)
                    if ko - dt.timedelta(minutes=ANTES) <= ahora <= ko + dt.timedelta(minutes=DESPUES):
                        cerca.setdefault(liga, []).append((m, ko))
    if os.environ.get('PRUEBA_AVISO'):
        print('Prueba de aviso enviada a', enviar(leer_avisos(), '⚽ Prueba de Benitooo', 'Si ves esto, los avisos funcionan. Te llegarán ~1 h antes de cada partido.', 'prueba'), 'móviles')
    rellenar(previo, ahora)
    if not cerca:
        print('Sin partidos cerca de su hora: nada que hacer'); return
    ayer = (ahora.date() - dt.timedelta(days=1)).isoformat()
    guarda = (ahora.date() - dt.timedelta(days=6)).isoformat()
    p = {k: dict(v) for k, v in (previo.get('p') or {}).items() if k.split('|')[1] >= guarda}   # marcador final y estadísticas: 6 días (para resolver apuestas y medir picks)
    for liga, lst in cerca.items():
        lid, slug = LIGAS[liga]
        try: allm = fm_get(f'https://www.fotmob.com/leagues/{lid}/overview/{slug}')['fixtures']['allMatches']
        except Exception as e: print('AVISO FotMob liga', liga, repr(e)[:100]); continue
        for m, ko in lst:
            kh, ka = clave(m['h']), clave(m['a']); f = None; best = 0
            for x in allm:
                try: u = dt.datetime.fromisoformat(x['status']['utcTime'].replace('Z', '+00:00')).astimezone(MAD)
                except Exception: continue
                if abs((u - ko).total_seconds()) > 36 * 3600: continue
                s = difflib.SequenceMatcher(None, kh, clave(x['home']['name'])).ratio() + difflib.SequenceMatcher(None, ka, clave(x['away']['name'])).ratio()
                if s > best: f, best = x, s
            if not f or best < 1.5: print('  sin casar:', liga, m['h'], m['a'], round(best, 2)); continue
            st = f.get('status', {}); e = {}
            if st.get('started') or st.get('finished'):
                lt = st.get('liveTime') or {}
                e['e'] = 'f' if st.get('finished') else 'j'
                e['sc'] = st.get('scoreStr') or ''
                mn = lt.get('short') if isinstance(lt, dict) else None
                if mn and e['e'] == 'j': e['min'] = mn
            if ko - ahora <= dt.timedelta(minutes=ANTES) and not st.get('finished'):
                try:
                    g = fm_get('https://www.fotmob.com' + f['pageUrl'])['content']
                    ali = alineacion(g, m['h'], m['a'])
                    if ali: e['ali'] = ali
                    ref = ((g.get('matchFacts') or {}).get('infoBox') or {}).get('Referee') or {}
                    if ref.get('text'): e['arb'] = ref['text']
                except Exception as ex:
                    print('  AVISO partido:', m['h'], m['a'], repr(ex)[:80])
            qq = f"{liga}|{m['d']}|{m['h']}|{m['a']}"
            if st.get('finished') and 'cor' not in (p.get(qq) or {}):
                try:   # córners y tarjetas finales (para resolver al momento sin esperar al CSV)
                    g = fm_get('https://www.fotmob.com' + f['pageUrl'])['content']
                    cor, tar = estad(g)
                    if cor: e['cor'] = cor
                    if tar: e['tar'] = tar
                except Exception as ex:
                    print('  AVISO estadísticas:', m['h'], m['a'], repr(ex)[:80])
            if e: p.setdefault(f"{liga}|{m['d']}|{m['h']}|{m['a']}", {}).update(e)
    # Avisos ~1 h antes (se agrupan los partidos que empiezan a la misma hora)
    av = [k for k in previo.get('av', []) if k.split('|')[1] >= ayer]
    # El aviso espera a las alineaciones confirmadas (de 55 a 20 min antes); si a 25 min no están, sale igualmente y lo dice
    cand, grupos = {}, {}
    for liga, lst in cerca.items():
        for m, ko in lst:
            q = f"{liga}|{m['d']}|{m['h']}|{m['a']}"; mins = (ko - ahora).total_seconds() / 60
            if 20 <= mins <= 55 and q not in av: cand.setdefault(m['d'] + ' ' + m['t'], []).append((liga, m, q, mins))
    conf = lambda q: ((p.get(q) or {}).get('ali') or '').startswith('confirmadas')
    for hora, L in cand.items():
        if all(conf(x[2]) for x in L) or min(x[3] for x in L) <= 25: grupos[hora] = [x[:3] for x in L]
        else: print('Esperando alineaciones confirmadas:', hora, [x[1]['h'] for x in L if not conf(x[2])])
    if grupos:
        cuotas_previas([x for L in grupos.values() for x in L])
        json.dump(app, open(DATOS, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        for hora, L in grupos.items():
            for liga, m, q in L:
                apuntar_picks(liga, m, ahora.isoformat(timespec='minutes'))
                p.setdefault(q, {})['aviso'] = {'t': ahora.strftime('%H:%M'), 'conf': 1 if conf(q) else 0, 'ali': ((p.get(q) or {}).get('ali') or '').split(' · ')[0][:60],
                                                'arb': (p.get(q) or {}).get('arb'), 'sel': sel_partido(liga, m)}   # solo picks que pasan los filtros; [] = NO BET
        subs = leer_avisos()
        for hora, L in sorted(grupos.items()):
            t = hora[-5:]
            if len(L) == 1:
                liga, m, q = L[0]; ali = (p.get(q) or {}).get('ali') or 'alineaciones aún sin publicar'
                if not conf(q): ali = '⚠ Alineaciones aún NO oficiales a 25 min'
                tit = f"⚽ Empieza a las {t}: {m['h']} – {m['a']}"
                arb = (p.get(q) or {}).get('arb'); S = sel_partido(liga, m)
                cuerpo = f"{ali.split(' · ')[0][:70]}" + (f"\n👤 Árbitro: {arb[:40]}" if arb else '') + ('' if any(x['cat'] != 'jug' for x in S) else '\n🚫 NO BET: ningún pick de la Selección') + ''.join('\n' + x for x in lineas_sel(S)) + ("\nRevisa la cuota real en bwin antes de apostar." if S else '')
            else:
                L.sort(key=lambda x: ['primera', 'champions', 'europa', 'premier', 'seriea', 'bundesliga', 'portugal', 'belgica', 'segunda'].index(x[0]) if x[0] in ('primera', 'champions', 'europa', 'premier', 'seriea', 'bundesliga', 'portugal', 'belgica', 'segunda') else 9)
                tit = f"⚽ Empieza a las {t}: {L[0][1]['h']} – {L[0][1]['a']} y {len(L) - 1} más"
                sl = [(m, sel_partido(lg, m)) for lg, m, _ in L]; sl.sort(key=lambda z: (not any(x['cat'] != 'jug' for x in z[1]), not z[1]))   # primero los partidos con pick
                nb = sum(1 for _, S in sl if not any(x['cat'] != 'jug' for x in S))   # los de jugadores, en prueba, no cuentan como pick
                cuerpo = '\n'.join(l for m, S in sl for l in lineas_sel(S, f"{m['h']} – {m['a']}: "))[:600] + (f"\n🚫 NO BET en {nb} partido{'s' if nb > 1 else ''}" if nb else '') + ('\nAlineaciones confirmadas. Picks guardados en la app (TODOS).' if all(conf(x[2]) for x in L) else '\n⚠ Alguna alineación aún no es oficial.')
            n = enviar(subs, tit, cuerpo, 'k' + hora, [x[0] for x in L], url='./#avisos') if subs else 0
            print('Aviso', hora, len(L), 'partidos ->', n, 'móviles')
            av += [x[2] for x in L]
    nuevo = {'p': p, 'av': av}
    if nuevo == {'p': previo.get('p', {}), 'av': previo.get('av', [])}:
        print('Sin cambios'); return
    nuevo['act'] = ahora.strftime('%d/%m %H:%M')
    json.dump(nuevo, open(SALIDA, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('envivo.json actualizado:', len(p), 'partidos')


def activo():
    """¿Hay algún partido de la app entre 3 h antes y 2,5 h después de ahora? (para que el robot siga vigilando)"""
    ahora = dt.datetime.now(MAD); app = json.load(open(DATOS, encoding='utf-8'))
    for liga in LIGAS:
        for J in app.get('ligas', {}).get(liga, {}).get('jor', []):
            for m in J['ms']:
                if not m.get('t'): continue
                ko = dt.datetime.fromisoformat(m['d'] + 'T' + m['t']).replace(tzinfo=MAD)
                if ko - dt.timedelta(minutes=150) <= ahora <= ko + dt.timedelta(minutes=180): return True
    return False


if __name__ == '__main__':
    main()
    sys.exit(0 if activo() else 3)

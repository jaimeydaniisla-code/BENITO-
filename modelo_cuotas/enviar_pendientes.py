"""Envía los avisos preparados por envivo.py cuando la app publicada (GitHub Pages) ya tiene el envivo.json nuevo.
Espera hasta ~4 min a que la web muestre la misma hora de actualización ('act') que el archivo local; si tarda más, envía igual."""
import os, sys, json, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import envivo as E
WEB = 'https://jaimeydaniisla-code.github.io/BENITO-/envivo.json'


def main():
    try: L = json.load(open(E.PENDIENTES, encoding='utf-8'))
    except Exception: return
    if not L: return
    local = json.load(open(os.path.join(os.path.dirname(HERE), 'envivo.json'), encoding='utf-8')).get('act')
    for i in range(24):
        try:
            web = json.loads(urllib.request.urlopen(f'{WEB}?t={time.time()}', timeout=20).read()).get('act')
            if web == local: print('La web ya tiene los datos del aviso', web); break
        except Exception as e:
            print('  esperando a la web:', repr(e)[:60])
        time.sleep(10)
    else:
        print('La web tarda: se envía igualmente')
    subs = E.leer_avisos()
    for a in L:
        n = E.enviar(subs, a['titulo'], a['cuerpo'], a['tag'], a.get('ligas'), a.get('url') or './', ya=True)
        print('Aviso enviado a', n, ':', a['titulo'])
    os.remove(E.PENDIENTES)


if __name__ == '__main__':
    main()

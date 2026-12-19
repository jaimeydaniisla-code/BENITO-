"""Minutos hasta el próximo partido que el directo debe vigilar (también los que están en juego: hasta 2,5 h después del inicio).
Imprime un número entero; 99999 si no hay ninguno. Lo usan el directo (para seguir vigilando sin depender del cron de GitHub)
y el vigilante de 'Actualizar datos' (para arrancar el directo si GitHub no lo ha lanzado)."""
import json, os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
TZ = ZoneInfo('Europe/Madrid')


def minutos():
    ahora = datetime.now(TZ)
    try: L = json.load(open(os.path.join(HERE, '..', 'datos.json'), encoding='utf-8'))['ligas']
    except Exception: return 99999
    best = 99999
    for c in L.values():
        for J in c.get('jor', []):
            for m in J.get('ms', []):
                if m.get('r') or not m.get('d') or not m.get('t'): continue
                try: ko = datetime.fromisoformat(f"{m['d']}T{m['t']}").replace(tzinfo=TZ)
                except ValueError: continue
                if ko + timedelta(hours=2.5) < ahora: continue
                best = min(best, max(0, int((ko - ahora).total_seconds() // 60)))
    return best


if __name__ == '__main__':
    print(minutos())

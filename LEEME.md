# Benitooo — cómo funciona (actualizado 01/12/2026)

App web para el móvil (https://jaimeydaniisla-code.github.io/BENITO-/) con pronósticos de fútbol frente a las cuotas de bwin. La actualizan sola los robots de GitHub Actions; nadie tiene que ejecutar nada a mano.

## Archivos principales
- `index.html`: la app (una sola página). Lee `datos.json`, `cuotas.json`, `envivo.json` y `rendimiento.json`. `sw.js` + `manifest.webmanifest`: instalación en el móvil y notificaciones.
- `datos.json`: partidos y picks por liga (`ligas.{primera, segunda, premier, seriea, champions, europa, selecciones}`), cada partido con selecciones `s = [texto, categoría (gol/res/cor/tar), probabilidad, fiabilidad]` y cuotas `bw`.
- `cuotas.json`: cuotas de bwin (y Pinnacle) por partido. `envivo.json`: directo, alineaciones, árbitro y avisos. `rendimiento.json`: aciertos y ROI reales de los picks.

## Modelos (una carpeta por competición)
- `modelo/` Primera (SP1), `modelo_segunda/` (SP2), `modelo_premier/` (E0), `modelo_seriea/` (I1): datos de football-data.co.uk; goles con Dixon-Coles, córners y tarjetas con su propio modelo. Árbitro: se usa en Premier y Serie A (mejora el backtest); en Primera no (empeoraba). Segunda: sin tarjetas (bwin no las ofrece).
- `modelo_champions/`: Champions y Europa League con calendario de FotMob, Elo de clubelo.com si responde y córners/tarjetas con estadísticas FotMob de la temporada (poco fiables).
- `modelo_cuotas/`: cuotas de OddsPapi (bwin + Pinnacle), mezcla con el mercado (`mercado.py`), directo y avisos (`envivo.py`), medición (`rendimiento.py`).
- Regla: en goles y resultado manda el mercado (Pinnacle sin margen); el modelo propio solo donde no hay cuotas y en córners/tarjetas (50 % modelo + 50 % mercado si bwin cotiza). Detalle de backtests en el proyecto de Claude (`resultados-backtest.md`).

## Robots (.github/workflows)
| Robot | Cuándo | Qué hace |
|---|---|---|
| actualizar.yml | cada hora | recalcula todas las ligas, aplica cuotas guardadas, rendimiento (no gasta peticiones de cuotas) |
| cuotas.yml | lunes, jueves y viernes 09:00 | cuotas de apertura de bwin (también a mano, con `ligas`) |
| champions.yml | martes 10:00 | cuotas de Champions y Europa League |
| envivo.yml | cada 20 min por la tarde/fin de semana | cuotas de cierre ~45 min antes, alineaciones, avisos al móvil, directo |
| backtest.yml | a mano | árbitros de FotMob y backtest de tarjetas (Serie A y Primera) |
| radar.yml | pausado | radar de otras ligas (ahorro de peticiones) |

## Secretos (solo en GitHub → Settings → Secrets, nunca en el código ni en el chat)
`ODDSPAPI_KEY` (cuotas, 250 peticiones/mes; el robot se para en 235), `GIST_ID` (registro compartido y avisos), `FOOTBALLDATA_TOKEN`. La clave de sincronización de cada móvil vive solo en ese móvil.

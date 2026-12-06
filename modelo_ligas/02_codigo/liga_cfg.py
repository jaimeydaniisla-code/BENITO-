"""Configuración de la liga que se procesa (variable de entorno LIGA). Mismo modelo que la Serie A."""
import os
LIGAS = {   # clave: (código football-data, nombre en la app, (id FotMob, slug FotMob), id de torneo OddsPapi)
    'bundesliga': ('D1', 'Bundesliga', (54, 'bundesliga'), 35),
    'ligue1': ('F1', 'Ligue 1', (53, 'ligue-1'), 34),
    'eredivisie': ('N1', 'Eredivisie', (57, 'eredivisie'), 37),
    'portugal': ('P1', 'Liga Portugal', (61, 'liga-portugal'), 238),
    'belgica': ('B1', 'Bélgica', (40, 'first-division-a'), 38),
    'championship': ('E1', 'Championship', (48, 'championship'), 18),
}
KEY = os.environ.get('LIGA', 'bundesliga')
CODE, NOMBRE, FOTMOB, ODDSPAPI = LIGAS[KEY]
ROOTL = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', KEY))
DIR = os.path.join(ROOTL, '01_datos')

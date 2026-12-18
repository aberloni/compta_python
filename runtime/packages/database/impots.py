"""
Cotisations sociales, CFP et versement libératoire — taux applicables à
l'auto-entrepreneur, chargés depuis database/infos/impots.info.
Voir documentation/microe.md pour le détail des taux et leurs sources.
"""

from modules.assocs import Assoc
from packages.database.database import DatabaseType


class Impots:
    """Taux de cotisations sociales, CFP et versement libératoire, par date."""

    def __init__(self):
        self.assoc = Assoc("impots", DatabaseType.infos)

    def getRate(self, key, date=None):
        """Return the rate in effect at `date` (today if None), 0.0 if not defined."""
        return float(self.assoc.at(date).filterKey(key) or 0)

    def getCotisations(self, date=None):
        return self.getRate("cotisations", date)

    def getCfp(self, date=None):
        return self.getRate("cfp", date)

    def getLiberatoire(self, date=None):
        return self.getRate("liberatoire", date)

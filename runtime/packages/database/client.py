"""
    Credentials of a client

    Every key can keep its previous values, see modules/assocs.py.
    A Client holds the values in effect today; at(date) gives the ones in
    effect at a past date (what a bill of that date must show).
"""
import copy

from modules.assocs import Assoc

from packages.database.database import DatabaseType
from packages.database.database import Database

class Client:
    def __init__(self, fileName):
        
        #print("client() "+fileName)

        self.assoc = Assoc(fileName, DatabaseType.clients)
        self.solveValues()

    def at(self, date):
        """Copy of this client with the values in effect at `date`."""
        output = copy.copy(self)
        output.assoc = self.assoc.at(date)
        output.solveValues()
        return output

    def solveValues(self):
        """Read every field from self.assoc, at the assoc's date."""
        self.uid = self.assoc.filterKey("uid")
        self.name = self.assoc.filterKey("name")
        self.address = self.assoc.filterKey("address")
        self.creditor = self.assoc.filterKey("creditor")
        self.country = (self.assoc.filterKey("country") or "FR").upper()
        self.siret = self.assoc.filterKey("siret")
        # no siren: line -> fall back to the first 9 digits of the siret: line
        self.siren = self.assoc.filterKey("siren") or ("".join(ch for ch in (self.siret or "") if ch.isdigit())[:9] or None)
        self.tva_number = self.assoc.filterKey("tva")
        self.color = self.assoc.filterKey("color")

    def getCountryInfo(self):
        """Return the Assoc for infos/{country}.info (tva rate, invoice mention) at this
        client's date, or None if not defined."""
        from modules.assocs import Assoc
        from packages.database.database import DatabaseType

        if not Assoc.has(self.country, DatabaseType.infos):
            return None

        return Assoc(self.country, DatabaseType.infos).at(self.assoc.date)

    def getBillsInTimeFrame(self, dtStart, dtEnd):
        
        _bills = []
        
        for b in Database.instance.bills:
            if b.isTimeframe(dtStart, dtEnd):
                _bills.append(b)
        
        return _bills

    def getUnpaids(self, dtStart, dtEnd):
        
        _bills = self.getBillsInTimeFrame(dtStart, dtEnd)
        
        for b in _bills:
            print(b.name)
        
        pass
    
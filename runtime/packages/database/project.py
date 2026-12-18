
from packages.database.database import Database, DatabaseType
from packages.database.bill import BillTransaction

from modules.assocs import Assoc

from datetime import datetime


class Project:

    verbose = False
    
    uid = None
    name = None
    
    bills = None # array
    
    def __init__(self, fileName):
        
        self.assoc = Assoc(fileName, DatabaseType.projects)

        self.uid = self.assoc.filterKey("uid")
        self.name = self.assoc.filterKey("name")
        self.color = self.assoc.filterKey("color")

    def dump(self):
        """Print a debug summary of this project's tasks and bills."""
        print("=== dump ===")
        print(self.uid, " tasks[] ", len(self.tasks))
        
        for t in self.tasks:
            print(t.stringify())

        for b in self.bills:
            print(b.stringify())
        
        print("======")
        pass
    
    def assignTasks(self, tasks):
        """Filter and attach tasks belonging to this project, then generate bills."""
        self.tasks = []
        self.info_tasks = []  # "!" tasks: shown for information, never billed
        for t in tasks:
            if t.key == self.uid:
                (self.info_tasks if t.is_info else self.tasks).append(t)
        
        if self.verbose:
            print("project "+self.uid+" was assigned tasks x", len(self.tasks))

        # tasks are ready : solve project bill data
        self.generateBills()

        pass

    def generateBills(self):
        """Parse the project's .bill file and populate self.bills."""
        from modules.assocs import Assoc
        from packages.database.database import DatabaseType
        from packages.database.bill import Bill

        # init
        path = self.uid
        self.bills = []
        
        # any bill file matching this project ?
        if not Assoc.has(path, DatabaseType.bills):
            print("project @"+self.uid+" has no bills file")
            return
        
        # search for bills linked to this project
        assocs = Assoc(path, DatabaseType.bills)

        bill = None
        for e in assocs.entries: # each key:value lines

            #print("project.assoc :  "+e.key+" = "+e.value)

            # each line is either a bill header
            # or some detail for that bill
            
            #{YYYY-mm-dd} OR {type}
            type = e.key[0] # first symbol of line

            if type.isnumeric(): # starts with a number = new bill
                
                bill = Bill(self, e.key, e.value)
                
                if self.verbose: print("+Bill : "+e.key)
                
                self.bills.append(bill)
                
            else: # lines between each bill header
                
                # additionnal fields for this bill
                
                overrideKey = e.key.lower()

                match overrideKey:
                    case "frais":
                        bill.addTransaction(overrideKey, e.value)
                        if self.verbose: print("+Frais :     "+overrideKey+"="+e.value)

                    case "forfait":
                        bill.forfait = float(e.value)
                        if self.verbose: print("+Forfait :   "+e.value)

                    case "jours":
                        bill.jours = float(e.value)
                        if self.verbose: print("+Jours :     "+e.value)

                    case "label":
                        bill.label = e.value
                        if self.verbose: print("+Label :     "+bill.label)

                    case "designation":
                        bill.designation = e.value
                        if self.verbose: print("+Designation :   "+bill.designation)

                    case "objet":
                        bill.objet = e.value
                        if self.verbose: print("+Objet :   "+bill.objet)
                        
        #print("bill : "+self.uid+" , solved x" ,len(self.bills))
                
        
    def getBills(self, rangeDate = None):
        """Return bills overlapping rangeDate ['YYYY-MM', 'YYYY-MM'], or all bills if None."""
        if rangeDate == None:
            return self.bills
        
        ret = []
        
        print(":before x"+str(len(self.bills)))

        for b in self.bills:
            inRange = b.isDateRangeOverlap(rangeDate)
            
            print(str(b.uid)+" ? "+str(rangeDate)+" "+str(inRange))

            if inRange :
                ret.append(b)
        
        print(":after x"+str(len(ret)))

        return ret

    def getBillsInDateRange(self, start, end):
        """Return bills whose period is fully contained within [start, end] datetimes."""
        _bills = []
        for b in self.bills:
            if b.isTimeframe(start, end):
                _bills.append(b)
                
        return _bills

    def getMatchingWeekBill(self, dateStr):
        """Return the first bill of this project in the same week as dateStr ('YYYY-MM-DD')."""
        date = datetime.strptime(dateStr, "%Y-%m-%d")

        for b in self.bills:
            if b.isSameWeek(date):
                return b
        
        print("NOT FOUND : bill:"+dateStr)
        
        return None

    def getMatchingWeekBills(self, date):
        """Return all bills of this project in the same week as `date` datetime."""
        output = []

        #week = datetime.strptime(date, "%Y-%m-%d")
        #week = week.strftime("%W")

        for b in self.bills:
            if b.isSameWeek(date):
                output.append(b)
        
        if self.verbose and len(output) > 0:
            print("matching.week    project:"+self.uid+" @"+str(date)+" , found project bills x"+str(len(output)))

        return output 
    
    def getName(self, date=None):
        """Return the project name in effect at `date` (today if None)."""
        return self.assoc.at(date).filterKey("name")

    def getClient(self, date=None):
        """Return the Client in effect at `date` (today if None)."""
        return Database.instance.getClient(self.assoc.at(date).filterKey("client"))

    def getTaux(self, date=None):
        """Return the daily rate (taux) in effect at `date` (today if None)."""
        taux = self.assoc.at(date).filterKey("taux")
        return int(taux) if taux else None

    def getTauxRange(self, start, end):
        """
        Return sorted list of unique taux applied between start and end datetimes.
        Used for display ("280 → 320 € HT").
        """
        from packages.database.bill import _iter_months
        seen = []
        for m in _iter_months(start, end):
            t = self.getTaux(datetime(m[0], m[1], 1))
            if t not in seen:
                seen.append(t)
        return seen


import copy
import re
from datetime import datetime, timedelta

import configs
from modules.system import *
from modules.logger import *
from modules.path import *

def _db_ext(dbType):
    if dbType is None:
        return ".compta"
    return configs.DB_EXTENSIONS.get(dbType.name, ".compta")

# folders where a value can be written under its key, with its previous values
# (bills/ and tasks/ lines start with a date or a uid, they stay one line each)
BLOCK_TYPES = ["clients", "infos", "projects"]

KEY_LINE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*\s*:(?!//)")
# "20250531=value" (also 2025-05-31=, 202505=, 2025=): previous value, valid until that date included
PREVIOUS_LINE_RE = re.compile(r"^(\d{4}(?:-?\d{2}){0,2})\s*=(.*)$")


def parseEntries(lines, source=""):
    """Parse 'key:value' lines into AssocEntry[], accepting under each key its value
    and its previous values:
        address:
        current value
        20250531=value valid until 2025-05-31"""
    entries = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if KEY_LINE_RE.match(line):
            entry = AssocEntry(line)
            if PREVIOUS_LINE_RE.match(entry.value):
                raise ValueError(f"{source} : {line!r} — une valeur datée s'écrit seule sur sa ligne, "
                                 f"sous {entry.key}:, avec sa date de fin")
            entries.append(entry)
        elif not entries or not entries[-1].addLine(line):
            raise ValueError(f"{source} : ligne non reconnue : {line!r}")
    return entries


def formatEntry(key, segments):
    """File lines for a key, from its [(start | None, value)] oldest first (see
    AssocEntry.segments()). One 'key:value' line if there is no previous value."""
    value = segments[-1][1]
    if len(segments) == 1:
        return [f"{key}:{value}"] if value else []

    # a value looking like a key or a comment can't be alone on its line
    if not value or value.startswith("#") or KEY_LINE_RE.match(value):
        output = [f"{key}:{value}"]
    else:
        output = [f"{key}:", value]
    for i in range(len(segments) - 1, 0, -1):
        end = segments[i][0] - timedelta(days=1)
        output.append(f"{end:%Y%m%d}={segments[i - 1][1]}")
    return output


def segmentIndexAt(segments, date):
    """Index of the segment in effect at `date`."""
    index = 0
    for i, (start, _) in enumerate(segments):
        if start is None or start <= date:
            index = i
    return index


def describeSegments(segments):
    """[(period in French, value)] of the segments, latest first."""
    output = []
    for i in range(len(segments) - 1, -1, -1):
        start, value = segments[i]
        end = segments[i + 1][0] - timedelta(days=1) if i + 1 < len(segments) else None
        if start and end:
            period = f"du {start:%Y-%m-%d} au {end:%Y-%m-%d}"
        elif start:
            period = f"depuis le {start:%Y-%m-%d}"
        elif end:
            period = f"jusqu'au {end:%Y-%m-%d}"
        else:
            period = ""
        output.append((period, value))
    return output


class Assoc:
    """Parses a .compta file into AssocEntry[] (key:value lines).

    In BLOCK_TYPES folders a key can keep its previous values (see parseEntries()).
    filterKey() returns the value in effect today, or at the date given by at()."""

    date = None  # set by at(); None = today

    def __init__(self, fileName, dbType = None):
        
        self.fileName = fileName
        self.hasBlocks = dbType is not None and dbType.name in BLOCK_TYPES

        if dbType == None:
            return self.create(fileName)
        
        return self.createBySub(fileName, dbType)

    @staticmethod
    def has(fileName, dbType = None):
        """Return True if the file exists in the given dbType folder."""
        ext = _db_ext(dbType)
        if ext not in fileName:
            fileName = fileName + ext

        path = Path.getDbTypePath(dbType)

        return hasFile(path + fileName)

        
        
    def createBySub(self, fileName, dbType):
        """Load entries from a typed subfolder file (e.g. clients/, tasks/)."""
        ext = _db_ext(dbType)
        if ext not in fileName:
            fileName = fileName + ext
  
        lines = Path.getLinesFromDbType(dbType, fileName)

        #print(fileName+" QTY ", len(lines))

        self.solveEntries(lines)

    def create(self, fileName):
        """Load entries from a file in the root database path (no subfolder)."""
        if not any(ext in fileName for ext in configs.DB_EXTENSIONS.values()):
            fileName = fileName + ".compta"
        
        lines = Path.getLinesDbFile(fileName)

        self.solveEntries(lines)
    
    def solveEntries(self, lines):
        """Parse raw lines into self.entries (AssocEntry[])."""
        if lines == None:
            print("error:   'None' lines given  @"+self.fileName)
            return

        self.entries = []
        
        if len(lines) <= 0:
            print("warning:no lines     @"+self.fileName)
            return
        
        if self.hasBlocks:
            self.entries = parseEntries(lines, self.fileName)
            return

        for i in range(0, len(lines)):
            line = lines[i].strip()
            if not line or line.startswith("#"):
                continue
            self.entries.append(AssocEntry(lines[i]))
        
    def filterKeyContains(self, pattern):
        """Return first entry whose key is a substring of pattern."""
        for e in self.entries:
            if e.key.lower() in pattern.lower():
                return e
        
        #library.system.warning(pattern+" NOT FOUND")

        return None

    def at(self, date):
        """Copy of this Assoc whose filterKey() returns the values in effect at `date`."""
        output = copy.copy(self)
        output.date = date
        return output

    def segments(self, key):
        """Every value of key as [(first day of validity | None, value)], oldest first."""
        for e in self.entries:
            if e.isKey(key):
                return e.segments()
        return []

    def filterKey(self, key):
        """Return the value of key in effect at self.date (today by default), or None."""
        if self.entries == None:
            logError("no entries on Assoc@"+self.fileName)
            return None

        for e in self.entries:
            if e.isKey(key):
                if not e.previous:
                    return e.value
                segments = e.segments()
                value = segments[segmentIndexAt(segments, self.date or datetime.now())][1]
                return value or None  # 'DATE=' = no value until that date

        return None

    def filterHtmlValue(self, key):
        """Return value with '|' replaced by '<br/>' for HTML rendering."""
        value = self.filterKey(key)
        return value.replace("|","<br/>")

class AssocEntry:
    """One parsed line: key, value (str), values (list split on ','), plus its
    previous values: [(last day of validity, value)] oldest first."""

    def __init__(self, strData):
        
        if len(strData) <= 0:
            print("error : data is empty")
            return
        
        buff = strData.split(":", 1)
        
        if len(buff) < 2:
            print("error:no value ? "+strData)

        # remove unwanted spaces
        self.key = buff[0].strip()
        self.previous = []
        self.setValue(buff[1].strip())

    def setValue(self, value):
        """Set value and values[]."""
        self.value = value

        # values[]
        # NEVER single value
        self.values = []
        if "," in self.value:
            self.values = self.value.split(",")
        else:
            self.values.append(self.value)

    def addLine(self, line):
        """Add a line written under the key: its value, or a previous one
        ('DATE=value'). Returns False if it can't be either."""
        m = PREVIOUS_LINE_RE.match(line)
        if m:
            digits = m.group(1).replace("-", "")
            iso = "-".join(part for part in (digits[:4], digits[4:6], digits[6:8]) if part)
            self.previous.append((parseFlexibleDate(iso), m.group(2).strip()))
            self.previous.sort(key=lambda x: x[0])
            return True
        if self.value:
            return False
        self.setValue(line)
        return True

    def segments(self):
        """Every value as [(first day of validity | None, value)], oldest first."""
        output = []
        start = None
        for end, value in self.previous:
            output.append((start, value))
            start = end + timedelta(days=1)
        output.append((start, self.value))
        return output

    def hasValues(self):
        """True if values list is non-empty."""
        return len(self.values) > 0

    def isKey(self, key):
        """True if this entry's key matches exactly."""
        return self.key == key

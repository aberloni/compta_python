import re

from modules.system import *

"""
Current format (preferred):
    DD: project           -> full day, same as project(1)
    DD: project(0.5)      -> fraction of a day in [0, 1] ("0,5" and "1/2" also accepted)
    DD: !project(0.5)     -> info only: time kept for the calendar, never billed
    DD: OFF vacances      -> day off (any case); the rest is the reason, kept as comment
    DD: off(0.5) dentiste -> half day off, with its reason
    DD: project | note    -> "|" works like "#": only what is before it is read

Older formats (still supported):
    DD: project 0.5
    project:DD
    project:DD,0.5
"""

# "project(0.5)" / "!project (0,5)" -> ("!project", "0,5", rest)
PAREN_RE = re.compile(r"^([^\s()]+)\s*\(([^()]*)\)\s*(.*)$")


COMMENT_RE = re.compile(r"[#|]")


def strip_comment(raw):
    """Only what is before the first "#" or "|" counts, the rest is a comment.
    'merlies(0.5) | réunion' -> 'merlies(0.5)'"""
    return COMMENT_RE.split(raw, 1)[0].strip()


def split_task_value(raw):
    """Split the value of a "DD: ..." line into (key, modifier tokens).
    key keeps its "!" prefix. Comments ("#..." or "|...") are dropped.
    'merlies(0,5)' -> ('merlies', ['0.5']) ; 'merlies 0.5' -> ('merlies', ['0.5'])
    'merlies' -> ('merlies', []) ; '' -> (None, [])"""
    raw = strip_comment(raw)
    m = PAREN_RE.match(raw)
    if m:
        return m.group(1), [m.group(2).strip().replace(",", ".")] + m.group(3).split()
    parts = raw.split()
    if not parts:
        return None, []
    return parts[0], parts[1:]


# "OFF vacances" / "off(0.5) dentiste" / "Off - ski" -> day off + reason
OFF_RE = re.compile(r"^off(?!\w)\s*(?:\(([^()]*)\))?\s*[-:,]?\s*(.*)$", re.IGNORECASE)


def parse_off(raw):
    """(fraction, reason) if `raw` (a task value or a calendar title) starts
    with the word "off" (any case), else None. A duration may follow in
    brackets ("off(0.5) ...") or as the first word ("off 0.5 ..."); the rest
    is free text explaining why the day was off.
    'OFF vacances' -> (1.0, 'vacances') ; 'off(0,5)' -> (0.5, '') ;
    'OFF (ski)' -> (1.0, 'ski') ; 'office' -> None"""
    m = OFF_RE.match(strip_comment(raw))
    if not m:
        return None
    fraction, reason = 1.0, m.group(2).strip()
    if m.group(1) is not None:
        parsed = parse_fraction(m.group(1))
        if parsed is not None and 0 <= parsed <= 1:
            fraction = parsed
        else:  # "OFF (ski)": brackets hold the reason, not a duration
            reason = (m.group(1).strip() + " " + reason).strip()
    else:
        first, _, rest = reason.partition(" ")
        parsed = parse_fraction(first) if first else None
        if parsed is not None and 0 <= parsed <= 1:
            fraction, reason = parsed, rest.strip()
    return fraction, reason


def parse_fraction(val):
    """'0.5' / '0,5' / '1/2' / '0' / '1' -> float, None if not a fraction."""
    val = val.strip().replace(",", ".")
    if "/" in val:
        a, b = val.split("/", 1)
        try:
            a, b = int(a), int(b)
        except ValueError:
            return None
        return 0.0 if b == 0 else a / b
    try:
        return float(val)
    except ValueError:
        return None

class Task:

    verbose = False

    key = None      # project uid
    info = False    # "!" prefix: shown for information, never billed
    comment = ""    # off days: why the day was off ("OFF vacances" -> "vacances")

    def __init__(self, assoc, month_ctx=None):

        self.len = 1
        self.info = False
        self.comment = ""

        if assoc.key.strip().isdigit():
            self._parse_new(assoc, month_ctx)
        else:
            self._parse_legacy(assoc, month_ctx)

    # DD: project [duration|redirect]
    def _parse_new(self, assoc, month_ctx):

        day = assoc.key.strip()
        if month_ctx:
            dt = f"{month_ctx}-{int(day):02d}"
        else:
            dt = day
        self.date = strToYmd(dt)

        off = parse_off(assoc.value)
        if off is not None:
            self.key = "off"
            self.len, self.comment = off
            if not self.comment and "#" in assoc.value:  # "off # pont" (written by the calendar import)
                self.comment = strip_comment(assoc.value.split("#", 1)[1])
            return

        key, modifiers = split_task_value(assoc.value)
        if key is None:
            self.key = None
            return
        self.key = self._parse_key(key)  # project uid

        for token in modifiers:
            self._parse_modifier(token)

    # project:DD[,modifiers]
    def _parse_legacy(self, assoc, month_ctx):

        self.key = self._parse_key(assoc.key)

        values = [v.strip() for v in strip_comment(assoc.value).split(",")]
        dt = values[0]
        if month_ctx and dt.isdigit():
            dt = f"{month_ctx}-{int(dt):02d}"
        self.date = strToYmd(dt)

        for val in values[1:]:
            self._parse_modifier(val)

    def _parse_key(self, raw):
        """Project uid, with a leading "!" flagging an info-only task."""
        raw = raw.strip()
        if raw.startswith("!"):
            self.info = True
            raw = raw[1:].strip()
        if raw.lower() == "off":
            raw = "off"
        return raw or None

    def _parse_modifier(self, val):

        fraction = parse_fraction(val)
        if fraction is None:
            print("UNSUPPORTED modifier: " + val)
        elif not 0 <= fraction <= 1:
            print(f"UNSUPPORTED modifier (hors [0,1]): {val}")
        else:
            self.len = fraction

    @property
    def is_off(self):
        return self.key == "off"

    @property
    def is_info(self):
        return self.info

    def getTimeSpent(self):
        """Return fraction of a day worked (0.5 = half day, 1 = full day)."""
        return self.len

    def isYear(self, dateY):
        """True if this task falls in the given year datetime."""
        return str(dateY.year) == str(self.date.year)

    def isMonth(self, dateYm):
        """True if this task falls in the given month datetime."""
        return dateYm.year == self.date.year and dateYm.month == self.date.month

    def isDate(self, dateYmd):
        """True if this task falls on the given date datetime."""
        return dateYmd.year == self.date.year and dateYmd.month == self.date.month and dateYmd.day == self.date.day

    def isDateRange(self, start, end):
        """True if this task's date falls within [start, end] datetimes inclusive."""
        self.log(str(self.date)+" VS ["+str(start)+","+str(end)+"]")
        if self.date < start:
            self.log("<<")
            return False
        if self.date > end:
            self.log(">>")
            return False
        self.log("ok")
        return True

    def stringify(self):
        return f"project:{'!' if self.info else ''}{self.key}    date:{self.date}    len:{self.len}"

    def log(self, msg):
        if not self.verbose:
            return
        print(self.key+" ? "+msg)

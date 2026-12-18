"""
Write access to database/clients/{uid}.cli files -- used by the "Clients"
page's per-row save form and "add client" form (see app_gui.py:
update_client() / add_client()).

Client files are simple key:value lines (uid, name, address, creditor,
country, siren, siret, tva, color). update_client() only touches the keys whose
value changed, keeping every other line untouched.

The keys shown on invoices (BILLED_KEYS) keep their history: a change writes the
new value under the key and moves the previous one to a 'YYYYMMDD=value' line
(valid until that date included), so older bills still regenerate with it (see
modules/assocs.py). A correction (no date) replaces the value instead.

uid is never rewritten here -- it's the filename itself, and projects/ and wiring/ files
reference it, so renaming would require updating every reference.

A client is never left without a color: an empty color field always gets a
color assigned instead (see _random_unused_color()), rather than clearing
the key.
"""

import os
import random
import re
from datetime import datetime

from modules.assocs import KEY_LINE_RE, formatEntry, parseEntries, segmentIndexAt
from modules.path import Path
from packages.database.database import DatabaseType

# shown on invoices -> a change keeps the previous value
BILLED_KEYS = ["name", "address", "country", "siren", "siret", "tva"]

# same categorical palette used elsewhere for auto-assigned colors (see
# view_billing.py's pie chart) -- picked from first, falling back to a
# random hex once every palette color is already taken by another client.
PALETTE = ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f",
           "#edc948", "#b07aa1", "#ff9da7", "#9c755f", "#bab0ac"]


def _used_colors(exclude_uid=None):
    """Hex colors already assigned to other clients, lowercased."""
    from packages.database.database import Database
    used = set()
    for c in Database.init_billing().clients:
        if c.color and c.uid != exclude_uid:
            used.add(c.color.strip().lower())
    return used


def _random_unused_color(exclude_uid=None):
    """A color no other client is already using."""
    used = _used_colors(exclude_uid)
    candidates = [c for c in PALETTE if c.lower() not in used]
    if candidates:
        return random.choice(candidates)
    for _ in range(50):
        color = "#{:06x}".format(random.randint(0, 0xFFFFFF))
        if color.lower() not in used:
            return color
    return "#{:06x}".format(random.randint(0, 0xFFFFFF))


def client_file_path(uid):
    return os.path.join(Path.getDbTypePath(DatabaseType.clients), f"{uid}.cli")


def _read_lines(path):
    if not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return f.read().splitlines()


def _write_lines(path, lines):
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n" if lines else "")


def _load_key(lines, key):
    """(indexes of the lines of `key`, its [(start | None, value)] oldest first)."""
    indexes = []
    inside = False
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if KEY_LINE_RE.match(stripped):
            if indexes:
                break
            inside = stripped.partition(":")[0].strip() == key
        if inside:
            indexes.append(idx)
    if not indexes:
        return [], [(None, "")]
    return indexes, parseEntries([lines[i] for i in indexes], key)[0].segments()


def _save_key(lines, key, indexes, segments):
    """Rewrite the lines of `key` in place (at the end of the file if it's new)."""
    position = indexes[0] if indexes else len(lines)
    for idx in reversed(indexes):
        del lines[idx]
    lines[position:position] = formatEntry(key, segments)


def _correct_key(lines, key, value):
    """Replace the value of `key` in effect today, without keeping the old one."""
    indexes, segments = _load_key(lines, key)
    i = segmentIndexAt(segments, datetime.now())
    segments[i] = (segments[i][0], value)
    _save_key(lines, key, indexes, segments)


def _change_key(lines, key, value, since):
    """Make `value` effective from `since`, keeping the previous values.
    Raises ValueError if a later change is already in effect."""
    indexes, segments = _load_key(lines, key)
    now = datetime.now()
    later = [start for start, _ in segments if start is not None and since < start <= now]
    if later:
        raise ValueError(f"« {key} » a déjà une valeur plus récente, depuis le {max(later):%Y-%m-%d} : "
                         f"choisir une date à partir de celle-ci")

    i = segmentIndexAt(segments, since)
    if segments[i][0] == since:
        segments[i] = (since, value)
    else:
        segments.insert(i + 1, (since, value))
    _save_key(lines, key, indexes, segments)


def _same_address(a, b):
    """True if both addresses only differ by their separators ('|', ',', spaces)."""
    def flat(s):
        return re.sub(r"[|,\s]+", " ", s or "").strip()
    return flat(a) == flat(b)


def _normalize_siren(siren):
    """SIREN with spaces removed; raises ValueError unless empty or 9 digits."""
    siren = re.sub(r"\s", "", siren or "")
    if siren and not re.fullmatch(r"\d{9}", siren):
        raise ValueError(f"SIREN invalide (9 chiffres attendus) : {siren!r}")
    return siren


def _normalize_siret(siret):
    """SIRET with spaces removed; raises ValueError unless empty or 14 digits."""
    siret = re.sub(r"\s", "", siret or "")
    if siret and not re.fullmatch(r"\d{14}", siret):
        raise ValueError(f"SIRET invalide (14 chiffres attendus) : {siret!r}")
    return siret


def _normalize_ids(siren, siret):
    """(siren, siret) normalized; raises ValueError if either is malformed or
    the SIRET doesn't start with the SIREN."""
    siren, siret = _normalize_siren(siren), _normalize_siret(siret)
    if siren and siret and not siret.startswith(siren):
        raise ValueError("le SIRET doit commencer par le SIREN")
    return siren, siret


def update_client(uid, name, address, creditor="", country="", siren="", siret="", tva="", color="", since=""):
    """Update an existing client's editable fields. name/address are
    required; creditor/country/siren/siret/tva/color are optional (blank clears them).
    since (YYYY-MM-DD): date from which the changed BILLED_KEYS apply, the previous
    values being kept for older bills; blank = correction, replaces them everywhere."""
    from packages.database.client import Client

    path = client_file_path(uid)
    if not os.path.isfile(path):
        return {"ok": False, "error": "client introuvable"}

    name = (name or "").strip()
    if not name:
        return {"ok": False, "error": "le nom est requis"}

    address = (address or "").strip()
    if not address:
        return {"ok": False, "error": "l'adresse est requise"}

    try:
        siren, siret = _normalize_ids(siren, siret)
    except ValueError as e:
        return {"ok": False, "error": str(e)}

    try:
        since = datetime.strptime(since.strip(), "%Y-%m-%d") if (since or "").strip() else None
    except ValueError:
        return {"ok": False, "error": f"date invalide (AAAA-MM-JJ attendu) : {since!r}"}

    color = (color or "").strip() or _random_unused_color(exclude_uid=uid)

    # values shown in the form (defaults included), to only write what changed
    client = Client(os.path.basename(path))
    current = {"name": client.name, "address": client.address, "country": client.country,
               "siren": client.siren, "siret": client.siret, "tva": client.tva_number,
               "creditor": client.creditor, "color": client.color}
    new = {"name": name, "address": address, "country": (country or "").strip().upper() or "FR",
           "siren": siren, "siret": siret, "tva": (tva or "").strip(),
           "creditor": (creditor or "").strip(), "color": color}

    lines = _read_lines(path)
    try:
        for key in new:
            old = (current[key] or "").strip()
            if key in ("siren", "siret"):
                old = re.sub(r"\s", "", old)
            if new[key] == old:
                continue
            if since is None or key not in BILLED_KEYS or (key == "address" and _same_address(new[key], old)):
                _correct_key(lines, key, new[key])
            else:
                _change_key(lines, key, new[key], since)
    except ValueError as e:
        return {"ok": False, "error": str(e)}

    _write_lines(path, lines)
    return {"ok": True}


def add_client(uid, name, address, creditor="", country="", siren="", siret="", tva="", color=""):
    """Create a new database/clients/{uid}.cli file. Fails if uid is empty,
    invalid, or a client with that uid already exists."""
    uid = (uid or "").strip()
    if not uid or not re.match(r"^[a-zA-Z0-9_-]+$", uid):
        return {"ok": False, "error": "identifiant invalide (lettres, chiffres, - et _ uniquement)"}

    name = (name or "").strip()
    if not name:
        return {"ok": False, "error": "le nom est requis"}

    address = (address or "").strip()
    if not address:
        return {"ok": False, "error": "l'adresse est requise"}

    path = client_file_path(uid)
    if os.path.isfile(path):
        return {"ok": False, "error": f"un client {uid!r} existe déjà"}

    try:
        siren, siret = _normalize_ids(siren, siret)
    except ValueError as e:
        return {"ok": False, "error": str(e)}

    color = (color or "").strip() or _random_unused_color()

    lines = [f"uid:{uid}", f"name:{name}", f"address:{address}"]
    for key, value in (("creditor", creditor), ("country", country), ("siren", siren), ("siret", siret), ("tva", tva)):
        value = (value or "").strip()
        if value:
            lines.append(f"{key}:{value}")
    lines.append(f"color:{color}")

    os.makedirs(os.path.dirname(path), exist_ok=True)
    _write_lines(path, lines)
    return {"ok": True}

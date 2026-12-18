# CLAUDE.md — compta_python

Headless Python billing tool for a French freelancer (auto-entrepreneur).

Data lives in `database/` at the repo root, but is gitignored — never committed. No personal data goes into git history.
All database files are plain text — quick to write, human-readable.
Backups are manual, via `do_zip_backup.py` (zips `database/` on demand).

---

## Architecture

Personal data lives in `database/` at the repo root (sibling of `runtime/`). It is listed in `.gitignore` so it never enters git history — backup is manual (zip), not git sync. `modules/path.py → Path.getDbPath()` resolves it via `configs.dbPath` (repo root).

```
database/
  infos/        ← autoe.info, rib.info, statics.info, impots.info, {ISO}.info
  clients/      ← {uid}.cli
  projects/     ← {uid}.proj
  tasks/        ← {YYYY-MM}.task
  bills/        ← {projectUid}.bill
  wiring/       ← {*}.wire — received bank transfers, matched to bills
  tva/          ← {YYYY}.tva — TVA declarations actually filed (monthly)
  urssaf/       ← {YYYY}.urssaf — URSSAF declarations actually filed (quarterly)
  creditors/    ← {category}.cred — creditor labels grouped by category
  digital/      ← superpdp.digital — invoices sent to the SUPER PDP plateforme agréée
  calendar/     ← {YYYY-MM}.cal — last Google Calendar fetch of that month (Calendrier page preview)
  statements/   ← *.csv — bank statements read by Statements
  releves/      ← bank statement PDFs (tools/pdf_to_csv.py writes their CSV here)
exports/
  billings/     ← generated HTML, PDF, .dump
  view/         ← generated dashboards (billing.html, wiring.html, tva.html, ...)
```

Repo contains `runtime/` code plus `database/` (gitignored, real data) and `exports/` (generated). `__samples/` has anonymised example data files.

---

## Data format

Plain-text, parsed by `modules/assocs.py → Assoc / AssocEntry`.
The extension depends on the folder, set in `runtime/configs.py → DB_EXTENSIONS` (`.cli`, `.proj`, `.task`, `.bill`, `.info`, `.cred`, `.wire`, `.tva`, `.urssaf`; `.csv` for statements). `Assoc` adds it to the file name, falling back to `.compta` for a type not listed.

Syntax: `key:value` or `key:value,value2,value3`

Each file type lives in its own `database/{type}/` subfolder (matched by `DatabaseType` enum).

### Previous values (history) — clients/, projects/, infos/
A key can be written on one line, or as a block: the current (latest) value under the key, then its previous values, each with the **last day it was valid** (included).
```
address:19 rue de la Boulangerie|93200 Saint-Denis     ← no history

address:
19 rue de la Boulangerie|93200 Saint-Denis             ← current value
20250531=8 rue Jean Nicot|93500 Pantin                 ← valid until 2025-05-31
20231231=...                                           ← valid until 2023-12-31, the one above starts the day after

tva:
FR123...
20250531=                                              ← empty = no value until that date
```
Dates: `YYYYMMDD`, `YYYY-MM-DD`, `YYYYMM` / `YYYY-MM` (→ last day of month) or `YYYY` (→ Dec 31). Any other line under a key that already has its value is an error. A current value starting with `#` or looking like `word:` must stay on the key line (`address:Immeuble: B`).
Works for every key of these three folders (`taux`, `client`, `cotisations`... included) and is the only syntax for dated values: a date on the key line (`taux:2025-01-01=350`, the former "from that date" syntax) is refused with an error.
`Assoc.filterKey(key)` returns the value in effect today, `assoc.at(date).filterKey(key)` the one at a date. The **bill date** decides: `Bill.getClient()` (→ `Client.at()`), `Bill.getInfos(name)` and `Bill.getObjet()` return what the bill must show, for both the PDF and the Factur-X — never read `infos/` directly when rendering a bill.
The Clients page writes these blocks (`tools/client_editor.py`): only changed fields, from the chosen date, or in place with "Simple correction". `creditor` and `color` are not on the invoice and are simply overwritten. `infos/` and project files are edited by hand.

### infos/autoe.info
```
name:André BERLEMONT
job:Développeur indépendant
address:12-14 rue Jean-Jacques Rousseau|93100 MONTREUIL
siren:523989440
tva:FR9523989440
email:...
phone:...
```
`|` in address = line break in HTML output.

### infos/rib.info
```
titulaire:M. André Berlemont
bank:Société Générale
iban:FR76 ...
bic:SOGEFRPP
```

### infos/statics.info
```
dispense:Dispensé d'immatriculation au registre du commerce et des sociétés (RCS) et au répertoire des métiers (RM)
operation:Prestation de services   ← nature de l'opération (facturation électronique / Factur-X, voir documentation/facturx.md) — shown on the PDF, drives BT-23 in the Factur-X XML
```

### infos/{ISO}.info — per-country TVA rate + invoice mention
```
tva:0.2                          ← TVA rate applied on bills for clients of this country
mention:Autoliquidation - TVA due par le preneur, art. 44 Directive 2006/112/CE
```
Filename = ISO 3166-1 alpha-2 country code (`FR.info`, `BE.info`, ...) — not a language code (`EN` is invalid, UK is `GB`).
`Client.country` (from `clients/{uid}.cli`, defaults to `FR` if absent) selects which file applies.
`Bill.getTVA()` uses this file's `tva` if the client's country file exists and defines it. Otherwise: `FR` clients fall back to the project's own `tva:` field (rétrocompatibilité); non-`FR` clients default to `0` (no French TVA — intracommunautaire/hors UE by default, no need to set `tva:` in non-FR country files unless a rate genuinely applies).
`mention` (optional) is rendered on the bill as `{{mention_block}}`, distinct from the fixed `{{dispense}}` notice (RCS/RM registration exemption, always shown regardless of country).

### clients/{uid}.cli
```
uid:darjeeling
name:Darjeeling production
address:...|...
creditor:DARJEELING SARL
country:BE              ← ISO 3166-1 alpha-2, optional, defaults to FR
siren:123456789         ← client's SIREN, optional (9 digits) — shown on the bill (Factur-X mandatory field); if absent, `Client.siren` falls back to the first 9 digits of siret:
siret:12345678900012    ← client's SIRET, optional (14 digits, must start with the SIREN) — only needed for a client billed at a specific establishment
tva:BE1006963829        ← client's own VAT number, optional — shown on the bill if present
eaddress:0208:0123456789 ← e-invoicing address (scheme:value), optional — defaults to 0225:{siren} (or first 9 digits of siret:)
color:#4e79a7           ← optional, hex color used in views (e.g. billing.html pie chart) instead of the auto-assigned palette color
```
`creditor` = label used to match bank statement lines.

### projects/{uid}.proj
```
uid:merlies
name:The Merlies
client:darjeeling        ← must match a client uid
tva:0.2
taux:                    ← daily rate €; just taux:350 if it never changed
350                      ← current rate
20241231=320             ← previous rate, until that date included
20240531=280
color:#ffadad            ← optional, hex color used in views (e.g. view_tasks_calendar.py) instead of the auto-assigned palette color
```
`Project.getTaux(date)` returns the rate in effect at a date (bills use the 1st of each month).
If a bill spans months with different rates, `getHT()` sums per-month; the PDF displays `"280 → 320 € HT"`.
A project can change client over time, with the block syntax (see "Previous values"):
```
client:
autreclient                    ← current client
20250531=darjeeling            ← previous client, until that date included
```
`Project.getClient(date)` returns the Client applicable at that date. `Bill.getClient()` calls it with `bill.start`.
The PDF header uses `bill.getClient()` so the correct client appears per billing period, with its details as of the bill date (see "Previous values").

### tasks/{YYYY-MM}.task
```
# YYYY-MM

DD: projectUid                  ← full day, same as projectUid(1)
DD: projectUid(0.5)             ← fraction of a day in [0, 1] — also (0,5), (1/2), (0)
DD: !projectUid(0.5)            ← "!" = info only: shown in the calendar, never billed
DD: off                         ← non-billable day (never billed, shown in calendar)
DD: off(0.5)                    ← half-day off
DD: OFF vacances                ← starts with the word "off" (any case) = day off; the rest is the reason
DD: projectUid(0.5) | note      ← "|" works like "#": only what is before it is read (task.py → strip_comment())
```
Older forms still read: `DD: projectUid 0.5` and the legacy `projectUid:YYYY-MM-DD[,0.5]`. Full reference: `documentation/tasks.md`.
Parsed by `packages/database/task.py` (`split_task_value()` / `parse_fraction()`, also used by `tools/calendar_export.py` to read and write `.task` lines — the calendar import writes the `uid(0.5)` form).

Time value is a float in [0, 1] representing fraction of an 8h day.

`off` is a reserved uid for non-billable days, excluded from all billing and project totals, shown in blue in `view_tasks_calendar.py`.
Any value starting with the word `off` (any case) is an off day — `task.py → parse_off()` returns its duration and reason (`OFF vacances`, `off(0.5) dentiste`, `off # pont`); the reason is kept in `Task.comment` and shown in the calendar instead of "Congé". A Google Calendar event `OFF vacances` is imported as `DD: off # vacances`.

`!` tasks (`Task.is_info`) go to `Project.info_tasks` instead of `Project.tasks`, so no bill or total ever sees them; `view_tasks_calendar.py` draws them hatched, outside the day/month totals. A Google Calendar event `!project(0,5)` is imported as `!project(0.5)`.

### bills/{projectUid}.bill
```
YYYY-MM-DD:YYYY-MM-DD,YYYY-MM-DD      ← bill date : period start, period end
YYYY-MM-DD:YYYY-MM-DD,YYYY-MM-DD|12   ← day count override (legacy, same as jours:)
YYYY-MM-DD:YYYY-MM,YYYY-MM            ← day can be omitted: start → 1st of month, end → last day of month
forfait:4200                          ← fixed HT amount (skips days × taux)
jours:12                              ← day count override (HT = jours × taux at bill start)
label:Custom prestation label         ← replaces "Prestation x N j" on line items
designation:Subtitle text             ← subtitle above the line items
objet:Other name                      ← replaces the project name in the invoice "objet"
frais:Description,150,2               ← additional line: label, unit price, qty (qty defaults to 1)
```
Multiple bills per file, one block per bill date: option lines apply to the bill header above them. `#` = comment. Parsed by `Project` (bill file loop) and `Bill.injectData()`. The same reminder is shown by the "?" button on Éditer factures (`view_bills_edit.py`) — keep both in sync.

### wiring/{YYYY}.wire — received bank transfers
```
clientUid	YYYY-MM-DD	amountTTC	billFullUid   ← tab-separated, billFullUid optional
clientUid	YYYY-MM-DD	amountTTC	uid1,uid2     ← one transfer paying several bills
```
One line per transfer; `#` = comment. A transfer may pay several bills (comma-separated full UIDs): its amount is split in the listed order — each bill takes what it still owes (TTC minus earlier transfers), the last one takes the rest. `Wiring.payments_by_fuid(db)` does that split; every view uses it to know what each bill received and when. Tab is the separator written by the app (add wire / assign a bill on the Virements page); any whitespace is accepted when reading. Parsed by `packages/database/wiring.py → Wiring`, written by `tools/wire_editor.py`.

### tva/{YYYY}.tva — TVA declarations filed
```
# annee-periode=declaration
2026-1=3880
2026-4=0
```
One line per monthly declaration: `YYYY-M=HT`, where the value is the **HT amount declared** for that month (monthly declarations). The month may be zero-padded (`2026-01`). `0` = déclaration néant: nothing received, but still declared. If a month appears twice, the last line wins. Parsed by `packages/database/declarations.py → TvaDeclarations`.
`view_tva.py` shows the declared HT next to the HT computed from payments received. Each month is marked "✓ déclaré" (any value in the file, even if it differs from the computed HT), "à déclarer" (any past month not declared, including zero months: "néant") or "mois en cours". "Reste à déclarer" = TVA of months not yet declared. Period start/end accept `YYYY-MM-DD`, `YYYY-MM` (→ 1st/last day of month), or `YYYY` (→ Jan 1/Dec 31). The bill date itself (before the `:`) still requires the full `YYYY-MM-DD`.


### urssaf/{YYYY}.urssaf — URSSAF declarations filed
```
# annee-trimestre=declaration (HT déclaré à l'URSSAF)
2026-1=13475            ← T1 = janv-mars (2 = avr-juin, 3 = juil-sept, 4 = oct-déc)
```
Same syntax and rules as `tva/`, with N = quarter (1-4): `YYYY-T=HT`, the HT declared for that quarter (cotisations + CFP + versement libératoire are declared together). Parsed by `declarations.py → UrssafDeclarations` (key `YYYY-Tn`). `view_trimester.py` shows it next to the HT computed per quarter, with the same statuses, and "Reste à déclarer" = charges of quarters not yet declared.
---

### calendar/{YYYY-MM}.cal — last Google Calendar fetch
```
# 2026-05 — Google Calendar, récupéré le 2026-12-06 14:32
2026-05-04	merlies(0,5)       ← date, tab, raw event title
```
Rewritten whole by each "Charger l'aperçu" on the Calendrier page (`tools/calendar_export.py → save_snapshot()`). When the page is generated, `view_tasks_calendar.py` rebuilds the preview of each `.cal` file against the current `.task` files (`build_preview_rows()`), so the Google Calendar section shows the last fetch without going online.

### digital/superpdp.digital — e-invoices sent (facturation électronique)
```
fullUid	superpdpId	sentAt	statusCode	statusText   ← tab-separated, written by the app
```
One line per bill sent; status columns refreshed by "Rafraîchir les statuts". A bill listed here can't be sent again (remove its line by hand to allow it). Written by `tools/einvoice.py`.

The Factur-X is built **in the app** (`tools/einvoice.py`): CII XML (profile EN 16931) from the same Bill values as the PDF + WeasyPrint PDF/A-3b with `factur-x.xml` attached and the Factur-X XMP, written to `exports/digital/`. SUPER PDP (`modules/superpdp.py`, https://www.superpdp.tech/openapi/) only validates (`/validation_reports`), transmits (`/invoices`) and reports statuses. API credentials (`client_id`, `client_secret`) live in `runtime/superpdp.conf`, gitignored and outside `database/` so they never land in a backup zip.


Generated by `Bill.solveFullUid()`:

```
{YYYY-MM}_s{week_number}-{index_within_week}
```

Example: `2026-03_s11-01`

Index is 1-based, zero-padded (`01`, `02`, ...).
Week number = Python `strftime("%W")` (Monday-based, 0-padded).

Export filename: `{fullUID}_{clientUid}_{projectUid}.{ext}`

---

## Entry points

| Script | Purpose |
|--------|---------|
| `app_gui.py` | Desktop app (pywebview) — runs the `view_*.py` pages and their buttons |
| `do_billing.py` | Generate PDFs for the date range set in `settings.conf` |
| `do_report.py` | HTML report listing the bills in `exports/billings/` |
| `do_zip_backup.py` / `do_zip_restore.py` | Zip / restore `database/` |
| `view_*.py` | Generate one `exports/view/*.html` page each |
| `shell_tva.py` | Print HT/TVA/TTC totals per bill |
| `shell_unpaid.py` | Cross-reference bills vs bank statements (WIP) |
| `shell_workdays.py` | Count worked/missing days per month |
| `shell_labels.py` | View data from bank statements |
| `tools/pdf_to_csv.py` | Bank statement PDFs → CSV |
| `view_digital.py` | "Digital" page: build Factur-X, validate and send bills to SUPER PDP |
| `tools/routine_tasks.py` | Pre-generate a year of `.task` files |

Full list in `runtime/map.md`. Run from `runtime/` directory.

---

## Key classes

| Class | File | Role |
|-------|------|------|
| `Database` | `packages/database/database.py` | Singleton loader; call `Database.init_billing()` or `Database.init_all()` |
| `Assoc` | `modules/assocs.py` | Parses a database text file into `AssocEntry[]` |
| `Project` | `packages/database/project.py` | Holds bills, tasks, client ref, daily rate |
| `Bill` | `packages/database/bill.py` | Date range + tasks slice + totals (HT/TVA/TTC) |
| `Task` | `packages/database/task.py` | One work-day entry (project, date, fraction) |
| `Client` | `packages/database/client.py` | Client info, creditor label |
| `Creditor` | `packages/database/creditor.py` | Freelancer's own info |
| `Exporter` | `packages/export/exporter.py` | Orchestrates HTML + PDF export via WeasyPrint |
| `HtmlFormater` | `packages/export/htmlFormater.py` | Builds the invoice HTML string |
| `Path` | `modules/path.py` | Resolves all paths under `database/` (repo root, gitignored) |

---

## Export pipeline

`main_billing.py` → `exportBills(project, range)` → `exportBill(project, bill)`:
1. Resolve `bill.getFullUid()`
2. `generateHtml()` → writes `.html` to `exports/billings/`
3. `HTML(path).write_pdf()` via **WeasyPrint** → writes `.pdf`
4. `export_folders.copy_to("pdf", pdfPath)` copies the PDF to the extra "pdf" folders set on the Sauvegarde page (`modules/export_folders.py`, stored in gitignored `runtime/backup_folders.conf`). Backup zips work the same way with the "zip" group.

CSS is embedded inline from `runtime/css.css`. **Single-page layout — all bills must fit on one page.**

Each bill also generates a `.dump` file (when debugging) containing a markdown summary with: invoice metadata, client/project details, line items per day, and HT/TVA/TTC totals. See `specs/bills_dump.md` for the expected output format.

### PDF content structure (top → bottom)
1. Freelancer name, job title, SIREN, N°TVA, address
2. Client name + address
3. Invoice ID + object (project name)
4. Line items: one row per month — `month year | Prestation x {days} j | {ht} € HT`
5. Totals block: taux journalier, Total HT, TVA (%), Total TTC
6. Invoice date + payment deadline (30 days)
7. Dispense de TVA notice
8. RIB: titulaire, banque, IBAN, BIC

---

## settings.conf / configs.py

User settings live in `runtime/settings.conf` (`key:value`, hand-editable), loaded by `configs.py`:
```
billingRange:2026-05,2026-07   ← [start, end] inclusive, YYYY-MM
creatPdf:true
openBillingFolder:true         ← os.startfile() after export (Windows)
backupBeforeBilling:true       ← zip database/ before generating bills
pause_on_exit:true             ← keep the terminal open after scripts finish
```
`configs.py` also holds `DB_EXTENSIONS` (extension per database folder) and `dbPath` (repo root).

---

## Conventions

- No external DB. No ORM. No framework.
- `DatabaseType` enum values match subfolder names under `database/`.
- `Assoc.has(name, dbType)` to check file existence before loading.
- `Database.instance` is set on construction — used as a global singleton.
- `Bill.verbose`, `Project.verbose`, `Task.verbose` flags for debug prints.
- `configs.is_debugging()` detects debugger attach (writes `.dump` files).
- `change.log` at repo root tracks every change (code or data), grouped by day (`## YYYY-MM-DD` heading, one bullet per change). Append to it whenever a change is made — don't wait to be asked. Write each bullet as a simple, plain-language sentence describing the task achieved (no file names, function names, or technical detail) — readable by a non-technical person.
- Never execute/open the generated pages (`exports/view/*.html`) in a browser or IDE preview tool to test them. Verify changes by reading the code, running the underlying Python directly (e.g. calling an `Api` method or a `view_*.py` script from the CLI), or asking the user to check in the real app.

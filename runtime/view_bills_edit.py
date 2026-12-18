"""
Generate exports/view/bills_edit.html — édition des factures.

Two levels of tabs: years first (bill date, most recent first), then the
projects that have at least one bill dated that year (most recently active that
year first). Each row starts with a "Tous" tab that skips that filter (all
years / all projects, with a Projet column). Each (year, project) tab lists that project's bills of that year
with editable start/end period fields (saved via app_gui.py's
update_bill_range()). The "+" form adds a bill to any project, picked in a
list (add_bill()). Only the period is
editable here — forfait/frais/label overrides stay file-only, edited by hand.
"""

import locale
import sys
import traceback

import configs

def _excepthook(etype, value, tb):
    traceback.print_exception(etype, value, tb)
    if configs.pause_on_exit and not configs.webview_mode: input("\nEntrée pour fermer...")
sys.excepthook = _excepthook

try:
    locale.setlocale(locale.LC_ALL, 'fr_FR')
except locale.Error:
    locale.setlocale(locale.LC_ALL, '')

import os
from datetime import datetime
from html import escape

import configs
from packages.database.database import Database
from packages.database.wiring import Wiring
from modules.layout import render_shell

# ─── load ─────────────────────────────────────────────────────────────────────

db = Database.init_billing()
wiring = Wiring()

# full UIDs of bills that already have at least one wire linked to them --
# those can't be deleted (see tools/bill_editor.py: delete_bill())
linked_fuids = wiring.linked_fuids()

# ─── helpers ──────────────────────────────────────────────────────────────────

def fmt_eur(v):
    return f"{v:,.2f}&nbsp;€".replace(",", " ")

def fmt_days(v):
    return f"{v:g}"

def th(*cols):
    return "<tr>" + "".join(f"<th>{c}</th>" for c in cols) + "</tr>"

# ─── per-(year, project) tab ────────────────────────────────────────────────

def build_project_tab(entries, show_project=False):
    """Table of `entries` -- (project, bill) pairs --, most recent first.
    `show_project` adds a "Projet" column (for the "Tous" project tab)."""
    entries = sorted(entries, key=lambda e: e[1].uid, reverse=True)
    bills = [b for _, b in entries]

    rows = ""
    for p, b in entries:
        fuid = b.getFullUid() or b.uid
        tags = ""
        if b.isForfait():
            tags += '<span class="tag forfait">forfait</span>'
        if b.hasTransactions():
            tags += '<span class="tag">+frais</span>'
        if b.label:
            tags += '<span class="tag label">label</span>'

        client = b.getClient()
        client_name = client.name if client else "?"

        if fuid in linked_fuids:
            delete_btn = ('<button class="delete-btn" disabled '
                          'title="Virement(s) déjà associé(s) : suppression impossible">Supprimer</button>')
        else:
            delete_btn = '<button class="delete-btn" onclick="return deleteBill(this)">Supprimer</button>'

        rows += f"""<tr data-project="{p.uid}" data-bill="{b.uid}">
          <td class="mono">{fuid}</td>
          <td>{b.uid}{tags}</td>
          {f'<td>{escape(p.name)}</td>' if show_project else ''}
          <td>{client_name}</td>
          <td><input type="text" class="range-input start-input" value="{b.start:%Y-%m-%d}"></td>
          <td><input type="text" class="range-input end-input" value="{b.end:%Y-%m-%d}"></td>
          <td class="num">{fmt_days(b.countDays())}&nbsp;j</td>
          <td class="num">{fmt_eur(b.getHT())}</td>
          <td class="num">{fmt_eur(b.getTTC())}</td>
          <td class="actions">
            <button class="save-btn" onclick="return saveBillRange(this)">Enregistrer</button>
            <button class="pdf-btn" onclick="return generateBillPdf(this)">PDF</button>
            <button class="source-btn" onclick="return openBillFile(this)" title="Ouvre {p.uid}.bill, le fichier source des factures de ce projet">Source</button>
            {delete_btn}
            <span class="row-status"></span>
          </td>
        </tr>"""

    # column totals -- .total-row stays pinned at the bottom when sorting (modules/layout.py)
    if bills:
        rows += f"""<tr class="total-row">
          <td>Total</td>
          <td colspan="{5 if show_project else 4}">{len(bills)} facture{'s' if len(bills) > 1 else ''}</td>
          <td class="num">{fmt_days(sum(b.countDays() for b in bills))}&nbsp;j</td>
          <td class="num">{fmt_eur(sum(b.getHT() for b in bills))}</td>
          <td class="num">{fmt_eur(sum(b.getTTC() for b in bills))}</td>
          <td></td>
        </tr>"""

    cols = ["ID", "Date facture"] + (["Projet"] if show_project else []) + ["Client", "Début", "Fin", "Jours", "HT", "TTC", ""]
    table_html = f"""
    <table data-default-sort="1:desc">
      <thead>{th(*cols)}</thead>
      <tbody>{rows or f'<tr><td colspan="{len(cols)}" class="empty">Aucune facture</td></tr>'}</tbody>
    </table>"""

    return table_html

# ─── build tabs ───────────────────────────────────────────────────────────────

def bill_date(b):
    return datetime.strptime(b.uid, "%Y-%m-%d")

def last_activity(p, year=None):
    """Most recent date among the project's tasks and bill dates (limited to
    `year` when given), None if there is none."""
    dates = [t.date for t in p.tasks] + [bill_date(b) for b in p.bills]
    if year is not None:
        dates = [d for d in dates if d.year == year]
    return max(dates, default=None)

def by_activity(projects, year=None):
    """Most recently active first; ties and projects with no activity by name."""
    out = sorted(projects, key=lambda p: p.name)
    out.sort(key=lambda p: last_activity(p, year) or datetime.min, reverse=True)
    return out

# years that have at least one bill (bill date), most recent first
years = sorted({bill_date(b).year for p in db.projects for b in p.bills}, reverse=True)

# "Tous" on each row of tabs = no filter on that row: key "all" for the years,
# ALL_PROJECTS for the projects (a project uid can't start with "_")
ALL_PROJECTS = "_all"

years_nav = ""
projects_navs = ""
tabs_content = ""
# "Tous" first, then the years; the most recent year stays selected by default
for yi, year in enumerate((["all"] + years) if years else []):
    in_year = (lambda b: True) if year == "all" else (lambda b, y=year: bill_date(b).year == y)
    year_active = "active" if yi == 1 else ""
    year_label = "Tous" if year == "all" else year
    years_nav += f'<button class="year-btn {year_active}" onclick="showYear(\'{year}\')" id="year-btn-{year}">{year_label}</button>'

    year_projects = by_activity([p for p in db.projects if any(in_year(b) for b in p.bills)],
                                None if year == "all" else year)
    nav = ""
    # "Tous" first, then the projects; the most active project stays selected by default
    for pi, p in enumerate([None] + year_projects):
        puid = ALL_PROJECTS if p is None else p.uid
        tid = f"tab-{year}-{puid}"
        active = "active" if yi == 1 and pi == 1 else ""
        projects = year_projects if p is None else [p]
        entries = [(q, b) for q in projects for b in q.bills if in_year(b)]
        label = "Tous" if p is None else escape(p.name)
        nav += f'<button class="tab-btn {active}" onclick="showTab(\'{tid}\')" id="btn-{tid}">{label}</button>'
        tabs_content += (f'<div class="tab-panel {active}" id="{tid}" data-year="{year}" data-project="{puid}">'
                         f'{build_project_tab(entries, show_project=p is None)}</div>')
    projects_navs += f'<div class="tabs-nav projects-nav {year_active}" id="projects-nav-{year}">{nav}</div>'

if not years:
    tabs_content = '<p class="empty">Aucune facture — ajoutez-en une avec le bouton +.</p>'

# "+" form: every project, most recently active first (incl. those without bills)
all_projects = by_activity(db.projects)
project_options = "".join(f'<option value="{p.uid}">{escape(p.name)}</option>' for p in all_projects)

# ─── assemble ─────────────────────────────────────────────────────────────────

generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

RELOAD_SCRIPT = """
async function reloadAfterEdit() {
  if (!(window.pywebview && window.pywebview.api)) return;
  document.body.style.cursor = 'wait';
  try { await window.pywebview.api.run('bills_edit.html'); } catch (e) {}
  window.location.reload();
}

async function saveBillRange(btn) {
  const row = btn.closest('tr');
  const status = row.querySelector('.row-status');
  if (!(window.pywebview && window.pywebview.api)) {
    status.textContent = "Indisponible en dehors de l'application.";
    return false;
  }
  const projectUid = row.dataset.project;
  const billUid = row.dataset.bill;
  const start = row.querySelector('.start-input').value.trim();
  const end = row.querySelector('.end-input').value.trim();
  if (!start || !end) {
    status.textContent = 'Début et fin sont requis.';
    status.className = 'row-status err';
    return false;
  }
  btn.disabled = true;
  status.textContent = '';
  status.className = 'row-status';
  const result = await window.pywebview.api.update_bill_range(projectUid, billUid, start, end);
  btn.disabled = false;
  if (result && result.ok) {
    status.textContent = 'Enregistré ✓';
    status.className = 'row-status ok';
    await reloadAfterEdit();
  } else {
    status.textContent = 'Erreur : ' + (result && result.error || '?');
    status.className = 'row-status err';
  }
  return false;
}

async function openBillFile(btn) {
  const row = btn.closest('tr');
  const status = row.querySelector('.row-status');
  if (!(window.pywebview && window.pywebview.api)) {
    status.textContent = "Indisponible en dehors de l'application.";
    return false;
  }
  const result = await window.pywebview.api.open_bill_file(row.dataset.project);
  if (!(result && result.ok)) {
    status.textContent = 'Erreur : ' + (result && result.error || '?');
    status.className = 'row-status err';
  }
  return false;
}

function openPdfFolder() {
  if (window.pywebview && window.pywebview.api) window.pywebview.api.open_export_folder('pdf');
  return false;
}

async function generateBillPdf(btn) {
  const row = btn.closest('tr');
  const status = row.querySelector('.row-status');
  if (!(window.pywebview && window.pywebview.api)) {
    status.textContent = "Indisponible en dehors de l'application.";
    return false;
  }
  const projectUid = row.dataset.project;
  const billUid = row.dataset.bill;
  btn.disabled = true;
  status.textContent = 'Génération…';
  status.className = 'row-status';
  const result = await window.pywebview.api.generate_bill_pdf(projectUid, billUid);
  btn.disabled = false;
  if (result && result.ok) {
    const copied = (result.copied || []).length, failed = result.failed || [];
    let msg = 'PDF généré ✓';
    if (copied + failed.length) msg += ', copié dans ' + copied + '/' + (copied + failed.length) + ' dossier(s)';
    if (failed.length) msg += ' — échec : ' + failed.map(f => f.folder + ' (' + f.error + ')').join(', ');
    status.textContent = msg;
    status.className = 'row-status ' + (failed.length ? 'err' : 'ok');
  } else {
    status.textContent = 'Erreur : ' + (result && result.error || '?');
    status.className = 'row-status err';
  }
  return false;
}

async function deleteBill(btn) {
  const row = btn.closest('tr');
  const status = row.querySelector('.row-status');
  if (!(window.pywebview && window.pywebview.api)) {
    status.textContent = "Indisponible en dehors de l'application.";
    return false;
  }
  const projectUid = row.dataset.project;
  const billUid = row.dataset.bill;
  if (!confirm('Supprimer la facture ' + billUid + ' ?\\n\\nCette action est irréversible.')) {
    return false;
  }
  btn.disabled = true;
  status.textContent = '';
  status.className = 'row-status';
  const result = await window.pywebview.api.delete_bill(projectUid, billUid);
  btn.disabled = false;
  if (result && result.ok) {
    status.textContent = 'Supprimée ✓';
    status.className = 'row-status ok';
    await reloadAfterEdit();
  } else {
    status.textContent = 'Erreur : ' + (result && result.error || '?');
    status.className = 'row-status err';
  }
  return false;
}

function openAddBillModal() {
  const overlay = document.getElementById('add-bill-overlay');
  const status = document.getElementById('add-bill-status');
  const select = document.getElementById('add-bill-project');
  if (currentProjectUid && currentProjectUid !== '_all') select.value = currentProjectUid;
  document.getElementById('add-bill-date').value = '';
  document.getElementById('add-bill-start').value = '';
  document.getElementById('add-bill-end').value = '';
  status.textContent = '';
  status.className = 'add-status';
  overlay.hidden = false;
  document.getElementById('add-bill-date').focus();
  return false;
}

function closeAddBillModal() {
  document.getElementById('add-bill-overlay').hidden = true;
  return false;
}

function onOverlayClick(event) {
  if (event.target.id === 'add-bill-overlay') closeAddBillModal();
  return false;
}

function openHelpModal() {
  document.getElementById('help-overlay').hidden = false;
  return false;
}

function closeHelpModal() {
  document.getElementById('help-overlay').hidden = true;
  return false;
}

function onHelpOverlayClick(event) {
  if (event.target.id === 'help-overlay') closeHelpModal();
  return false;
}

document.addEventListener('keydown', function (event) {
  if (event.key !== 'Escape') return;
  if (!document.getElementById('add-bill-overlay').hidden) closeAddBillModal();
  if (!document.getElementById('help-overlay').hidden) closeHelpModal();
});

async function submitAddBill(btn) {
  const status = document.getElementById('add-bill-status');
  if (!(window.pywebview && window.pywebview.api)) {
    status.textContent = "Indisponible en dehors de l'application.";
    status.className = 'add-status err';
    return false;
  }
  const projectUid = document.getElementById('add-bill-project').value;
  const date  = document.getElementById('add-bill-date').value.trim();
  const start = document.getElementById('add-bill-start').value.trim();
  const end   = document.getElementById('add-bill-end').value.trim();
  if (!projectUid || !date || !start || !end) {
    status.textContent = 'Tous les champs sont requis.';
    status.className = 'add-status err';
    return false;
  }
  btn.disabled = true;
  status.textContent = '';
  status.className = 'add-status';
  const result = await window.pywebview.api.add_bill(projectUid, date, start, end);
  btn.disabled = false;
  if (result && result.ok) {
    status.textContent = 'Facture ajoutée ✓';
    status.className = 'add-status ok';
    // reopen on the new bill's year + project after the reload
    rememberSelection(date.slice(0, 4), projectUid);
    await reloadAfterEdit();
  } else {
    status.textContent = 'Erreur : ' + (result && result.error || '?');
    status.className = 'add-status err';
  }
  return false;
}
"""

page_style = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: system-ui, sans-serif; font-size: 14px; background: #f5f5f5; color: #222; }
  h1 { font-size: 20px; font-weight: 700; margin-bottom: 4px; }
  .meta { color: #888; font-size: 12px; margin-bottom: 24px; }
  .page-head { display: flex; align-items: center; gap: 12px; margin-bottom: 4px; }
  .page-head h1 { margin-bottom: 0; }
  .folder-btn { margin-left: auto; padding: 6px 14px; border: 1px solid #ddd; border-radius: 14px;
                 background: #fff; cursor: pointer; font-size: 12px; font-weight: 600; color: #333; }
  .folder-btn:hover { background: #f0f0f0; }

  /* tabs */
  .tabs-nav { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 24px; }
  .tab-btn { padding: 7px 16px; border: 1px solid #ddd; border-radius: 20px;
              background: #fff; cursor: pointer; font-size: 13px; font-weight: 500;
              color: #555; transition: background .15s, color .15s; }
  .tab-btn:hover { background: #f0f0f0; }
  .tab-btn.active { background: #222; color: #fff; border-color: #222; }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }
  .projects-nav { display: none; }
  .projects-nav.active { display: flex; }
  .years-nav { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 12px; }
  .year-btn { padding: 7px 16px; border: none; border-radius: 6px; background: #e8e8e8;
               cursor: pointer; font-size: 13px; font-weight: 600; color: #555; font-family: inherit; }
  .year-btn:hover { background: #ddd; }
  .year-btn.active { background: #222; color: #fff; }

  /* table */
  table { width: 100%; border-collapse: collapse; background: #fff;
            border-radius: 8px; overflow: hidden;
            box-shadow: 0 1px 3px rgba(0,0,0,.07); margin-bottom: 24px; }
  th { background: #f0f0f0; text-align: left; padding: 7px 12px;
        font-size: 10px; text-transform: uppercase; letter-spacing: .05em; color: #888; }
  td { padding: 7px 12px; border-top: 1px solid #f0f0f0; vertical-align: middle; }
  tr:hover td { background: #fafafa; }
  .num { text-align: left; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .mono { font-family: monospace; font-size: 12px; color: #777; }
  .empty { color: #bbb; font-style: italic; }
  .total-row td { font-weight: 600; background: #f7f7f7; border-top: 2px solid #e0e0e0; }
  .tag { font-size: 10px; background: #e8f0fe; color: #3367d6;
          border-radius: 4px; padding: 2px 6px; margin-left: 6px; white-space: nowrap; }
  .tag.forfait { background: #fce8b2; color: #b06000; }
  .tag.label { background: #e6f4ea; color: #2e7d32; }

  .range-input { width: 100px; padding: 5px 8px; border: 1px solid #ddd; border-radius: 5px;
                  font-size: 13px; font-family: inherit; }
  .range-input:focus { outline: none; border-color: #888; }

  .actions { display: flex; align-items: center; gap: 8px; white-space: nowrap; }
  .save-btn { padding: 6px 14px; border: none; border-radius: 14px;
               background: #222; color: #fff; cursor: pointer; font-size: 12px; font-weight: 600; }
  .save-btn:hover { background: #444; }
  .save-btn:disabled { opacity: .5; cursor: default; }
  .pdf-btn { padding: 6px 14px; border: none; border-radius: 14px;
              background: #3367d6; color: #fff; cursor: pointer; font-size: 12px; font-weight: 600; }
  .pdf-btn:hover { background: #2851ad; }
  .pdf-btn:disabled { opacity: .5; cursor: default; }
  .source-btn { padding: 5px 13px; border: 1px solid #ddd; border-radius: 14px;
                 background: #fff; color: #333; cursor: pointer; font-size: 12px; font-weight: 600; }
  .source-btn:hover { background: #f0f0f0; }
  .delete-btn { padding: 6px 14px; border: none; border-radius: 14px;
                 background: #c62828; color: #fff; cursor: pointer; font-size: 12px; font-weight: 600; }
  .delete-btn:hover { background: #a01f1f; }
  .delete-btn:disabled { opacity: .35; cursor: not-allowed; background: #999; }
  .row-status, .add-status { font-size: 12px; }
  .row-status.ok, .add-status.ok { color: #2e7d32; font-weight: 600; }
  .row-status.err, .add-status.err { color: #c62828; font-weight: 600; }

  /* floating "add bill" button */
  .fab { position: fixed; bottom: 32px; right: 32px; width: 56px; height: 56px;
          border-radius: 50%; border: none; background: #2e7d32; color: #fff;
          font-size: 28px; line-height: 1; cursor: pointer;
          box-shadow: 0 3px 10px rgba(0,0,0,.25); display: flex;
          align-items: center; justify-content: center; z-index: 900; }
  .fab:hover { background: #256428; }
  /* "?" syntax help, left of the "+" */
  .fab-help { right: 100px; background: #fff; color: #555; border: 1px solid #ddd;
               font-size: 24px; font-weight: 700; }
  .fab-help:hover { background: #f0f0f0; }

  /* add-bill overlay + modal */
  .overlay { position: fixed; inset: 0; background: rgba(0,0,0,.4);
              display: flex; align-items: center; justify-content: center; z-index: 1500; }
  .overlay[hidden] { display: none; }
  .modal { background: #fff; border-radius: 10px; padding: 24px 28px;
            width: 320px; box-shadow: 0 10px 30px rgba(0,0,0,.2);
            display: flex; flex-direction: column; gap: 14px; }
  .modal h3 { font-size: 15px; font-weight: 700; color: #333; }
  .modal label { display: flex; flex-direction: column; gap: 5px; font-size: 11px;
                  color: #888; text-transform: uppercase; letter-spacing: .04em; }
  .modal input { padding: 7px 9px; border: 1px solid #ddd; border-radius: 5px;
                  font-size: 13px; font-family: inherit; }
  .modal input:focus { outline: none; border-color: #888; }
  .modal select { padding: 7px 9px; border: 1px solid #ddd; border-radius: 5px; background: #fff;
                   font-size: 13px; font-family: inherit; color: #222; text-transform: none; }
  .modal select:focus { outline: none; border-color: #888; }
  .modal-actions { display: flex; justify-content: flex-end; gap: 10px; }
  .modal-actions button { padding: 7px 16px; border: none; border-radius: 20px;
                            cursor: pointer; font-size: 12px; font-weight: 600; }
  .modal-cancel { background: #eee; color: #555; }
  .modal-cancel:hover { background: #ddd; }
  .modal-submit { background: #2e7d32; color: #fff; }
  .modal-submit:hover { background: #256428; }
  .modal-submit:disabled { opacity: .5; cursor: default; }

  /* syntax help modal */
  .modal.modal-wide { width: 680px; max-width: calc(100vw - 32px); }
  .help-text { font-size: 13px; color: #555; line-height: 1.5; }
  .help-text code { background: #f0f0f0; border-radius: 3px; padding: 1px 4px; font-size: 12px; }
  .help-code { background: #f7f7f7; border: 1px solid #eee; border-radius: 6px; padding: 12px 14px;
                font-family: monospace; font-size: 12px; line-height: 1.6; color: #222;
                overflow-x: auto; white-space: pre; }
  .help-code .c { color: #999; }
"""

body_content = f"""
<div class="page-head">
  <h1>Éditer les factures</h1>
  <button class="folder-btn" onclick="return openPdfFolder()" title="Ouvre exports/billings/, où les PDF des factures sont générés">Dossier des PDF</button>
</div>
<div class="meta">Généré le {generated_at} — les dates acceptent AAAA-MM-JJ, AAAA-MM ou AAAA</div>

<div class="years-nav">{years_nav}</div>
{projects_navs}

{tabs_content}

<button id="help-fab" class="fab fab-help" onclick="return openHelpModal()" title="Syntaxe du fichier source des factures">?</button>
<button id="add-bill-fab" class="fab" onclick="return openAddBillModal()" title="Ajouter une facture">+</button>

<div id="help-overlay" class="overlay" onclick="return onHelpOverlayClick(event)" hidden>
  <div class="modal modal-wide">
    <h3>Syntaxe du fichier source (.bill)</h3>
    <p class="help-text">Une facture commence par une ligne d'en-tête ; les lignes qui suivent s'appliquent
      à cette facture jusqu'à la suivante. <code>#</code> en début de ligne = commentaire.</p>
<pre class="help-code"><span class="c"># en-tête : date facture : début, fin</span>
2026-03-31:2026-03-01,2026-03-31
<span class="c"># début / fin en AAAA-MM (1er / dernier jour du mois) ou AAAA</span>
2026-03-31:2026-03,2026-03
<span class="c"># |N en fin d'en-tête : nombre de jours imposé (au lieu des tâches)</span>
2026-03-31:2026-03,2026-03|12

<span class="c"># options (sous l'en-tête, toutes facultatives)</span>
forfait:4200                  <span class="c">montant HT fixe (ignore jours × taux)</span>
jours:12                      <span class="c">nombre de jours imposé (comme |N)</span>
label:Développement           <span class="c">remplace « Prestation x N j » sur les lignes</span>
designation:Sous-titre        <span class="c">sous-titre au-dessus des lignes</span>
objet:Autre nom               <span class="c">remplace le nom du projet dans l'objet</span>
frais:Déplacement,150,2       <span class="c">ligne en plus : libellé, prix unitaire, quantité</span></pre>
    <p class="help-text">La date de facture (avant le <code>:</code>) doit être complète : AAAA-MM-JJ.
      Pour <code>frais</code>, la quantité vaut 1 si elle est omise.</p>
    <div class="modal-actions">
      <button class="modal-cancel" onclick="return closeHelpModal()">Fermer</button>
    </div>
  </div>
</div>

<div id="add-bill-overlay" class="overlay" onclick="return onOverlayClick(event)" hidden>
  <div class="modal">
    <h3>Ajouter une facture</h3>
    <label>Projet
      <select id="add-bill-project">{project_options}</select>
    </label>
    <label>Date facture
      <input type="text" id="add-bill-date" placeholder="AAAA-MM-JJ">
    </label>
    <label>Début
      <input type="text" id="add-bill-start" placeholder="AAAA-MM-JJ">
    </label>
    <label>Fin
      <input type="text" id="add-bill-end" placeholder="AAAA-MM-JJ">
    </label>
    <div class="modal-actions">
      <span id="add-bill-status" class="add-status"></span>
      <button class="modal-cancel" onclick="return closeAddBillModal()">Annuler</button>
      <button class="modal-submit" onclick="return submitAddBill(this)">Ajouter</button>
    </div>
  </div>
</div>

<script>{RELOAD_SCRIPT}</script>

<script>
let currentProjectUid = "";

// selected year + project survive the reload that follows a save / delete / add
const SELECTION_KEY = 'bills_edit::selection';
function rememberSelection(year, projectUid) {{
  try {{ sessionStorage.setItem(SELECTION_KEY, JSON.stringify({{ year: String(year), project: projectUid }})); }} catch (e) {{}}
}}

function showYear(year) {{
  const nav = document.getElementById('projects-nav-' + year);
  if (!nav) return;
  document.querySelectorAll('.year-btn').forEach(el => el.classList.remove('active'));
  document.querySelectorAll('.projects-nav').forEach(el => el.classList.remove('active'));
  document.getElementById('year-btn-' + year).classList.add('active');
  nav.classList.add('active');
  // keep the same project (or "Tous") when it also has bills that year, else "Tous"
  const same = document.getElementById('tab-' + year + '-' + currentProjectUid);
  const first = nav.querySelector('.tab-btn');
  if (same) showTab(same.id);
  else if (first) showTab(first.id.slice(4));  // "btn-tab-..." -> "tab-..."
}}

function showTab(id) {{
  document.querySelectorAll('.tab-panel').forEach(el => el.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));
  const panel = document.getElementById(id);
  panel.classList.add('active');
  document.getElementById('btn-' + id).classList.add('active');
  currentProjectUid = panel.dataset.project;
  rememberSelection(panel.dataset.year, currentProjectUid);
}}

(function restoreSelection() {{
  let saved = null;
  try {{ saved = JSON.parse(sessionStorage.getItem(SELECTION_KEY)); }} catch (e) {{}}
  const active = document.querySelector('.tab-panel.active');
  if (active) currentProjectUid = active.dataset.project;
  if (saved && document.getElementById('projects-nav-' + saved.year)) {{
    currentProjectUid = saved.project || currentProjectUid;
    showYear(saved.year);
  }}
}})();
</script>
"""

html = render_shell("Éditer les factures", "bills_edit.html", body_content, page_style)

# ─── write ────────────────────────────────────────────────────────────────────

out_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "exports", "view"))
os.makedirs(out_dir, exist_ok=True)
out_path = os.path.join(out_dir, "bills_edit.html")

with open(out_path, "w", encoding="utf-8") as f:
    f.write(html)

print(f"\n── bills_edit ──")
print(f"années   : {len(years)}")
print(f"projets  : {len(db.projects)}")
print(f"factures : {sum(len(p.bills) for p in db.projects)}")
print(f"\nview @ {out_path}")

if hasattr(os, "startfile") and not configs.webview_mode:
    os.startfile(os.path.normpath(out_path))

if configs.pause_on_exit and not configs.webview_mode: input("\nEntrée pour fermer...")

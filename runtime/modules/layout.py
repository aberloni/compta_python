"""
Shared page shell for exports/view/*.html.

Every view_*.py script still builds its own body content and its own
page-specific CSS (tabs, calendar grid, whatever that page needs) — this
module only wraps that content with a nav header (links to every generated
page, plus an auto-refresh toggle) and a footer, so pages generated
independently can navigate to one another once opened in the webview (or a
plain browser).

Nav clicks go through navigateTo() below. Inside the webview (app_gui.py
injects a `pywebview.api`), that calls back into Python: when auto-refresh is
ON (default) it re-runs the target page's view_*.py before showing it; when
OFF it shows the last generated file as-is, only running the script if that
file doesn't exist yet. Opened as a plain file outside the webview (no
`pywebview.api` present), links just fall back to a normal navigation to the
last generated file.

Every <table> with a <thead>/<tbody> is made sortable automatically (see
SORT_SCRIPT): clicking a header sorts it in its natural direction, clicking
again reverses, `.total-row` rows always stay pinned at the bottom. The natural
direction of a date column (YYYY-MM-DD, YYYY-MM, YYYY-Tn or a bare year) is
newest first; any other column sorts ascending. Rows with no date in a date
column always go last. A table can declare which column it opens sorted by via
`<table data-default-sort="colIndex:desc">` (dir is "asc" or "desc", 0-based
column index) — but as soon as a viewer clicks any header in that table, their
choice of column is remembered (per page, per table, in localStorage) and takes
over on the next page open, in that column's natural direction, overriding
data-default-sort.
"""

from html import escape

from modules import backup_state

# (filename, nav label, generating script, is_edit) — filename must match what
# each view_*.py writes under exports/view/; script is the file app_gui.py
# runs to (re)generate it. Order here is the order shown in each nav group.
# is_edit splits the nav into two groups (consultation pages, then edit
# pages), separated by a divider — see render_shell().
PAGES = [
    ("homepage.html",       "Accueil",         "view_homepage.py",      False),
    ("billing.html",        "Facturation",     "view_billing.py",       False),
    ("tva.html",            "TVA",             "view_tva.py",           False),
    ("trimester.html",      "Trimestres",      "view_trimester.py",     False),
    ("tasks.html",          "Tâches",          "view_tasks.py",         False),
    ("tasks_calendar.html", "Calendrier",      "view_tasks_calendar.py", False),
    ("projects.html",       "Projets",         "view_projects.py",      False),
    ("clients.html",        "Clients",         "view_clients.py",       True),
    ("bills_edit.html",     "Éditer factures", "view_bills_edit.py",    True),
    ("wiring.html",         "Virements",       "view_wiring.py",        True),
    ("digital.html",        "Digital",         "view_digital.py",       True),
    ("backups.html",        "Sauvegarde",      "view_backups.py",       True),
]

NAV_CSS = """
  body { padding: 0 !important; margin: 0 !important; }
  .app-shell { display: flex; min-height: 100vh; align-items: stretch; }
  .app-nav { display: flex; flex-direction: column; gap: 4px; flex-shrink: 0;
             width: 190px; padding: 16px 10px; background: #1c1c1c;
             position: sticky; top: 0; align-self: flex-start; height: 100vh;
             overflow-y: auto; box-sizing: border-box; z-index: 1000; }
  .app-logo { display: flex; align-items: center; gap: 10px; padding: 8px 12px;
              margin-bottom: 8px; border-radius: 6px; text-decoration: none;
              cursor: pointer; transition: background .15s; }
  .app-logo:hover { background: #333; }
  .app-logo.active { background: #fff; }
  .app-logo svg { flex-shrink: 0; }
  .app-logo-text { color: #fff; font-size: 16px; font-weight: 600; letter-spacing: .3px; }
  .app-logo.active .app-logo-text { color: #1c1c1c; }
  .app-nav a { display: block; color: #aaa; text-decoration: none; font-size: 13px;
               padding: 9px 12px; border-radius: 6px;
               transition: background .15s, color .15s; }
  .app-nav a:hover { background: #333; color: #fff; }
  .app-nav a.active { background: #fff; color: #1c1c1c; font-weight: 600; }
  .app-nav .nav-spacer { flex: 1; }
  .nav-separator { height: 1px; background: #3a3a3a; margin: 8px 4px; }
  .icon-row { display: flex; flex-direction: row; gap: 4px; }
  .icon-toggle { background: none; border: none; color: #888;
                 display: flex; align-items: center; justify-content: center;
                 padding: 8px 10px; border-radius: 6px; flex: 1;
                 box-sizing: border-box;
                 cursor: pointer; transition: background .15s, color .15s; }
  .icon-toggle:hover { background: #333; color: #fff; }
  .icon-toggle.active { color: #4caf50; }
  .app-main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .app-body { flex: 1; padding: 24px 32px; }
  .app-footer { padding: 16px 32px; color: #aaa; font-size: 11px;
                text-align: center; border-top: 1px solid #e5e5e5; margin-top: 40px; }
  .app-footer-extra { margin-top: 4px; color: #888; }
  .error-banner { display: none; background: #c62828; color: #fff;
                  padding: 10px 24px; font-size: 13px; font-weight: 600; }

  /* sortable table headers (see SORT_SCRIPT) */
  th.sortable-th { cursor: pointer; user-select: none; }
  th.sortable-th:hover { color: #444; }
  th.sortable-th .sort-arrow { display: inline-block; margin-left: 4px; font-size: 9px; opacity: .35; }
  th.sortable-th .sort-arrow::after { content: '▲▼'; }
  th.sortable-th.sort-asc .sort-arrow, th.sortable-th.sort-desc .sort-arrow { opacity: 1; }
  th.sortable-th.sort-asc .sort-arrow::after { content: '▲'; }
  th.sortable-th.sort-desc .sort-arrow::after { content: '▼'; }

"""

SORT_SCRIPT = """
function sortStorageKey(tableIndex) {
  return 'sortCol::' + location.pathname + '::' + tableIndex;
}

function initSortableTables() {
  document.querySelectorAll('table').forEach(function (table, tableIndex) {
    const thead = table.querySelector('thead');
    const tbody = table.querySelector('tbody');
    if (!thead || !tbody) return;
    const headerRow = thead.querySelector('tr');
    if (!headerRow) return;
    const headers = Array.from(headerRow.children);
    headers.forEach(function (th, colIndex) {
      th.classList.add('sortable-th');
      const arrow = document.createElement('span');
      arrow.className = 'sort-arrow';
      th.appendChild(arrow);
      th.addEventListener('click', function () {
        sortTableByColumn(tbody, colIndex, headers, th);
        try { localStorage.setItem(sortStorageKey(tableIndex), String(colIndex)); } catch (e) {}
      });
    });

    // initial sort on page open: remembered column (in its natural direction,
    // newest first for dates) takes priority over the page's declared default
    // (data-default-sort="col:dir")
    let initCol = null, initDir = 1;
    let remembered = null;
    try { remembered = localStorage.getItem(sortStorageKey(tableIndex)); } catch (e) {}
    if (remembered !== null && headers[parseInt(remembered, 10)]) {
      initCol = parseInt(remembered, 10);
      initDir = naturalDir(tbody, initCol);
    } else if (table.dataset.defaultSort) {
      const parts = table.dataset.defaultSort.split(':');
      const col = parseInt(parts[0], 10);
      if (headers[col]) {
        initCol = col;
        initDir = parts[1] === 'desc' ? -1 : 1;
      }
    }
    if (initCol !== null) {
      sortTableByColumn(tbody, initCol, headers, headers[initCol], initDir);
    }
  });
}

// a date-like value, compared as text: YYYY-MM-DD, YYYY-MM, YYYY-Tn
// (trimester) or a cell holding only a year
function extractDate(text) {
  const m = text.match(/\\d{4}-(?:\\d{2}(?:-\\d{2})?|T\\d)/);
  if (m) return m[0];
  return /^\\d{4}$/.test(text) ? text : null;
}

// natural direction of a column: newest first (-1) when it holds dates,
// ascending (1) otherwise
function naturalDir(tbody, colIndex) {
  const isDate = Array.from(tbody.querySelectorAll('tr')).some(function (r) {
    if (r.classList.contains('total-row') || r.querySelector('td[colspan]')) return false;
    const c = r.children[colIndex];
    return c && extractDate(c.textContent.trim()) !== null;
  });
  return isDate ? -1 : 1;
}

function extractNumber(text) {
  const m = text.match(/-?\\d{1,3}(?:[ \\u00A0]\\d{3})*(?:[.,]\\d+)?/);
  if (!m) return null;
  let s = m[0].replace(/[ \\u00A0]/g, '');
  if (s.includes(',')) s = s.replace(',', '.');
  const n = parseFloat(s);
  return isNaN(n) ? null : n;
}

function sortTableByColumn(tbody, colIndex, headers, clickedTh, forcedDir) {
  const allRows = Array.from(tbody.querySelectorAll('tr'));
  const pinnedRows = allRows.filter(r => r.classList.contains('total-row'));
  const otherRows  = allRows.filter(r => !r.classList.contains('total-row') && r.querySelector('td[colspan]'));
  const sortableRows = allRows.filter(r => !r.classList.contains('total-row') && !r.querySelector('td[colspan]'));

  // first click on a column: its natural direction; next clicks: reverse
  const dir = forcedDir
    || (clickedTh.classList.contains('sort-asc') ? -1
      : clickedTh.classList.contains('sort-desc') ? 1
      : naturalDir(tbody, colIndex));

  headers.forEach(h => h.classList.remove('sort-asc', 'sort-desc'));
  clickedTh.classList.add(dir === 1 ? 'sort-asc' : 'sort-desc');

  sortableRows.sort(function (r1, r2) {
    const c1 = r1.children[colIndex], c2 = r2.children[colIndex];
    if (!c1 || !c2) return 0;
    const t1 = c1.textContent.trim(), t2 = c2.textContent.trim();
    const d1 = extractDate(t1), d2 = extractDate(t2);
    if (d1 !== null && d2 !== null) {
      // same date (e.g. two bills of one month): finer order from the full text
      if (d1 === d2) return dir * t1.localeCompare(t2, 'fr', { numeric: true, sensitivity: 'base' });
      return dir * d1.localeCompare(d2);
    }
    // no date in a date column ("—"): always last, whatever the direction
    if (d1 !== null || d2 !== null) return d1 === null ? 1 : -1;
    const n1 = extractNumber(t1), n2 = extractNumber(t2);
    if (n1 !== null && n2 !== null) return dir * (n1 - n2);
    return dir * t1.localeCompare(t2, 'fr', { numeric: true, sensitivity: 'base' });
  });

  sortableRows.concat(otherRows, pinnedRows).forEach(r => tbody.appendChild(r));
}
"""

APP_LOGO_SVG = """<svg width="28" height="28" viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg">
  <rect x="0" y="0" width="200" height="200" rx="42" fill="#1c1c1c"/>
  <g transform="translate(38,38)" fill="#e8e8e8" opacity="0.9">
    <circle r="8"/>
    <rect x="-2" y="-14" width="4" height="6" rx="1"/>
    <rect x="-2" y="-14" width="4" height="6" rx="1" transform="rotate(45)"/>
    <rect x="-2" y="-14" width="4" height="6" rx="1" transform="rotate(90)"/>
    <rect x="-2" y="-14" width="4" height="6" rx="1" transform="rotate(135)"/>
    <rect x="-2" y="-14" width="4" height="6" rx="1" transform="rotate(180)"/>
    <rect x="-2" y="-14" width="4" height="6" rx="1" transform="rotate(225)"/>
    <rect x="-2" y="-14" width="4" height="6" rx="1" transform="rotate(270)"/>
    <rect x="-2" y="-14" width="4" height="6" rx="1" transform="rotate(315)"/>
  </g>
  <rect x="66" y="50" width="84" height="114" rx="8" fill="#cfcfcf"/>
  <rect x="56" y="40" width="84" height="114" rx="8" fill="#ffffff"/>
  <rect x="70" y="60" width="40" height="8" rx="4" fill="#1c1c1c" opacity="0.85"/>
  <rect x="70" y="78" width="48" height="5" rx="2.5" fill="#1c1c1c" opacity="0.35"/>
  <rect x="70" y="90" width="36" height="5" rx="2.5" fill="#1c1c1c" opacity="0.35"/>
  <rect x="70" y="102" width="42" height="5" rx="2.5" fill="#1c1c1c" opacity="0.35"/>
  <rect x="70" y="114" width="30" height="5" rx="2.5" fill="#1c1c1c" opacity="0.35"/>
  <circle cx="140" cy="150" r="27" fill="#4caf50"/>
  <text x="140" y="151" font-family="Segoe UI, Arial, sans-serif" font-size="30" font-weight="700" fill="#ffffff" text-anchor="middle" dominant-baseline="central">&#8364;</text>
</svg>"""

NAV_SCRIPT = """
function restartApp() {
  if (window.pywebview && window.pywebview.api) {
    window.pywebview.api.restart();
  }
  return false;
}
// nav "save" icon: same backup as the Sauvegarde page's "Sauvegarder maintenant"
// (zip database/ + copy to the extra zip folders). Turns green for a few
// seconds on success and updates the footer's "Dernière sauvegarde" in place.
async function backupNow() {
  if (!(window.pywebview && window.pywebview.api)) {
    alert("Indisponible en dehors de l'application.");
    return false;
  }
  const btn = document.getElementById('backup-btn');
  btn.disabled = true;
  document.body.style.cursor = 'wait';
  let result = null;
  try { result = await window.pywebview.api.backup_database(); } catch (e) { result = { ok: false, error: String(e) }; }
  btn.disabled = false;
  document.body.style.cursor = '';
  if (!(result && result.ok)) {
    alert('Sauvegarde impossible : ' + (result && result.error || '?'));
    return false;
  }
  const failed = result.failed || [];
  if (failed.length) {
    alert('Sauvegarde créée, mais copie impossible vers : ' + failed.map(f => f.folder + ' (' + f.error + ')').join(', '));
  }
  // the Sauvegarde page lists the zips: regenerate it to show the new one
  if (CURRENT_FILE === 'backups.html') return navigateTo('backups.html');
  const footer = document.getElementById('footer-backup');
  if (footer && result.summary) footer.textContent = result.summary;
  btn.classList.add('active');
  btn.title = 'Sauvegarde créée : ' + result.path.split(/[\\\\/]/).pop();
  setTimeout(function () { btn.classList.remove('active'); btn.title = 'Sauvegarder (zip de la base)'; }, 4000);
  return false;
}
function navigateTo(file) {
  if (window.pywebview && window.pywebview.api) {
    document.body.style.cursor = 'wait';
    window.pywebview.api.navigate(file).then(function () {
      window.location.href = file;
    });
  } else {
    window.location.href = file;
  }
  return false;
}
let autoRefreshOn = true;
function updateAutoRefreshBtn() {
  const btn = document.getElementById('auto-refresh-btn');
  btn.classList.toggle('active', autoRefreshOn);
  btn.title = autoRefreshOn
    ? 'Auto refresh : activé\\n'
      + 'Chaque page est recalculée à partir de la base avant d\\'être affichée : '
      + 'chiffres toujours à jour, ouverture un peu plus lente.\\n'
      + 'Cliquer pour désactiver.'
    : 'Auto refresh : désactivé\\n'
      + 'Les pages affichent le dernier calcul enregistré, sans recalculer : '
      + 'ouverture rapide, mais les chiffres peuvent être périmés si la base a changé. '
      + 'Une page jamais générée est quand même calculée.\\n'
      + 'Cliquer pour activer.';
  btn.title += '\\n(Revient sur « activé » au redémarrage de l\\'app.)';
}
function toggleAutoRefresh() {
  autoRefreshOn = !autoRefreshOn;
  updateAutoRefreshBtn();
  if (window.pywebview && window.pywebview.api) {
    window.pywebview.api.set_auto_refresh(autoRefreshOn);
  }
}
updateAutoRefreshBtn();
window.addEventListener('pywebviewready', function () {
  window.pywebview.api.get_auto_refresh().then(function (value) {
    autoRefreshOn = value;
    updateAutoRefreshBtn();
  });
  window.pywebview.api.get_error(CURRENT_FILE).then(function (message) {
    if (!message) return;
    const banner = document.getElementById('error-banner');
    banner.textContent = 'Erreur lors de la génération de cette page : ' + message;
    banner.style.display = 'block';
  });
});
initSortableTables();
"""


def render_shell(title, active_file, body_html, extra_style=""):
    """
    Wrap page content with the shared nav header + footer.

    title       -- <title> text
    active_file -- filename (must be one of PAGES) of the page being built,
                   used to highlight the current entry in the nav
    body_html   -- the page's own content (h1, meta line, tables, tabs, its
                   own <script> block, etc.) — no outer html/head/body tags
    extra_style -- the page's own <style> rules (without the <style> tags)

    The footer of every page also shows the latest saved/exported/imported
    zip the data is based on (see modules/backup_state.py), linking to the
    Sauvegarde page.
    """
    def _link(f, label):
        active = ' class="active"' if f == active_file else ""
        return f'<a href="{f}" onclick="return navigateTo(\'{f}\')"{active}>{label}</a>'

    nav_links = "".join(_link(f, label) for f, label, _script, is_edit in PAGES if not is_edit and f != "homepage.html")
    nav_links += '<div class="nav-separator"></div>'
    nav_links += "".join(_link(f, label) for f, label, _script, is_edit in PAGES if is_edit)

    logo_active = ' active' if active_file == "homepage.html" else ""
    backup_text = escape(backup_state.summary_text(backup_state.baseline()))

    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8"/>
<title>{title}</title>
<style>
{NAV_CSS}
{extra_style}
</style>
</head>
<body>

<div class="app-shell">
  <nav class="app-nav">
    <a class="app-logo{logo_active}" href="homepage.html" onclick="return navigateTo('homepage.html')">
      {APP_LOGO_SVG}
      <span class="app-logo-text">compta</span>
    </a>
    {nav_links}
    <span class="nav-spacer"></span>
    <div class="icon-row">
      <button id="auto-refresh-btn" class="icon-toggle active" onclick="toggleAutoRefresh()" title="Auto refresh : activé">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M17.65 6.35A7.958 7.958 0 0 0 12 4c-4.42 0-7.99 3.58-7.99 8s3.57 8 7.99 8c3.73 0 6.84-2.55 7.73-6h-2.08c-.82 2.33-3.04 4-5.65 4-3.31 0-6-2.69-6-6s2.69-6 6-6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z"/></svg>
      </button>
      <button id="backup-btn" class="icon-toggle" onclick="return backupNow()" title="Sauvegarder (zip de la base)">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M17 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V7l-4-4zm-5 16c-1.66 0-3-1.34-3-3s1.34-3 3-3 3 1.34 3 3-1.34 3-3 3zm3-10H5V5h10v4z"/></svg>
      </button>
      <button id="restart-btn" class="icon-toggle" onclick="return restartApp()" title="Redémarrer l'application">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M13 3h-2v10h2V3zm4.83 2.17-1.42 1.42A6.92 6.92 0 0 1 19 12c0 3.87-3.13 7-7 7s-7-3.13-7-7c0-2.24 1.06-4.24 2.71-5.42L6.29 5.17A8.93 8.93 0 0 0 3 12c0 4.97 4.03 9 9 9s9-4.03 9-9a8.93 8.93 0 0 0-3.17-6.83z"/></svg>
      </button>
    </div>
  </nav>

  <div class="app-main">
    <div id="error-banner" class="error-banner"></div>

    <div class="app-body">
    {body_html}
    </div>

    <div class="app-footer">
      compta_python — vue générée localement
      <div class="app-footer-extra">Dernière sauvegarde : <a id="footer-backup" href="backups.html" onclick="return navigateTo('backups.html')">{backup_text}</a></div>
    </div>
  </div>
</div>

<script>
const CURRENT_FILE = "{active_file}";
{SORT_SCRIPT}
{NAV_SCRIPT}
</script>

</body>
</html>"""

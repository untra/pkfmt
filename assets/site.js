const byId = id => document.getElementById(id);
const languages = document.querySelector('.languages');
function closeLanguagesOutside(event) {
  if (languages.open && !languages.contains(event.target)) languages.open = false;
}
document.addEventListener('click', closeLanguagesOutside);
document.addEventListener('focusin', closeLanguagesOutside);
languages.addEventListener('keydown', event => {
  if (event.key === 'Escape' && languages.open) {
    languages.open = false;
    languages.querySelector('summary').focus();
  }
});

function syncLanguageLinks() {
  for (const link of document.querySelectorAll('.lang-switch')) {
    link.search = location.search;
    link.hash = location.hash;
  }
}
syncLanguageLinks();
window.addEventListener('hashchange', syncLanguageLinks);
for (const cell of document.querySelectorAll('[data-hex]')) {
  cell.textContent = '0x' + Number(cell.dataset.hex).toString(16).padStart(2,'0').toUpperCase();
}
if (byId('config')) {
  const {routes,ui} = JSON.parse(byId('config').textContent);
  const fields = ['from','to','field','action','q'];
  const params = new URLSearchParams(location.search);
  let controller;
  let rows = [];
  let routeMessage;
  function render() {
    const state = Object.fromEntries(fields.map(key => [key,byId(key).value]));
    history.replaceState(null,'','?' + new URLSearchParams(state) + location.hash);
    syncLanguageLinks();
    const fragment = document.createDocumentFragment();
    const query = state.q.trim().toLowerCase();
    for (const [kind,key,action,dest] of rows) {
      if (state.field && state.field !== kind) continue;
      if (state.action && state.action !== action) continue;
      if (!(ui.kinds[kind]+' '+key).toLowerCase().includes(query)) continue;
      const tr = document.createElement('tr');
      const cols = [ui.kinds[kind], key, ui.actions[action], dest == null ? '—' : JSON.stringify(dest)];
      cols.forEach((value, index) => {
        const cell = tr.insertCell();
        cell.textContent = value;
        if (index === 2) cell.className = 'outcome-' + action;
      });
      fragment.append(tr);
    }
    byId('count').textContent = routeMessage ?? fragment.childElementCount;
    byId('results').replaceChildren(fragment);
  }
  async function load() {
    controller?.abort();
    controller = new AbortController();
    const signal = controller.signal;
    rows = [];
    const path = routes[byId('from').value]?.[byId('to').value];
    routeMessage = path ? null : ui.missing;
    render();
    if (!path) return;
    try {
      const response = await fetch(document.body.dataset.root+'/downloads/'+path,{signal});
      if (!response.ok) throw Error();
      const next = await response.json();
      if (signal.aborted) return;
      rows = next;
      render();
    } catch {
      if (signal.aborted) return;
      routeMessage = ui.error;
      render();
    }
  }
  for (const key of fields) {
    const input = byId(key);
    if (params.has(key)) input.value = params.get(key);
    if (key === 'field' && input.selectedIndex < 0) input.value = '';
    input.addEventListener('input', ['from','to'].includes(key) ? load : render);
  }
  load();
}

if (byId('profile')) {
  const profile = byId('profile');
  const status = byId('status');
  const kind = byId('kind');
  const filter = byId('filter');
  const params = new URLSearchParams(location.search);
  for (const option of profile.options) {
    if (option.dataset.profile === params.get('profile')) option.selected = true;
  }
  for (const option of kind.options) {
    if (option.value === params.get('kind')) option.selected = true;
  }
  filter.value = params.get('q') || '';
  let catalogs = {};
  let pending;
  function display() {
    const query = filter.value.toLowerCase();
    const body = document.createDocumentFragment();
    for (const [key, entry] of Object.entries(catalogs[kind.value] || {})) {
      const cells = [entry.form == null ? entry.id : entry.id + '/' + entry.form,
        entry.name + ' (' + key + ')', entry.identity || '—'];
      if (!cells.join(' ').toLowerCase().includes(query)) continue;
      const row = document.createElement('tr');
      for (const cell of cells) row.insertCell().textContent = cell;
      body.append(row);
    }
    status.textContent = body.childElementCount;
    byId('entries').replaceChildren(body);
  }
  async function changeProfile() {
    pending?.abort();
    pending = new AbortController();
    const {signal} = pending;
    catalogs = {};
    display();
    byId('download').href = profile.value;
    try {
      const response = await fetch(profile.value, {signal});
      if (!response.ok) throw Error();
      const next = await response.json();
      if (signal.aborted) return;
      catalogs = next.catalogs;
      display();
    } catch {
      if (!signal.aborted) status.textContent = status.dataset.error;
    }
  }
  function update(event) {
    params.set('profile', profile.selectedOptions[0].dataset.profile);
    params.set('kind', kind.value);
    params.set('q', filter.value);
    history.replaceState(null, '', '?' + params + location.hash);
    syncLanguageLinks();
    if (event.target === profile) changeProfile();
    else display();
  }
  profile.onchange = filter.oninput = kind.onchange = update;
  changeProfile();
}

if (byId('dex-select') && byId('dex-data')) {
  const dexes = JSON.parse(byId('dex-data').textContent);
  const sel = byId('dex-select');
  const q = byId('dex-filter');
  const meta = byId('dex-meta');
  const dl = byId('dex-download');
  const tbody = byId('dex-entries');
  const params = new URLSearchParams(location.search);
  if (params.has('dex') && dexes[params.get('dex')]) sel.value = params.get('dex');
  function renderDex() {
    const dex = dexes[sel.value];
    if (!dex) return;
    const query = q.value.trim().toLowerCase();
    dl.href = document.body.dataset.root + '/registry/' + dex.path;
    meta.textContent = `${dex.entry_count} entries · formats: ${dex.compatible_formats.join(', ')} · fallback: ${dex.fallback}`;
    const frag = document.createDocumentFragment();
    for (const row of dex.entries) {
      const extra = row.extra ? JSON.stringify(row.extra) : (row.form != null ? `form ${row.form}` : '—');
      const cols = [String(row.local), row.national == null ? '—' : String(row.national), row.name || '—', extra];
      if (query && !cols.join(' ').toLowerCase().includes(query)) continue;
      const tr = document.createElement('tr');
      for (const c of cols) tr.insertCell().textContent = c;
      frag.append(tr);
    }
    tbody.replaceChildren(frag);
  }
  sel.onchange = () => {
    const url = new URL(location.href);
    url.searchParams.set('dex', sel.value);
    history.replaceState(null, '', url.pathname + url.search + url.hash);
    syncLanguageLinks();
    renderDex();
  };
  q.oninput = renderDex;
  renderDex();
}

const references = [...document.querySelectorAll('.reference')];
if (references.length) {
  function highlight(view, target) {
    const key = target?.closest('[data-key]')?.dataset.key;
    const formula = [...view.querySelectorAll('.formula')].find(node => node.dataset.key === key);
    const offsets = formula?.dataset.offsets.split(',').map(Number);
    const bytes = [...view.querySelectorAll('.hex-map a')];
    const selected = offsets ? offsets.map(index => bytes[index]) : bytes.filter(node => node.dataset.key === key);
    const keys = new Set(selected.map(node => node.dataset.key));
    view.querySelectorAll('[data-key]').forEach(node => {
      const active = node.dataset.key === key || (node.matches('tr') && keys.has(node.dataset.key));
      node.classList.toggle('selected', active);
    });
    selected.forEach(node => node.classList.add('selected'));
    const info = view.querySelector('output');
    info.textContent = key ? key + ' · ' + selected.map(node => node.textContent).join(' ') : '';
  }
  function showReference() {
    const target = byId(location.hash.slice(1));
    const view = target?.closest('.reference') || references[0];
    const switching = view.hidden;
    references.forEach(node => { node.hidden = node !== view; });
    document.querySelectorAll('.view-links a').forEach(link => {
      link.setAttribute('aria-current', String(link.hash === '#' + view.id));
    });
    highlight(view, target);
    if (switching && target && target !== view) target.scrollIntoView();
  }
  references.forEach(view => {
    for (const event of ['focusin','pointerover']) {
      view.addEventListener(event, e => {
        const target = e.target.closest('[data-key]');
        if (target) highlight(view, target);
      });
    }
    view.addEventListener('pointerleave', () => highlight(view, view.querySelector(':target')));
  });
  window.addEventListener('hashchange', showReference);
  showReference();
}

document.querySelectorAll('details.ksy').forEach((element, index) => {
  element.id = 'ksy-diagram-' + index;
  async function loadDiagram() {
    if (!element.open || element.dataset.started) return;
    element.dataset.started = 'true';
    const status = element.querySelector('[role=status]');
    status.textContent = status.dataset.loading;
    try {
      const diagrams = await import('./ksy-diagram.js');
      await diagrams.render(element);
    } catch (error) {
      status.textContent = element.dataset.error;
      console.error(error);
    }
  }
  element.addEventListener('toggle', loadDiagram);
  loadDiagram();
});

if (byId('transfer-matrix-data') && byId('matrix-custom-format')) {
  const cfg = JSON.parse(byId('transfer-matrix-data').textContent);
  const select = byId('matrix-custom-format');
  const ICONS = {
    cable: '<rect x="1" y="5" width="4" height="6" fill="currentColor"/><rect x="11" y="5" width="4" height="6" fill="currentColor"/><rect x="5" y="7" width="6" height="2" fill="currentColor"/><rect x="2" y="6" width="1" height="4" fill="#fff"/><rect x="13" y="6" width="1" height="4" fill="#fff"/>',
    'time-capsule': '<rect x="3" y="1" width="10" height="2" fill="currentColor"/><rect x="3" y="13" width="10" height="2" fill="currentColor"/><rect x="4" y="3" width="8" height="2" fill="currentColor"/><rect x="6" y="5" width="4" height="2" fill="currentColor"/><rect x="7" y="7" width="2" height="2" fill="currentColor"/><rect x="6" y="9" width="4" height="2" fill="currentColor"/><rect x="4" y="11" width="8" height="2" fill="currentColor"/>',
    'dual-slot': '<rect x="2" y="2" width="12" height="5" fill="currentColor"/><rect x="4" y="3" width="8" height="3" fill="#fff"/><rect x="2" y="9" width="12" height="5" fill="currentColor"/><rect x="5" y="10" width="6" height="3" fill="#fff"/><rect x="7" y="7" width="2" height="2" fill="currentColor"/>',
    wireless: '<rect x="7" y="11" width="2" height="3" fill="currentColor"/><rect x="5" y="8" width="6" height="2" fill="currentColor"/><rect x="3" y="5" width="10" height="2" fill="currentColor"/><rect x="1" y="2" width="14" height="2" fill="currentColor"/>',
    'hardware-bridge': '<rect x="2" y="4" width="12" height="8" fill="currentColor"/><rect x="4" y="6" width="5" height="4" fill="#fff"/><rect x="10" y="6" width="2" height="2" fill="#fff"/><rect x="10" y="9" width="2" height="1" fill="#fff"/><rect x="5" y="2" width="2" height="2" fill="currentColor"/><rect x="9" y="2" width="2" height="2" fill="currentColor"/>',
    multiboot: '<rect x="1" y="4" width="14" height="8" fill="currentColor"/><rect x="5" y="5" width="6" height="5" fill="#fff"/><rect x="2" y="6" width="2" height="3" fill="#fff"/><rect x="12" y="6" width="2" height="2" fill="#fff"/><rect x="7" y="1" width="2" height="3" fill="currentColor"/>',
    'home-vault': '<rect x="7" y="1" width="2" height="2" fill="currentColor"/><rect x="5" y="3" width="6" height="2" fill="currentColor"/><rect x="3" y="5" width="10" height="2" fill="currentColor"/><rect x="2" y="7" width="12" height="7" fill="currentColor"/><rect x="6" y="9" width="4" height="5" fill="#fff"/>',
    'homebrew-3ds': '<rect x="2" y="1" width="12" height="6" fill="currentColor"/><rect x="4" y="2" width="8" height="4" fill="#fff"/><rect x="2" y="9" width="12" height="6" fill="currentColor"/><rect x="5" y="10" width="6" height="4" fill="#fff"/><rect x="3" y="7" width="10" height="2" fill="currentColor"/>',
    'save-editor': '<rect x="2" y="2" width="12" height="12" fill="currentColor"/><rect x="4" y="3" width="8" height="4" fill="#fff"/><rect x="5" y="9" width="6" height="4" fill="#fff"/><rect x="9" y="4" width="2" height="2" fill="currentColor"/>',
    software: '<rect x="2" y="2" width="12" height="12" fill="currentColor"/><rect x="4" y="4" width="8" height="4" fill="#fff"/><rect x="5" y="10" width="6" height="2" fill="#fff"/>',
  };
  function makeIcon(iconKey) {
    if (iconKey && (iconKey.includes('/') || iconKey.includes('.'))) {
      const img = document.createElement('img');
      img.className = 'transfer-icon';
      img.src = cfg.base + '/' + iconKey;
      img.width = 14;
      img.height = 14;
      img.alt = '';
      img.setAttribute('aria-hidden', 'true');
      return img;
    }
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('class', 'transfer-icon');
    svg.setAttribute('viewBox', '0 0 16 16');
    svg.setAttribute('width', '14');
    svg.setAttribute('height', '14');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('shape-rendering', 'crispEdges');
    svg.innerHTML = ICONS[iconKey] || ICONS.software;
    return svg;
  }
  function renderCell(cell, src, dst) {
    const mechs = (src && dst && cfg.matrix[src]?.[dst]) || [];
    cell.classList.toggle('matrix-empty', mechs.length === 0);
    if (!mechs.length) {
      const dash = document.createElement('span');
      dash.className = 'matrix-dash';
      dash.setAttribute('aria-label', cfg.noneLabel);
      dash.textContent = '—';
      cell.replaceChildren(dash);
      return;
    }
    const wrap = document.createElement('div');
    wrap.className = 'matrix-pills';
    for (const mid of mechs) {
      const tr = cfg.transfers[mid];
      const a = document.createElement('a');
      a.className = 'matrix-pill matrix-pill-' + tr.category;
      a.href = cfg.base + cfg.prefix + '/transfers/' + mid + '/';
      a.title = tr.name[cfg.lang] || tr.name[cfg.defaultLang];
      const iconEl = makeIcon(tr.icon || tr.medium);
      const span = document.createElement('span');
      span.textContent = tr.short_label[cfg.lang] || tr.short_label[cfg.defaultLang];
      a.append(iconEl, span);
      wrap.append(a);
    }
    cell.replaceChildren(wrap);
  }
  function setHeader(th, fmt) {
    if (!fmt) {
      th.textContent = cfg.customPlaceholder;
      return;
    }
    const a = document.createElement('a');
    a.href = cfg.base + cfg.prefix + '/formats/' + fmt + '/';
    a.textContent = fmt;
    th.replaceChildren(a);
  }
  function updateMatrix() {
    const custom = select.value;
    setHeader(byId('matrix-custom-col-head'), custom);
    setHeader(byId('matrix-custom-row-head'), custom);
    document.querySelectorAll('[data-custom-col-for]').forEach(cell => {
      renderCell(cell, cell.dataset.customColFor, custom);
    });
    document.querySelectorAll('[data-custom-row-for]').forEach(cell => {
      renderCell(cell, custom, cell.dataset.customRowFor);
    });
    renderCell(byId('matrix-custom-self'), custom, custom);
  }
  const params = new URLSearchParams(location.search);
  if (params.has('custom')) select.value = params.get('custom');
  select.addEventListener('change', () => {
    const url = new URL(location.href);
    if (select.value) url.searchParams.set('custom', select.value);
    else url.searchParams.delete('custom');
    history.replaceState(null, '', url.pathname + url.search + url.hash);
    updateMatrix();
  });
  updateMatrix();
}

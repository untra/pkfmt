const byId = id => document.getElementById(id);
const languageLink = byId('switch');
languageLink.addEventListener('click', () => {
  languageLink.search = location.search;
  languageLink.hash = location.hash;
});
for (const cell of document.querySelectorAll('[data-hex]')) {
  cell.textContent = '0x' + Number(cell.dataset.hex).toString(16).padStart(2,'0').toUpperCase();
}
if (byId('config')) {
  const {routes,ui} = JSON.parse(byId('config').textContent);
  const fields = ['from','to','action','q'];
  const params = new URLSearchParams(location.search);
  let controller;
  let rows = [];
  function render() {
    const state = Object.fromEntries(fields.map(key => [key,byId(key).value]));
    history.replaceState(null,'','?' + new URLSearchParams(state) + location.hash);
    const fragment = document.createDocumentFragment();
    for (const [kind,key,action,dest] of rows) {
      if (state.action && state.action !== action) continue;
      if (!(ui.kinds[kind]+' '+key).toLowerCase().includes(state.q.trim().toLowerCase())) continue;
      const tr = document.createElement('tr');
      const cols = [ui.kinds[kind], key, ui.actions[action], dest == null ? '—' : JSON.stringify(dest)];
      cols.forEach((value, index) => {
        const cell = tr.insertCell();
        cell.textContent = value;
        if (index === 2) cell.className = 'outcome-' + action;
      });
      fragment.append(tr);
    }
    byId('count').textContent = fragment.childElementCount;
    byId('results').replaceChildren(fragment);
  }
  async function load() {
    controller?.abort();
    controller = new AbortController();
    const signal = controller.signal;
    rows = [];
    render();
    const path = routes[byId('from').value]?.[byId('to').value];
    if (!path) return byId('count').textContent = ui.missing;
    try {
      const response = await fetch(document.body.dataset.root+'/downloads/'+path,{signal});
      if (!response.ok) throw Error();
      const next = await response.json();
      if (signal.aborted) return;
      rows = next;
      render();
    } catch {
      if (!signal.aborted) byId('count').textContent = ui.error;
    }
  }
  for (const key of fields) {
    const input = byId(key);
    if (params.has(key)) input.value = params.get(key);
    input.addEventListener('input', ['from','to'].includes(key) ? load : render);
  }
  load();
}

if (byId('profile')) {
  const profile = byId('profile');
  const status = byId('status');
  let catalogs = {};
  let pending;
  function display() {
    const query = byId('filter').value.toLowerCase();
    const body = document.createDocumentFragment();
    for (const [key, entry] of Object.entries(catalogs[byId('kind').value] || {})) {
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
  profile.onchange = changeProfile;
  byId('filter').oninput = byId('kind').onchange = display;
  changeProfile();
}

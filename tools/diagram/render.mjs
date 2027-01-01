import {load, JSON_SCHEMA} from 'js-yaml';
import {graphviz} from 'd3-graphviz';
import {Graphviz} from '@hpcc-js/wasm/graphviz';
import {layout} from './layout.mjs';
import {diagram} from './dot.mjs';

const documents = new Map();
function source(path) {
  const url = new URL(path, location.href);
  if (url.origin !== location.origin) throw Error(path);
  if (!documents.has(url.href)) {
    documents.set(url.href, fetch(url, {redirect:'error'}).then(async response => {
      if (!response.ok) throw Error(response.status);
      return load(await response.text(), {schema:JSON_SCHEMA});
    }).catch(error => {
      documents.delete(url.href);
      throw error;
    }));
  }
  return documents.get(url.href);
}

function connect(element, canvas, links) {
  const view = element.closest('.reference');
  const bytes = view?.querySelectorAll('.hex-map a');
  for (const node of canvas.querySelectorAll('[id]')) node.id = element.id+'-'+node.id;
  for (const a of canvas.querySelectorAll('a')) {
    const href = a.getAttribute('xlink:href') || a.getAttribute('href');
    const {field,type} = links[Number(href.slice('#ksy-'.length))];
    a.removeAttributeNS('http://www.w3.org/1999/xlink','href');
    a.removeAttribute('href');
    a.setAttribute('aria-label',field.id);
    const doc = element.dataset.prefix+type+'-'+field.id;
    const byte = field.offset === null ? null : bytes?.[Math.floor(field.offset/8)];
    if (byte) {
      a.setAttribute('href', byte.hash);
      a.dataset.key = byte.dataset.key;
    } else if (doc.startsWith('#') && document.getElementById(doc.slice(1))) {
      a.setAttribute('href',doc);
    } else if (typeof field.ref === 'string' && /^https?:\/\//i.test(field.ref)) {
      a.setAttribute('href',field.ref);
    }
  }
}

export async function render(element) {
  const {src,root,headings} = element.dataset;
  const [schema] = await Promise.all([source(src),Graphviz.load()]);
  const imports = new Map();
  if (Array.isArray(schema.meta?.imports)) {
    const base = new URL(src, location.href);
    await Promise.all(schema.meta.imports.map(async imp => {
      const rel = imp.endsWith('.ksy') ? imp : imp + '.ksy';
      const impSchema = await source(new URL(rel, base).href);
      if (impSchema?.meta?.id) imports.set(impSchema.meta.id, impSchema);
    }));
  }
  const tree = layout(schema,root,imports);
  const expected = element.closest('.reference')?.querySelectorAll('.hex-map a').length;
  if (root && expected && tree.width !== expected*8) throw Error(root);
  const canvas = element.querySelector('.ksy-canvas');
  const controls = element.querySelector('.ksy-controls');
  const nested = controls.querySelector('[data-nested]');
  const status = element.querySelector('[role=status]');
  let renderer;
  async function draw() {
    nested.disabled = true;
    const {dot,links} = diagram(tree, headings.split('|'), nested.getAttribute('aria-pressed') === 'true');
    renderer?.destroy();
    canvas.replaceChildren();
    renderer = graphviz(canvas,{useWorker:false, zoom:true});
    await new Promise((resolve,reject) => renderer.onerror(reject).renderDot(dot,resolve));
    connect(element,canvas,links);
    nested.disabled = false;
  }
  nested.hidden = !tree.fields.some(field => field.child);
  nested.onclick = async () => {
    nested.setAttribute('aria-pressed',String(nested.getAttribute('aria-pressed') !== 'true'));
    try {
      await draw();
    } catch {
      status.textContent = element.dataset.error;
    }
  };
  controls.querySelector('[data-fit]').onclick = () => renderer.resetZoom();
  controls.querySelectorAll('[data-scale]').forEach(button => {
    button.onclick = () => renderer.zoomBehavior().scaleBy(renderer.zoomSelection(),Number(button.dataset.scale));
  });
  await draw();
  status.textContent = '';
  controls.hidden = false;
}

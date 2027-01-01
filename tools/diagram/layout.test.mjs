import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {load, JSON_SCHEMA} from 'js-yaml';
import {layout, bitRows} from './layout.mjs';
import {diagram} from './dot.mjs';

const read = path => load(readFileSync(path,'utf8'), {schema:JSON_SCHEMA});
const gen1 = read('registry/formats/pk1/pk1.ksy');
test('nested PK1 structures', () => {
  for (const [type,size] of Object.entries({status_condition:1,iv_data:2,move_pp:1,
    pokemon_box_entry:33,pokemon_party_entry:44,party_data:404,box_data:1122})) {
    assert.equal(layout(gen1,type).width,8*size);
  }
  const box = layout(gen1,'pokemon_box_entry');
  const fields = Object.fromEntries(box.fields.map(f=>[f.id,f]));
  assert.equal(fields.status.offset,4*8);
  assert.equal(fields.ivs.offset,27*8);
  assert.equal(fields.move_pps.offset,29*8);
  assert.equal(fields.move_pps.width,8);
  assert.equal(fields.move_pps.size,32);
  assert.match(diagram(box,['Offset','Field','Type','Size'],true).dot,/COLSPAN="3"/);
});

test('every registry variant',()=>{
  const {references} = JSON.parse(readFileSync('_data/generated.json'));
  const {formats} = JSON.parse(readFileSync('registry/index.json'));
  assert.ok(Object.keys(formats).length);
  assert.deepEqual(Object.keys(references).sort(),Object.keys(formats).sort());
  for (const [id,path] of Object.entries(formats)) {
    const {sizes} = read('registry/'+path);
    const variants = references[id].map(view=>[view.variant,view.size]);
    assert.ok(variants.length,id);
    assert.deepEqual(variants.sort(),Object.entries(sizes).sort(),id);
  }
  for (const view of Object.values(references).flat()) {
    const ksyPath = 'registry/'+view.ksy_path;
    const spec = read(ksyPath);
    const imports = new Map();
    if (Array.isArray(spec.meta?.imports)) {
      const dir = ksyPath.slice(0, ksyPath.lastIndexOf('/') + 1);
      for (const imp of spec.meta.imports) {
        const rel = imp.endsWith('.ksy') ? imp : imp + '.ksy';
        const impSpec = read(dir + rel);
        imports.set(impSpec.meta.id, impSpec);
      }
    }
    const tree = layout(spec, view.root_type || '', imports);
    assert.equal(tree.width,view.size*8);
  }
});

test('bit order, boundaries and unknown positions',()=>{
  const tree = layout({meta:{'bit-endian':'le'},seq:[
    {type:'b2'},{type:'b9'},{type:'u1'},{size:'count'},{type:'u2'}]});
  const rows = bitRows(tree.fields);
  assert.equal(rows.get(0)[7],tree.fields[0]);
  assert.equal(rows.get(1)[5],tree.fields[1]);
  assert.equal(tree.fields[2].offset,16);
  assert.equal(tree.fields[4].offset,null);
  assert.equal(tree.width,null);
  assert.throws(()=>layout({seq:[{id:'negative',size:-1}]}),{name:'Error',message:'negative'});
  assert.throws(()=>layout({seq:[{id:'missing',type:'unknown'}]}),{name:'Error',message:'missing'});
  assert.throws(()=>layout({types:{loop:{seq:[{type:'loop'}]}}},'loop'),{name:'Error',message:'loop'});
});

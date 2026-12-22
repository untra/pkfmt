import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {load, JSON_SCHEMA} from 'js-yaml';
import {layout, bitRows} from './layout.mjs';
import {diagram} from './dot.mjs';

const read = path => load(readFileSync(path,'utf8'), {schema:JSON_SCHEMA});
const gen1 = read('data/ksy/pk1.ksy');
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
  const {references,official_formats} = JSON.parse(readFileSync('_data/generated.json'));
  for (const view of Object.values(references).flat()) {
    const tree = layout(read('registry/kaitai/'+view.name+'.ksy'));
    assert.equal(tree.width,view.size*8);
    const format = view.name.split('_')[0];
    if (official_formats.includes(format)) {
      const spec = read('data/ksy/'+format+'.ksy');
      const entry = spec.seq.find(f => f.id === 'record').type.cases[view.size];
      assert.ok(entry);
      assert.equal(layout(spec,entry).width,view.size*8);
    }
    assert.deepEqual(tree.fields.map(f=>[f.offset,f.size]),view.fields.map(f=>[f.offset*8,f.size*8]));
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
  assert.throws(()=>layout({seq:[{size:-1}]}));
  assert.throws(()=>layout({seq:[{type:'unknown'}]}));
  assert.throws(()=>layout({types:{loop:{seq:[{type:'loop'}]}}},'loop'));
});

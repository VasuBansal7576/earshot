/* Exercise the exact function shipped by the QNX control page. No audio or DOM. */
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const html=fs.readFileSync('phone/index.html','utf8');
const start=html.indexOf('const shortcutModel='),end=html.indexOf('// End shortcut model.');
assert.ok(start>0&&end>start);
const script=html.slice(start,end);
const init=new Function(script+'\nreturn rankSounds;')();
const run=init();
const example=Array(20).fill(-100);
example[2]=-23;example[17]=-28;example[1]=-31;
assert.ok(run(example).includes(2));
assert.deepEqual(run(null),[]);
assert.deepEqual(run(Array(20).fill(-64)),[]);
assert.deepEqual(run(Array(20).fill(NaN)),[]);
assert.deepEqual(run(example),init()(example));
assert.deepEqual(run([1]),[]);
const mode=process.argv[2]||'meter';
assert.ok(['meter','shortcut'].includes(mode));
const rows=fs.readFileSync('docs/evidence/field/'+mode+'_frames.jsonl','utf8').trim().split('\n').map(JSON.parse);
const decisions=rows.map(item=>{
  const predict=init();
  return item.observations.map(frame=>predict(frame?.full?frame.db:null));
});
assert.equal(decisions.length,mode==='meter'?200:100);
assert.ok(decisions.every(row=>row.length===7&&row.every(r=>r.length<=3&&new Set(r).size===r.length)));
process.stdout.write(JSON.stringify(decisions)+'\n');

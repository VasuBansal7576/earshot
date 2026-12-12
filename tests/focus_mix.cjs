/* Exercise identical recordings without a model download or audio hardware. */
'use strict';
require('../site/listen/dsp.js');
require('../site/listen/focus-mix.js');
const fs=require('node:fs'),assert=require('node:assert/strict');
const {mixEngine,levels,energy,analyze}=EarshotFocus;
(async()=>{
  const w=await EarshotDSP.instantiate(fs.readFileSync('site/listen/earshot.wasm'));
  const blocks=500, n=blocks*96;
  const stereo=new Float32Array(n*2),voice=new Float32Array(n);
  for(const at of [0,1,97,1317,4001,n-110,n-1]){
    stereo[2*at]=.05;stereo[2*at+1]=-.08;
  }
  const engine=mixEngine(w,stereo,voice);
  const normal=engine.render({speechDB:0,roomDB:0,profile:0});
  assert.deepEqual(normal.mix,stereo);
  assert.deepEqual(normal.rest,stereo);
  assert.equal(normal.alarms.length,blocks);
  assert(!normal.alarms.some(Boolean));
  const silent=engine.render({speechDB:-60,roomDB:-60,profile:0});
  assert.equal(silent.rest,null);
  assert(!silent.mix.some(Boolean));
  assert.equal(engine.analysis.hard,null);
  const margins=Float32Array.of(1,-.5), quiet=Float32Array.of(.2,-.2);
  const [a,b,c]=levels([margins,quiet,new Float32Array(2)],true);
  assert.ok(Math.abs(energy(a).rms-energy(b).rms)<1e-7);
  assert(!c.some(Boolean));
  assert.throws(()=>mixEngine(w,stereo,voice.slice(1)));
  assert.throws(()=>engine.render({speechDB:18,roomDB:0,profile:0}));
  for(const profile of [1,2,3]){
    const audio=new Float32Array(n*2);
    const i=16010;
    audio[2*i]=audio[2*i+1]=.1;
    const fitted=mixEngine(w,audio,voice).render({roomDB:0,speechDB:0,profile});
    const peak=energy(fitted.mix).peak;
    assert.equal(fitted.mix.findIndex(x=>Math.abs(x)===peak)>>1,i);
  }
  // Use the same nonzero backing track and synthetic warning as the mute test.
  const bed=fs.readFileSync('site/listen/chords.pcm');
  const signal=EarshotDSP.example(new Int16Array(bed.buffer,bed.byteOffset,bed.byteLength/2),'smoke',-6,'left');
  const zero=new Float32Array(signal.length/2);
  const muted=mixEngine(w,signal,zero).render({speechDB:-60,roomDB:-60,profile:0});
  assert(muted.alarms.includes(2));
  assert(energy(muted.mix).peak>.01);
  assert(energy(muted.mix).peak<=10**(-6/20));
  const estimates=Float32Array.from({length:n},(_,i)=>i<16000?0:.08);
  const backing=Float32Array.from({length:2*n},(_,i)=>i<32000?0:.12);
  const where=analyze(backing,estimates).hard;
  assert.ok(where>=0&&where<=1);
  console.log('PASS matched levels, mono and stereo timing, first and final samples, three FIR profiles, full mute and warning override');
})().catch(e=>{console.error(e);process.exitCode=1});

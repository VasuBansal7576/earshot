/* Same inference path as the local browser worker. Read only preselected research audio. */
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict');
require('../site/listen/front-core.js');
require('../site/listen/conversation-core.js');
require('../site/listen/separator.js');
(async()=>{
  const base='site/listen/',models=base+'models/';
  const read=path=>fs.readFileSync(path);
  const raw=read(0);
  assert.equal(raw.length,96000*2*4);
  const x=new Float32Array(raw.buffer,raw.byteOffset,raw.byteLength/4);
  const filter=read(base+'front.wasm');
  assert.equal(await EarshotSeparator.sha(filter),SpeechInFront.filterDigest);
  const module=new WebAssembly.Module(filter);
  const invalid=x.slice();
  for(let i=0;i<invalid.length;i+=2)invalid[i+1]=invalid[i];
  assert.throws(()=>SpeechInFront.prepare(module,invalid),/two different/);
  const before=await EarshotSeparator.sha(x);
  const shaped=SpeechInFront.prepare(module,x);
  assert.equal(before,await EarshotSeparator.sha(x));
  const net=await EarshotSeparator.load('big',JSON.parse(read(models+'manifest.json')),read(base+'voice.wasm'),
    read('models/downloads/big/checkpoints/last.pt'),read(models+'big.layout'),read(models+'fourier.dft'));
  const voice=net.separate(shaped);
  assert.equal(voice.length,96000);
  assert.ok(voice.every(Number.isFinite));
  process.stdout.write(Buffer.from(voice.buffer,voice.byteOffset,voice.byteLength));
})().catch(e=>{console.error(e);process.exitCode=1});

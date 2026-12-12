'use strict';
importScripts('dsp.js');
let moduleReady, bed;
const get = async name => {
  const r = await fetch(name,{credentials:'omit'});
  if (!r.ok) throw Error('Cannot load the audio engine. Check your connection and retry.');
  return r.arrayBuffer();
};
// Fresh state per run. A single queue keeps slider changes from sharing a render.
let queue = Promise.resolve();
self.onmessage = ({data}) => {
  queue = queue.then(async () => {
    const {id,kind,snr,ear,settings}=data;
    try {
      const w = await (moduleReady ??= get('earshot.wasm').then(EarshotDSP.instantiate));
      const input=data.room ?? EarshotDSP.example(await (bed ??= get('chords.pcm').then(x=>new Int16Array(x))),kind,snr,ear);
      const result=EarshotDSP.render(w,input,settings);
      self.postMessage({id,...result},Object.values(result).map(x=>x.buffer));
    } catch(e) {
      bed=moduleReady=null;
      self.postMessage({id,error:e.message});
    }
  });
};

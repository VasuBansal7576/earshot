/* Two stages. Finish fetching and verifying the model before the browser
   hands this worker a recording. Rendering and gain changes are local. */
'use strict';
importScripts('separator.js','dsp.js','focus-mix.js','front-core.js','conversation-core.js');

let net, dsp, engine, spatial, initialized = false;
const request = async (url,headers={}) => {
  const response = await fetch(url,{credentials:'omit',referrerPolicy:'no-referrer',headers});
  if (!response.ok) throw Error('The model or audio engine could not be loaded.');
  return new Uint8Array(await response.arrayBuffer());
};

async function open({model,local,manual,combined}) {
  if (initialized || !['small','big'].includes(model)) throw Error('Start a new model session.');
  initialized = true;
  const manifest = JSON.parse(new TextDecoder().decode(await request('models/manifest.json')));
  const meta = manifest[model];
  if (!meta.url.startsWith('https://huggingface.co/ooshyun/fine_grained_soundscape_control/resolve/'))
    throw Error('The model URL is invalid.');
  const source = manual ? new Uint8Array(manual) : local ?
      request('/model/'+model,{'X-Earshot-Model':'1'}) : request(meta.url);
  const [code,checkpoint,layout,constants,processor,direction] = await Promise.all([
    request('voice.wasm'),source,request('models/'+model+'.layout'),
    request('models/fourier.dft'),request('earshot.wasm'),combined?request('front.wasm'):null
  ]);
  postMessage({type:'verify'});
  net = await EarshotSeparator.load(model,manifest,code,checkpoint,layout,constants);
  dsp = await EarshotDSP.instantiate(processor);
  if (direction) {
    if(await EarshotSeparator.sha(direction)!==SpeechInFront.filterDigest)throw Error('Unexpected spatial filter. Refresh this page.');
    spatial = await WebAssembly.compile(direction);
  }
  postMessage({type:'ready',digest:net.sha256});
}

self.onmessage = async ({data}) => {
  const {type,id} = data;
  try {
    if (type==='load') { await open(data); return }
    if (!net || !dsp) throw Error('First load a model.');
    if (type==='separate') {
      const start=performance.now();
      const input=spatial?SpeechInFront.prepare(spatial,data.room):data.room;
      const voice=net.separate(input,(done,total)=>postMessage({type:'progress',done,total}));
      if(spatial)input.fill(0);
      const elapsed=performance.now()-start;
      engine = EarshotFocus.mixEngine(dsp,data.room,voice);
      data.room.fill(0);
      voice.fill(0);
      postMessage({type:'separated',elapsed,...engine.analysis});
    }
    if (!engine) throw Error('Choose a recording.');
    if (type==='separate'||type==='mix') {
      const {mix,rest,alarms,reduction} = engine.render(data.settings);
      const outputs=[mix,rest,alarms,reduction].filter(Boolean);
      postMessage({type:'render',id,mix,rest,alarms,reduction},outputs.map(x=>x.buffer));
    }
  } catch(e) { postMessage({type:'error',error:e.message||'This browser cannot run the model.'}) }
};

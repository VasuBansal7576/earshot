// Run the listening page's unmodified loader in a fresh dedicated worker per take.
// All requests are fulfilled from a fixed, in-memory map. No app server or audio device.
'use strict';
const assert=require('node:assert/strict'),crypto=require('node:crypto');
const fs=require('node:fs'),os=require('node:os');
const {chromium:chrome,firefox,webkit}=require('playwright-core');
const folder='core/out/voice-speed/',site='site/listen/';
const digest=b=>crypto.createHash('sha256').update(b).digest('hex');
const read=name=>fs.readFileSync(name);
const mode=process.argv[2];
assert(['--smoke','--parity','--time'].includes(mode),'Expected --smoke, --parity or --time');
const timed=mode==='--time',smoke=mode==='--smoke';
const base='https://earshot.invalid/';
const files=new Map(),modules={};
const asset=(name,bytes)=>files.set(base+name,bytes);
for(const key of 'AB'){
  const code=read(folder+key+'.wasm'),mod=new WebAssembly.Module(code);
  assert.deepEqual(WebAssembly.Module.imports(mod),[]);
  const {exports:w}=new WebAssembly.Instance(mod);
  w._initialize?.();
  modules[key]={bytes:code.length,memory:w.memory.buffer.byteLength,sha256:digest(code)};
  asset(key,code);
}
asset('fourier',read(site+'models/fourier.dft'));
asset('manifest',read(site+'models/manifest.json'));
for(const size of ['small','big']){
  asset(size,read('models/downloads/'+size+'/checkpoints/last.pt'));
  asset(size+'Header',read(site+'models/'+size+'.layout'));
}
for(const [index,start] of [0,0,12,24].entries()){
  const wav=read(site+(index?'controller/in.wav':'kitchen.wav'));
  assert.equal(wav.toString('ascii',0,4),'RIFF');
  assert.equal(wav.toString('ascii',8,16),'WAVEfmt ');
  assert.equal(wav.readUInt16LE(20),3);
  assert.equal(wav.readUInt16LE(22),2);
  assert.equal(wav.readUInt32LE(24),16000);
  assert.equal(wav.readUInt16LE(34),32);
  const off=wav.indexOf('data')+8+start*16000*8;
  const input=wav.subarray(off,off+(smoke?100:1000)*192*4);
  assert.equal(input.length,(smoke?100:1000)*192*4);
  asset('room'+index,input);
}
function worker(){
  self.onmessage=async({data:{name,room,wasm,model,layout,manifest,fourier,timed}})=>{
    try{
      const {load,sha}=EarshotSeparator;
      const input=new Float32Array(room),begin=performance.now();
      const net=await load(name,manifest,wasm,model,layout,fourier);
      const loaded=performance.now()-begin;
      for(let i=0;i<100;i++)net.step(input.subarray(i*192,i*192+192));
      net.reset();
      const start=performance.now(),out=net.separate(input),elapsed=performance.now()-start;
      if(out.length*2!==input.length || !out.every(Number.isFinite) || !out.some(x=>x!==0))
        throw Error('Invalid output');
      self.postMessage({wasm:await sha(wasm),checkpoint:net.sha256,frames:out.length,
        source:await sha(input),output:await sha(out),...(timed?{load_ms:loaded,run_ms:elapsed}:{})});
    }catch(e){self.postMessage({error:String(e)})}
  };
}
const workerSource=read(site+'separator.js').toString()+'\n('+worker.toString()+')();';
async function setup({names,source}){
  if(!isSecureContext||!crypto.subtle)throw Error('Secure context required');
  window.data={};
  for(const name of names){
    const res=await fetch(name);
    if(!res.ok)throw Error('Missing '+name);
    data[name]=name==='manifest'?await res.json():new Uint8Array(await res.arrayBuffer());
  }
  window.scriptURL=URL.createObjectURL(new Blob([source],{type:'text/javascript'}));
}
async function take({name,build,pair,timed}){
  const w=new Worker(window.scriptURL);
  let timer;
  try{
    return await new Promise((resolve,reject)=>{
      timer=setTimeout(()=>reject(Error('Worker timeout')),120000);
      w.onerror=e=>reject(Error('Worker could not run '+[e.message,e.filename,e.lineno,e.colno].join(' ')));
      w.onmessage=({data})=>data.error?reject(Error(data.error)):resolve(data);
      w.postMessage({name,room:data['room'+pair].buffer,wasm:data[build],
        model:data[name],layout:data[name+'Header'],manifest:data.manifest,fourier:data.fourier,timed});
    });
  }finally{clearTimeout(timer);w.terminate()}
}
async function run(engine){
  const browser=await ({chrome,firefox,webkit})[engine].launch(
    engine==='chrome'?{channel:'chrome',headless:true,args:['--mute-audio']}:{headless:true});
  try{
    const page=await browser.newPage({serviceWorkers:'block'});
    const blocked=[];
    page.on('console',msg=>console.log(engine,msg.type(),msg.text()));
    page.on('pageerror',error=>console.error(engine,error.message));
    await page.route(/^https?:/,route=>{
      const url=route.request().url();
      if(url===base)return route.fulfill({contentType:'text/html',body:'<!doctype html><title>Private CPU test</title>'});
      if(files.has(url))return route.fulfill({body:files.get(url)});
      blocked.push(url);
      return route.abort();
    });
    await page.goto(base);
    await page.evaluate(setup,{names:[...files.keys()].map(u=>u.slice(base.length)),source:workerSource});
    const file=smoke?null:fs.openSync(folder+engine+'.jsonl','wx');
    function append(row){
      if(file!==null){fs.writeSync(file,JSON.stringify(row)+'\n');fs.fsyncSync(file)}
    }
    try{
      append({engine,version:browser.version(),platform:process.platform,arch:process.arch,cpu:os.cpus()[0].model,
        started:new Date().toISOString(),modules,worker:digest(workerSource)});
      const orders=['AB','BA','BA','AB'];
      for(let pair=0;pair<(smoke?1:4);pair++){
        const first={};
        for(let half=0;half<2;half++)for(const name of ['small','big']){
          const build=orders[pair][name==='big'?1-half:half];
          const result=await page.evaluate(take,{name,build,pair,timed});
          append({pair,name,build,...result});
          assert.equal(result.wasm,modules[build].sha256);
          assert.equal(result.source,digest(files.get(base+'room'+pair)));
          assert.equal(result.frames,smoke?9600:96000);
          if(half)assert.equal(first[name],result.output);
          first[name]=result.output;
          console.log(engine,pair,name,build,result.output.slice(0,12),timed?result.run_ms.toFixed(2)+' ms':'');
        }
      }
      assert.deepEqual(blocked,[]);
      append({finished:new Date().toISOString(),unexpected:blocked});
    }finally{if(file!==null)fs.closeSync(file)}
  }finally{await browser.close()}
}
(async()=>{
  for(const engine of timed?['chrome']:smoke?['chrome','webkit','firefox']:['webkit','firefox'])await run(engine);
})().catch(e=>{console.error(e);process.exitCode=1});

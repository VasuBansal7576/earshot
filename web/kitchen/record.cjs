/* Private loopback study driver. It never enables a microphone or a speaker.
   Every complete recording is immutable. Interrupted attempts stay on disk. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {createRequire}=require('node:module');
const {chromium}=createRequire(path.resolve(__dirname,'../../tests/package.json'))('playwright-core');
const [base,folder]=process.argv.slice(2);
assert.equal(process.env.EARSHOT_KITCHEN,'record');
assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(base));
assert.equal(folder,path.resolve('out/kitchen'));
const input=file=>fs.readFileSync(path.join(folder,'input',file));
const jobs=JSON.parse(input('plan.json'));
const save=(dir,file,data)=>fs.writeFileSync(path.join(dir,file),data,{flag:'wx'});
const json=d=>JSON.stringify(d)+'\n';
assert.equal(jobs.length,36);

async function measure({bed,line,tick,level}){
  const asFile=x=>new File([Uint8Array.from(atob(x),v=>v.charCodeAt(0))],'input.wav');
  function encode(x){
    let parts='';
    const view=new Uint8Array(x.buffer,x.byteOffset,x.byteLength);
    for(let i=0;i<view.length;i+=32768)parts+=String.fromCharCode(...view.subarray(i,i+32768));
    return btoa(parts);
  }
  const voice=await EarshotAudio.decode(asFile(line),6,false,6);
  const noise=await EarshotAudio.decode(asFile(bed),6,true,6);
  const mix=EarshotKitchen.prepare(voice,noise,level);
  const {pcm,take,proof,verified,replacement}=await kitchenCapture(mix.room,tick);
  const {before,after,delta}=EarshotKitchen.sound(mix,pcm);
  const {blocks,...metrics}=proof;
  return {sent:encode(mix.room),output:encode(pcm),data:{verified,replacement,take,metrics,before,after,delta}};
}

(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const page=await browser.newPage({permissions:[]});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/*',r=>{
      const url=r.request().url();
      if(url===base+'/kitchen-harness')
        return r.fulfill({contentType:'text/html',body:'<!doctype html><body data-local="1"></body>'});
      if(url.startsWith(base+'/listen/'))return r.continue();
      errors.push('Unexpected HTTP request');return r.abort();
    });
    await page.goto(base+'/kitchen-harness');
    for(const file of ['audio','kitchen-core','kitchen-capture'])
      await page.addScriptTag({url:base+'/listen/'+file+'.js'});
    for(const [i,job] of jobs.entries()){
      const dir=path.join(folder,job.name);
      const complete=path.join(dir,'completed.json');
      if(fs.existsSync(complete))continue;
      fs.mkdirSync(dir,{recursive:true});
      const attempt=fs.mkdtempSync(path.join(dir,'attempt-'));
      save(attempt,'job.json',json(job));
      try{
        const payload={...job,bed:input('bed.wav').toString('base64'),
          line:input('line-'+job.index+'.wav').toString('base64')};
        const {sent,output,data}=await page.evaluate(measure,payload);
        save(attempt,'input.f32',Buffer.from(sent,'base64'));
        save(attempt,'output.f32',Buffer.from(output,'base64'));
        save(attempt,'trial.json',json(data));
        save(dir,'completed.json',json({directory:path.basename(attempt),chrome:browser.version()}));
        const m=data.metrics;
        console.log(i+1,'/36',job.name,'delta dB',data.delta?.toFixed(2),'restart',
          job.tick?(data.verified?m.at?.toFixed(1):'unconfirmed'):'control',
          'fallback',m.small,m.raw,'late',m.late.length,'holds',m.holds);
        assert.deepEqual(errors,[]);
      }catch(e){
        save(attempt,'interruption.txt',e.message.slice(0,320));throw e;
      }
    }
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

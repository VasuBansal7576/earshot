'use strict';
const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');

exports.setup=async function(origin){
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:[
    '--mute-audio','--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream'
  ]});
  const p=await browser.newPage({viewport:{width:1280,height:940},reducedMotion:'reduce'});
  p.setDefaultTimeout(12000);
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  await p.route('**/*',route=>{
    const req=route.request();
    if(!req.url().startsWith(origin)||req.method()!=='GET'){
      errors.push(req.method()+' '+req.url());
      return route.abort();
    }
    return route.continue();
  });
  await p.addInitScript(()=>{
    window.takes=[];
    window.permission='granted';
    navigator.mediaDevices.getUserMedia=async constraints=>{
      if(permission==='denied')throw new DOMException('Blocked','NotAllowedError');
      if(permission==='slow')await new Promise(resolve=>window.grant=resolve);
      const ctx=new AudioContext({sampleRate:16000,sinkId:{type:'none'}});
      const input=ctx.createBufferSource(),dest=ctx.createMediaStreamDestination();
      const samples=LoopExperiment.stimulus();
      const audio=ctx.createBuffer(1,samples.length,16000);
      audio.copyToChannel(samples,0);input.buffer=audio;
      input.connect(dest);
      await ctx.resume();
      input.start(ctx.currentTime+.28);
      const track=dest.stream.getAudioTracks()[0];
      takes.push({track,ctx,constraints});
      return dest.stream;
    };
  });
  async function sized(widths){
    for(const width of widths){
      await p.setViewportSize({width,height:950});
      assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true,'Width '+width);
    }
  }
  async function ended(){
    await p.waitForFunction(()=>takes.length>0&&takes.every(t=>t.track.readyState==='ended'));
    await p.evaluate(async()=>{for(const t of takes) if(t.ctx.state!=='closed')await t.ctx.close()});
  }
  const text=id=>p.locator('#'+id).innerText();
  async function has(id,part,timeout=15000){
    try{
      await p.waitForFunction(([id,part])=>document.getElementById(id).textContent.includes(part),[id,part],{timeout});
    }catch(e){
      console.error('Expected',part,'in',id,'but saw',await text(id),
        await p.evaluate(()=>['status','measurement','details','armed'].map(k=>document.getElementById(k)?.textContent)),
        await p.evaluate(()=>takes.map(t=>[t.ctx.state,t.ctx.currentTime,t.track.readyState])),errors);
      throw e;
    }
  }
  return {p,browser,sized,errors,ended,text,has};
};

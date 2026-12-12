/* User-invoked private QNX trial. One child owns its VM and shuts it down.
 * Chrome stays muted. The microphone option is never opened during this test. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright-core');

async function bounded(task, ms, context) {
  let timer;
  try {
    return await Promise.race([task,new Promise((_,reject)=>{
      timer=setTimeout(()=>reject(new Error(context)),ms);
    })]);
  } finally { clearTimeout(timer); }
}

async function check(url, folder) {
  const here = new URL(url);
  const origin = here.origin;
  const browser = await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const issues=[];
  try {
    const context=await browser.newContext({viewport:{width:1280,height:900},reducedMotion:'reduce'});
    const p=await context.newPage();
    p.setDefaultTimeout(12000);
    p.on('pageerror',e=>issues.push(e.message));
    p.on('request',r=>{
      if (r.url().startsWith('http') && new URL(r.url()).origin!==origin) issues.push(r.url());
    });
    await p.goto(url+'#readers');
    await p.waitForFunction(()=>document.getElementById('connection').textContent==='QNX ready');
    assert.equal(await p.getAttribute('body','data-arm'),'1');
    assert.equal(await p.locator('#arm-session').isVisible(),true);
    assert.equal(await p.locator('#direction').isVisible(),false);
    const menu=await p.locator('#source option').evaluateAll(xs=>xs.map(x=>x.value));
    assert(menu.includes('kitchen')&&menu.includes('meeting_brief')&&menu.includes('recording'));
    assert(!menu.includes('readers') && !menu.some(name=>name.startsWith('front_')));
    const state=await (await p.request.get(origin+'/status')).json();
    assert.equal(state.engine,'neon-speech');
    assert.equal(state.available,true);
    const response=await p.request.post(origin+'/end-trial',{headers:{Origin:'https://example.org','X-Earshot-End':'1'}});
    assert.equal(response.status(),403);
    await p.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
    for(const w of [320,360,390,550,720,840,860,1024,1280]){
      await p.setViewportSize({width:w,height:900});
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'overflow '+w);
      if ([390,1280].includes(w)){
        const defects=await p.evaluate(async()=>(await axe.run(document,{
          runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']},
          resultTypes:['violations']
        })).violations.map(v=>[v.id,v.nodes.map(n=>n.target)]));
        assert.deepEqual(defects,[]);
        await p.screenshot({path:path.join(folder,'start-'+w+'.png')});
      }
    }
    const count=n=>p.waitForFunction(n=>Number(document.getElementById('count').textContent.replaceAll(',',''))>=n,n);
    const text=id=>p.locator('#'+id).innerText();
    assert.ok(await p.isHidden('#remember'));
    await p.click('#start');
    await count(100);
    assert.equal((await (await p.request.get(origin+'/status')).json()).busy,true);
    await p.click('[data-preset="nature"]');
    await p.waitForFunction(()=>document.getElementById('track2').value==='4');
    await p.locator('#multi').uncheck();
    await p.click('[data-preset="cafe"]');
    await p.click('[data-test="hang_ai"]');
    await p.waitForFunction(()=>document.getElementById('event').textContent.includes('resumed'));
    const pause=await text('event');
    await p.click('[data-test="kill_ai"]');
    await p.waitForFunction(()=>document.getElementById('event').textContent.includes('Confirmed restart'));
    const restart=await text('event');
    await count(1400);
    await p.evaluate(()=>scrollTo(0,0));
    await p.screenshot({path:path.join(folder,'listening.png')});
    const record={state,menu,pause,restart,received:await text('count'),waiting:await text('shorts')};
    record.take=await require('./inspect_helpers.cjs').inspect(p,folder,'neon-speech');
    await p.waitForFunction(()=>document.getElementById('connection').textContent==='QNX ready');
    await p.selectOption('#source','meeting_brief');
    await p.click('#start');
    await count(45);
    await p.click('#end-trial');
    await p.waitForFunction(()=>document.getElementById('arm-state').textContent.startsWith('Trial ended.'));
    assert(await p.isHidden('#app'));
    assert.deepEqual(issues,[]);
    return record;
  } finally { await browser.close(); }
}

(async()=>{
  assert.deepEqual(process.argv.slice(2),['--guest'],'Pass --guest to boot the private QNX appliance.');
  const folder=fs.mkdtempSync(path.resolve('out/arm-room-'));
  const child=spawn('./Arm.command',['--no-open'],{stdio:['ignore','pipe','inherit']});
  const closed=new Promise((resolve,reject)=>{
    child.once('error',reject);
    child.once('exit',(code,signal)=>resolve([code,signal]));
  });
  try{
    let verified=false;
    const up=new Promise((resolve,reject)=>{
      const lines=createInterface({input:child.stdout});
      lines.on('line',line=>{
        console.log(line);
        if(line.startsWith('Both Arm speech workers verified')) verified=true;
        const match=/^Earshot local room (http:\/\/127\.0\.0\.1:\d+\/live\.html) /.exec(line);
        if(match) resolve(match[1]);
      });
      child.once('exit',()=>reject(new Error('Guest stopped before startup.')));
    });
    const url=await bounded(up,100000,'Waiting for QNX took too long.');
    assert(verified);
    const result=await check(url,folder);
    assert.deepEqual(await bounded(closed,25000,'QNX did not shut down.'),[0,null]);
    fs.writeFileSync(path.join(folder,'check.json'),JSON.stringify(result,null,2)+'\n');
    console.log('Verified both workers, 9 widths, local controls, pause, restart, replay and session shutdown.',result,folder);
  } finally {
    if(child.exitCode===null && child.signalCode===null) {
      child.kill('SIGINT');
      await bounded(closed,25000,'Check private guest cleanup.');
    }
  }
})().catch(error=>{console.error(error);process.exitCode=1;});

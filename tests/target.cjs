/* Choose every word in order. A late signal stays in the report.
 * Exercise real QNX on built-in recordings only. No microphone or sound device. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright-core');
const {saved}=require('./inspect_helpers.cjs');
const words=require('../docs/evidence/field/word-choice.json').takes.map(row=>row.chosen);
const text=require('../site/listen/crash/index.json').words;
const wav=fs.readFileSync(path.resolve(__dirname,'../site/listen/crash/word-in.wav'));
const input=wav.subarray(wav.indexOf('data')+8);
const [base,folder]=process.argv.slice(2);

function evidence(name,info,receipt,latest){
  const {ticks,event,first,blocks}=info;
  assert.deepEqual([first,blocks,event.kind,info.scene],[197,1333,'kill','talk_with_friend']);
  assert.deepEqual(receipt,{serial:latest.action_serial,old:latest.action_pid,new:latest.ai_pid});
  assert.equal(latest.ai_ready_pid,latest.ai_pid);
  assert.notEqual(receipt.old,receipt.new);
  assert.equal(info.replacement,undefined);
  const [,start,end]=text.find(([s])=>s.replace(/[^a-z]/g,'')===name);
  const i=ticks.findIndex(r=>r[1]>=event.ns);assert(i>0);
  const before=ticks[i-1],after=ticks[i];
  const elapsed=(event.ns-before[1])/(after[1]-before[1]);
  const at=6*(first+before[0]+elapsed*(after[0]-before[0]));
  const inside=at>=start*1000&&at<end*1000;
  return {name,at_ms:at,offset_ms:at-(start+end)*500,inside};
}

async function run(){
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const reports=[],errors=[],streams=[],requests=[];
  let latest;
  try{
    const page=await browser.newPage({viewport:{width:1290,height:940},reducedMotion:'reduce'});
    page.setDefaultTimeout(18000);
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{if(r.url().startsWith('http')&&!r.url().startsWith(base))errors.push(r.url())});
    page.on('websocket',ws=>{
      const url=new URL(ws.url());
      if(url.pathname==='/control'){
        ws.on('framesent',({payload})=>{
          const msg=JSON.parse(payload);
          if(msg.t==='chaos')requests.push(msg.action);
        });
        ws.on('framereceived',({payload})=>{
          const msg=JSON.parse(payload);
          if(msg.t==='stats')latest=msg;
        });
        return;
      }
      const shot={url,meta:[],audio:[],inspect:[]};
      streams.push(shot);
      ws.on('framereceived',({payload})=>{
        if(Buffer.isBuffer(payload))shot.audio.push(payload);
        else shot.meta.push(JSON.parse(payload));
      });
      ws.on('framesent',({payload})=>shot.inspect.push(payload));
    });
    const ready=()=>page.waitForFunction(()=>document.getElementById('connection').textContent==='QNX ready'&&
      !document.getElementById('word-start').disabled);
    const count=n=>page.waitForFunction(n=>+document.getElementById('count').textContent.replaceAll(',','')>=n,n);
    const visible=sel=>page.locator(sel).isVisible();
    await page.goto(base+'live.html#challenge');
    await ready();
    assert(await visible('#word-start'));
    assert.deepEqual(await page.locator('#word-choices button').allTextContents(),words);
    assert.equal(await page.innerText('#word-choices [aria-pressed=true]'),'sail');
    assert.equal(streams.length,0);
    const original=latest.action_serial;
    const guard=async()=>{
      assert.equal(requests.length,0);
      assert.equal(latest.action_serial,original);
      assert.equal(await visible('#target-result'),false);
    };
    await page.selectOption('#source','cafe');assert(!await visible('#challenge'));
    await page.selectOption('#source','talk_with_friend');
    await page.check('#forward');assert(!await visible('#challenge'));
    await page.uncheck('#forward');
    await page.click('#reset');
    await page.waitForFunction(()=>document.getElementById('fit').value==='normal'&&!document.getElementById('multi').checked);
    await ready();
    await page.locator('#word-choices button',{hasText:'ceased'}).click();
    await page.click('#start');
    await count(320);assert(!await visible('#word-start'));
    await page.click('#start');await ready();await guard();
    await page.locator('#word-choices button',{hasText:'capsize'}).click();
    await page.click('#word-start');await count(245);
    assert(await page.isDisabled('#source'));
    assert(await page.isDisabled('[data-test="kill_ai"]'));
    assert(await page.isDisabled('#inspect'));
    assert(await page.isDisabled('#rewind'));
    assert(await page.isHidden('#follow-audio'));
    await page.click('#word-start');
    await ready();await guard();
    assert.deepEqual(streams.map(s=>s.inspect),[[],[]]);
    let pid=latest.ai_pid;
    for(const [idx,name] of words.entries()){
      await ready();
      if(idx===1)await page.setViewportSize({width:375,height:813});
      if(idx===2)await page.setViewportSize({width:1220,height:890});
      await page.locator('#word-choices button',{hasText:name}).click();
      assert((await page.innerText('#word-start')).includes('“'+name+'”'));
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      const last=latest.action_serial;
      const take=streams.length;
      await page.click('#word-start');
      await count(35);
      assert.equal(await page.innerText('#word-start'),'Stop this take');
      await page.waitForFunction(()=>!document.getElementById('target-result').hidden||
        (!document.getElementById('word-start').disabled&&!document.getElementById('word-start').classList.contains('running')));
      if(!await visible('#target-result')){
        // A complete take can arrive while Web Crypto is checking the last hash.
        await page.waitForSelector('#target-result',{timeout:3000}).catch(()=>{});
      }
      assert(await visible('#target-result'),await page.innerText('#word-status')+' • '+await page.innerText('#inspect-state'));
      assert.equal(streams.length,take+1);
      const shot=streams[take];
      assert.equal(shot.url.pathname,'/listen');
      assert.equal(shot.url.searchParams.get('source'),'talk_with_friend');
      assert.equal(shot.url.searchParams.get('take'),'1');
      assert.deepEqual(shot.inspect,['inspect 1530']);
      assert.deepEqual(requests,Array(idx+1).fill('kill_ai'));
      assert.equal(latest.action_serial,last+1);
      assert.equal(shot.meta.length,2);assert.equal(shot.meta[0].can_inspect,true);
      const {take:info,replacement}=shot.meta[1];
      const report=evidence(name,info,replacement,latest);
      assert.equal(replacement.old,pid);pid=replacement.new;
      const summary=await page.innerText('#target-result h2');
      assert(summary.replaceAll('\u00a0',' ').includes((report.at_ms/1000).toFixed(3)+' s'));
      assert(summary.includes((report.inside?'inside':'outside')+' “'+name+'”'));
      assert.equal(await page.innerText('#word-status'),summary);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      const [d]=await Promise.all([page.waitForEvent('download'),page.locator('.tk-export a').click()]);
      const {info:download,counts,held,out,room}=saved(await d.path());
      assert.deepEqual(download,info);
      assert.ok(shot.audio.length>=1530);
      for(let seq=0;seq<1530;seq++){
        const packet=shot.audio[seq];
        assert.equal(packet.readUInt32LE(0),seq);
        const start=seq*768,offset=start-197*768;
        if(seq<1400)assert(packet.subarray(8,776).equals(input.subarray(start,start+768)));
        if(offset>=0){
          assert(packet.subarray(8,776).equals(room.subarray(offset,offset+768)));
          assert(packet.subarray(776).equals(out.subarray(offset,offset+768)));
        }
      }
      await d.delete();
      if(idx===1||name==='sail')await page.locator('#take-wrap').screenshot({path:path.join(folder,'target-'+name+'.png')});
      reports.push({...report,held,counts});
      fs.writeFileSync(path.join(folder,'target.json'),JSON.stringify(reports,null,2)+'\n');
      console.log(name,summary,counts);
      await page.click('#take-erase');
      await ready();
      assert(!await visible('#target-result'));
      assert.equal(await page.locator('#target-result').textContent(),'');
      assert(!/signal|worker|inside|outside/i.test(await page.innerText('#word-status')));
    }
    assert.equal(streams.length,words.length+2);
    assert.equal(latest.action_serial,original+words.length);
    assert.deepEqual(errors,[]);
    console.log('PASS ordinary start, cancellation, eight single QNX replacements, both saved PCM channels. Inside',reports.filter(r=>r.inside).length,'of',words.length);
  }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1});

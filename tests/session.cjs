// Synthetic answers only. Exercise every stimulus in muted Chrome and the actual file:// copy.
'use strict';
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs'),crypto=require('node:crypto');
const {pathToFileURL}=require('node:url');
const forms=require('../web/session/forms.json');
const items=require('../web/session/items.json');
const sha=data=>crypto.createHash('sha256').update(data).digest('hex');
const material=require('../docs/evidence/field/session.json');
const url=pathToFileURL(path.resolve('site/session.html')).href;
const digest=sha(fs.readFileSync('docs/evidence/field/session.json'));
const asFile=(record,sha256=sha(JSON.stringify(record)))=>({
  name:'answers.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify({record,sha256}))
});
(async()=>{
  const [base,folder]=process.argv.slice(2);
  assert.match(base,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const errors=[],all=[],receipts=[];
  try{
    const p=await browser.newPage({acceptDownloads:true,viewport:{width:1150,height:875},reducedMotion:'reduce'});
    p.setDefaultTimeout(11000);
    p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
    p.on('request',r=>{
      if(![url,base+'session.html'].includes(r.url())||r.method()!=='GET')errors.push(r.url().slice(0,144));
    });
    await p.addInitScript(()=>{
      const play=HTMLMediaElement.prototype.play;
      window.lastClip=null;
      window.speed=12;
      HTMLMediaElement.prototype.play=function(){
        window.lastClip=this;
        window.clipB64=this.src.split(',').at(-1);
        this.playbackRate=window.speed;
        return play.call(this);
      };
    });
    async function layout(name){
      for(const width of [320,390,768,820,1100]){
        await p.setViewportSize({width,height:888});
        assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),name+' '+width);
        if(width===390||width===1100)await p.screenshot({path:path.join(folder,name+'-'+width+'.png')});
      }
    }
    async function listen(){
      await p.click('#play');
      await p.waitForSelector('#options button');
      return sha(Buffer.from(await p.evaluate(()=>clipB64),'base64'));
    }
    async function save(){
      const [d]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);
      const f=JSON.parse(fs.readFileSync(await d.path()));
      await d.delete();
      assert.equal(sha(JSON.stringify(f.record)),f.sha256);
      assert.equal(f.record.version,digest);
      assert.deepEqual(Object.keys(f.record).sort(),['answers','code','form','stops','version']);
      return f.record;
    }
    await p.goto(base+'session.html');
    await layout('session');
    await p.click('#practice');
    await p.click('#begin');
    assert.ok(await p.evaluate(()=>lastClip.paused));
    await p.evaluate(()=>{window.speed=1});
    await p.click('#play');
    assert.ok(await p.isHidden('#choices'));
    await p.waitForFunction(()=>lastClip.currentTime>.05);
    await p.click('#play');
    assert.match(await p.innerText('#status'),/excluded/);
    await p.click('#end');
    await p.click('#stay');
    assert.equal(await p.innerText('#verb'),'Try again');
    await p.click('#play');
    await p.click('#end');
    assert.ok(await p.evaluate(()=>lastClip.paused));
    await p.click('#discard');
    assert.equal(await p.innerText('#question'),'');
    assert.ok(await p.isVisible('#welcome'));
    await p.goto(url);
    const found=new Set();
    let interrupted;
    for(const form of ['A','B','C','D','B']){
      const retry=receipts.length===4;
      await p.check('input[value="'+form+'"]');
      await p.click('#begin');
      let answers='';
      for(let i=0;i<24;i++){
        if(i&&i%6===0){
          assert.ok(await p.isVisible('#break'));
          await p.click('#resume');
        }
        const q=forms[form][i];
        const item=items.find(row=>row.id===q.item);
        assert.equal(await p.innerText('#question'),item.question);
        assert.ok(await p.isHidden('#choices')&&await p.isHidden('#finish'));
        assert.equal(await p.locator('#options button').count(),0);
        assert.match(await p.innerText('#count'),new RegExp('Form '+form+' / '+(i+1)+' of 24','i'));
        if(!i&&form==='A'){
          await layout('session-question');
          await p.evaluate(()=>{window.speed=1});
        }
        if(i===3&&retry){
          await p.click('#play');
          await p.evaluate(()=>lastClip.pause());
          await p.waitForFunction(()=>document.getElementById('verb').textContent==='Try again');
        }
        const key=await listen();
        assert.equal(key,material.clips[q.item].tracks[q.mode].mp3_sha256);
        found.add(key);
        if(!i&&form==='A'){
          await layout('session-options');
          await p.evaluate(()=>{window.speed=12});
        }
        const options=p.locator('#options button');
        assert.deepEqual(await options.allTextContents(),[...q.choices.map(i=>item.answers[i]),'Couldn’t tell']);
        const choice={A:q.choices.indexOf(0),B:q.choices.indexOf(1),C:3,D:q.choices.indexOf(0)}[form];
        answers+=choice===3?'?':String(choice);
        await options.nth(choice).click();
      }
      assert.ok(await p.isVisible('#finish'));
      assert.equal(await p.isVisible('#interrupted'),retry);
      assert.equal(await p.innerText('#total'),(['A','D'].includes(form)?24:0)+' details caught.');
      await p.click('#answers summary');
      assert.equal(await p.locator('#lines li').count(),24);
      if(form==='A')await layout('session-results');
      const record=await save();
      assert.equal(record.form,form);
      assert.equal(record.answers,answers);
      assert.equal(record.stops,retry?'0001'+'0'.repeat(20):'0'.repeat(24));
      if(retry)interrupted=record;
      else{
        receipts.push(record);
        all.push(asFile(record));
        if(form==='A')assert.deepEqual(await save(),record);
      }
      await p.click('#forget');
      assert.ok(await p.isVisible('#welcome')&&await p.isHidden('#finish'));
      assert.equal(await p.locator('#lines li').count(),0);
      assert.equal(await p.locator('#results').textContent(),'');
    }
    assert.equal(found.size,96);
    await p.click('#analyze summary');
    async function combine(files){
      await p.setInputFiles('#files',files);
      await p.waitForFunction(()=>document.querySelector('#analysis').textContent.includes('invalid'));
    }
    await combine(all.slice(0,3));
    assert.equal(await p.locator('#analysis table').count(),0);
    const first=receipts[0];
    await combine([...all,all[0],asFile(interrupted),asFile({...first,version:'0'.repeat(64)}),
      asFile({...first,form:'E'}),asFile({...first,answers:'1'.repeat(24)},sha(JSON.stringify(first))),
      asFile({...first,extra:true}),asFile({...first,answers:'0'.repeat(23)}),
      asFile({...first,stops:'8'.repeat(24)}),asFile({...first,code:'x'.repeat(3000)}),
      {name:'empty.json',mimeType:'application/json',buffer:Buffer.from('[')}]);
    assert.match(await p.innerText('#analysis'),/8 invalid or incompatible · 1 repeated · 1 interrupted/);
    assert.deepEqual(await p.locator('#analysis td').allTextContents(),Array(4).fill(['12','6']).flat());
    await layout('session-summary');
    await p.click('#clear');
    assert.equal(await p.innerText('#analysis'),'');
    assert.deepEqual(await p.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0]);
    assert.deepEqual(errors,[]);
    console.log('PASS all 96 unique tracks, four forms, interruption, answer checking and local files. Synthetic responses only.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

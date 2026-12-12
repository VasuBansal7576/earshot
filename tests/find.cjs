/* Stopped replay. Real QNX only with --guest. All audio is a public reader
 * or a saved six-second stereo stream. No system microphone or speakers. */
'use strict';
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const [base,folder,mode]=process.argv.slice(2),guest=mode==='--guest';
assert.match(base,/^http:\/\/127\.0\.0\.1:\d+\/$/);

async function fixture(p){
  const state={t:'stats',engine:'onnxruntime',pipeline:'core_real',safety_engine:'core_real',high_res_timer:1,
    src:'BIG',streaming:0,source_sessions:0,ai_pid:101,ai_ready_pid:101,small_pid:55,small_ready_pid:55,
    action_serial:3,preset:'cafe',profile:'normal',g_voice_db:6,g_rest_db:-20,tracks:0,horn:0,stopped_pid:0,
    intervals_over_12ms:0,safety_missing:0,restarts:0};
  const source=['in','out'].map(k=>{
    const w=fs.readFileSync('site/listen/controller/'+k+'.wav');
    return w.subarray(w.indexOf('data')+8);
  });
  await p.route(base+'live.html',async r=>{
    const response=await r.fetch(),html=await response.text();
    const body=html.includes('data-words="1"')?html:html.replace('<body data-local="1"','<body data-local="1" data-words="1"');
    await r.fulfill({response,body});
  });
  let stats;
  await p.routeWebSocket('**/*',ws=>{
    if(ws.url().endsWith('/control')){
      stats=()=>ws.send(JSON.stringify(state));
      stats();return;
    }
    assert(ws.url().includes('/listen?source=talk_with_friend'));
    state.streaming=1;state.source_sessions++;stats();
    ws.send(JSON.stringify({rate:16000,frames:96,source:'talk_with_friend',can_inspect:false}));
    let i=0;
    const timer=setInterval(()=>{
      if(i>=410){clearInterval(timer);return}
      for(let j=0;j<5;j++,i++){
        const packet=Buffer.alloc(1544);
        packet.writeUInt32LE(i);
        source[0].copy(packet,8,i*768,(i+1)*768);
        source[1].copy(packet,776,i*768,(i+1)*768);
        ws.send(packet);
      }
    },27);
    ws.onClose(()=>{clearInterval(timer);state.streaming=0;stats()});
  });
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  let release;
  try{
    const p=await browser.newPage({permissions:[],viewport:{width:1340,height:940},reducedMotion:'reduce'});
    const errors=[],payloads=[];
    p.setDefaultTimeout(guest?25000:8000);
    p.on('pageerror',e=>errors.push(e.message));
    p.on('request',r=>{
      if(/^blob:/.test(r.url()))return;
      if(!r.url().startsWith(base))errors.push('Unexpected external request');
      if(r.method()==='POST'){
        assert.equal(r.url(),base+'words');
        assert.equal(r.headers()['x-earshot-words'],'compare');
        payloads.push(r.postDataBuffer());
      }
    });
    if(!guest)await fixture(p);
    let trial=guest?'guest':'invalid';
    const barrier=new Promise(resolve=>{release=resolve});
    await p.route(base+'words',async r=>{
      if(trial==='guest')return r.continue();
      const blocks=r.request().postDataBuffer().length/1536;
      const word={text:'first',start:440,end:795};
      const json={blocks,room:[word,{text:'one',start:810,end:1240}],speech:[]};
      if(trial==='invalid')json.room[1].text='<bad>';
      if(trial==='busy')return r.fulfill({status:409});
      if(trial==='late')await barrier;
      return r.fulfill({json});
    });
    const status=regex=>p.waitForFunction(re=>new RegExp(re).test(document.getElementById('find-status').textContent),regex);
    const send=async()=>{
      await p.check('#find-allow');
      await p.click('#find-go');
      assert(!(await p.isChecked('#find-allow')));
    };
    await p.goto(base+'live.html');
    await p.waitForFunction(()=>document.getElementById('connection').textContent==='QNX ready');
    if(guest){
      assert.equal(await p.getAttribute('body','data-words'),'1','Prepare the optional model with make lookup-build.');
      await p.selectOption('#source','recording');
      await p.setInputFiles('#file','site/audio/kitchen/line-14.wav');
    }
    assert(!(await p.isVisible('#find')));
    await p.click('#start');
    await p.waitForFunction(n=>Number(document.getElementById('count').textContent.replaceAll(',',''))>=n,guest?990:380);
    assert(!payloads.length);
    await p.click('#rewind');
    await p.locator('#find summary').click();
    assert(await p.isDisabled('#find-go'));
    const clips=await p.evaluate(async()=>{
      const files=[];
      for(const id of ['save-in','save-out']){
        const b=await (await fetch(document.getElementById(id).href)).arrayBuffer();
        const digest=await crypto.subtle.digest('SHA-256',b.slice(44));
        files.push({length:b.byteLength-44,sha:Array.from(new Uint8Array(digest)).join(',')});
      }
      return files;
    });
    assert(!payloads.length);
    if(!guest){
      await send();await status('did not finish');
      assert.equal(await p.locator('#find-answer button').count(),0);
      trial='busy';await send();await status('other stream');
      trial='valid';
    }
    await send();
    await p.locator('#find-answer:visible').waitFor();
    await status('Select a guess');
    const first=p.locator('.find-words button').first();
    const size=await p.locator('.find-words button').count();
    assert(size>=2);
    for(const buf of payloads){
      assert.equal(buf.length,2*clips[0].length);
      clips.forEach((c,i)=>{
        const section=buf.subarray(i*c.length,(i+1)*c.length);
        const digest=require('node:crypto').createHash('sha256').update(section).digest();
        assert.equal([...digest].join(','),c.sha);
      });
    }
    assert.equal(payloads.length,guest?1:3);
    await first.focus();await first.press('Enter');
    await p.waitForFunction(()=>document.getElementById('rp-state').textContent.includes('First · Room'));
    assert(await p.evaluate(()=>document.getElementById('replay').paused));
    await p.waitForFunction(()=>document.getElementById('rp-state').textContent.includes('Second · Earshot'));
    assert.equal(await first.getAttribute('aria-pressed'),'true');
    await p.click('#rp-play');
    await p.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
    const issues=await p.evaluate(async()=>{
      const results=await axe.run('#receipt',{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}});
      return results.violations.map(v=>[v.id,v.nodes.map(n=>n.target)]);
    });
    assert.deepEqual(issues,[]);
    for(const w of [320,375,390,500,700,840,860,1050,1290]){
      await p.setViewportSize({width:w,height:850});
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'width '+w);
      if(w===390||w===1290)await p.locator('#receipt').screenshot({path:path.join(folder,'guess-'+w+'.png')});
    }
    await p.click('#find-clear');
    assert(!(await p.isVisible('#find-answer')));
    assert.equal(await p.locator('#find-answer button').count(),0);
    if(!guest){
      trial='late';
      const pending=p.waitForRequest(base+'words');
      await send();await pending;
      assert(await p.isDisabled('#start'));
      await p.click('#forget');release();
    }else await p.click('#forget');
    assert(!(await p.isVisible('#receipt')));
    assert.equal(await p.locator('#find-answer button').count(),0);
    assert(!(await p.isChecked('#find-allow')));
    assert.deepEqual(errors,[]);
    console.log('PASS',guest?'restricted QNX word helper':'mocked QNX answer, refusal, malformed reply and late erase',
      size,'guesses, stopped WAV identities, explicit choice, two-pass cue, 9 widths, automated accessibility and clearing.');
  }finally{release?.();await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});

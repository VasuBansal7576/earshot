/* Review a Studio mix without any authority until an explicit press. */
'use strict';
const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const path=require('node:path');

(async()=>{
  const [base,folder,mode]=process.argv.slice(2);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const errors=[];
  const page=async()=>{
    const p=await browser.newPage({viewport:{width:1270,height:930},reducedMotion:'reduce'});
    p.on('pageerror',e=>errors.push(e.message));
    p.on('request',r=>{if(/^https?:/.test(r.url())&&!r.url().startsWith(base))errors.push(r.url())});
    p.setDefaultTimeout(8300);
    return p;
  };
  const state=()=>({t:'stats',engine:'onnxruntime',pipeline:'core_real',safety_engine:'core_real',high_res_timer:1,
    src:'BIG',streaming:0,ai_pid:101,ai_ready_pid:101,small_pid:55,small_ready_pid:55,
    preset:'cafe',profile:'mild',g_voice_db:6,g_rest_db:-20,tracks:0,horn:0,
    gains:Array.from({length:20},(_,i)=>i===17?6:-20),meter:Array(20).fill(-120),meter_mask:0});
  const ready=p=>p.waitForFunction(()=>document.querySelector('#connection').textContent==='QNX ready');
  const enabled=p=>p.locator('#carry-apply:enabled').waitFor();
  const status=(p,re)=>p.waitForFunction(test=>new RegExp(test).test(document.querySelector('#carry-state').textContent),re);
  const levels=Array.from({length:21},(_,i)=>i===17?8:i===20?-23:i===2?-60:(i%14)-9);
  try{
    const p=await page();
    await p.route('**/status',route=>route.fulfill({json:{available:false}}));
    let report,received=[];
    const wsMessages=[];
    await p.routeWebSocket('**/*',ws=>{
      wsMessages.push(ws.url().slice(base.length-2));
      assert.ok(ws.url().endsWith('/control'));
      report=s=>ws.send(JSON.stringify(s));
      ws.onMessage(m=>received.push(JSON.parse(String(m))));
      report(state());
    });
    await p.goto(base+'studio.html?scene=14');
    await p.waitForSelector('#play:enabled');
    const code=await p.evaluate(x=>EarshotMix.encode({profile:3,levels:x}),levels);
    for(let i=0;i<levels.length;i++)await p.fill('#ch'+i,String(levels[i]));
    await p.selectOption('#profile','3');
    const link=await p.getAttribute('#mix-link','href');
    assert.equal(new URL(link,base).searchParams.get('mix'),code);
    assert.equal(await p.getAttribute('#live-levels','href'),'live.html#mix=0'+code.slice(1));
    await p.click('#live-levels');await ready(p);
    await enabled(p);
    assert.ok(await p.isVisible('#carry-table'));
    assert.equal(await p.locator('#carry-table div').count(),21);
    assert.equal(await p.inputValue('#fit'),'mild');
    const changeLink=async hash=>p.evaluate(h=>{location.hash=h},hash);
    await changeLink('mix=invalid');await status(p,'invalid');
    assert.ok(await p.isDisabled('#carry-apply'));
    await changeLink('mix='+code);await enabled(p);
    assert.equal(await p.inputValue('#carry-input'),code);
    await changeLink('carry');
    await p.waitForFunction(()=>!document.querySelector('#carry-input').value);
    assert.ok(await p.isDisabled('#carry-apply'));
    await changeLink('mix=0'+code.slice(1));await enabled(p);
    assert.deepEqual(received,[]);
    for(const w of [320,360,390,550,720,840,860,975,1280]){
      await p.setViewportSize({width:w,height:900});
      assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'width '+w);
      if(w===390||w===1280)await p.locator('#carry').screenshot({path:path.join(folder,'carry-'+w+'.png')});
    }
    for(const bad of ['javascript:alert(1)',code+'0',code.slice(0,41)+'zz',
       'http://user@localhost/studio.html?mix='+code,'https://example.org/no?mix='+code,
       base+link+'&mix='+code,'file:///studio.html?mix='+code]){
      await p.fill('#carry-input',bad);
      assert.ok(await p.isDisabled('#carry-apply'));await status(p,'invalid');
    }
    const imported='https://example.org/a/'+link;
    await p.fill('#carry-input',imported);await enabled(p);
    report({...state(),streaming:1});
    await status(p,'Stop playback');
    assert.ok(await p.isDisabled('#carry-apply'));
    report(state());await enabled(p);
    await p.check('#forward');await status(p,'Face forward');
    await p.uncheck('#forward');await enabled(p);
    assert.deepEqual(received,[]);
    await p.click('#carry-apply');
    assert.ok(await p.isDisabled('#start'));
    assert.ok(await p.isDisabled('#carry-apply'));
    assert.ok(await p.isDisabled('#reset'));
    assert.ok(await p.isDisabled('#speech'));
    await status(p,'Checking the levels');
    await changeLink('mix='+code);
    await p.waitForFunction(()=>location.hash.startsWith('#mix=3'));
    assert.equal(await p.inputValue('#carry-input'),imported);
    report({...state(),tracks:1,gains:levels.slice(0,20),g_voice_db:8});
    await status(p,'Checking the levels');
    report({...state(),tracks:1,gains:levels.slice(0,20),g_voice_db:8,g_rest_db:-23,preset:'custom'});
    await status(p,'confirmed all');
    assert.equal(await p.inputValue('#carry-input'),code);
    assert.equal(received.length,21);
    assert.deepEqual(received[0],{t:'set',g_voice_db:8,g_rest_db:-23});
    assert.deepEqual(received.at(-1),{t:'tracks',value:'on'});
    assert.ok(received.slice(1,-1).every(cmd=>cmd.t==='tracks'&&Number(cmd.value.split(' ')[1])===levels[Number(cmd.value.split(' ')[0])]));
    await p.click('#carry-undo');
    report(state());await status(p,'confirmed your previous');
    assert.deepEqual(received.slice(-2),[{t:'preset',name:'cafe'},{t:'tracks',value:'off'}]);
    await p.click('#carry-apply');report({t:'event',msg:'Rejected setting'});await status(p,'Could not confirm');
    await enabled(p);await p.click('#carry-apply');await status(p,'Could not confirm');
    assert.ok(await p.isEnabled('#start'));
    assert.ok(received.every(x=>['tracks','set','preset'].includes(x.t)));
    await p.close();
    assert.equal(wsMessages.length,1);
    console.log('PASS 21-level review, profile isolation, malformed and ambiguous links, blocked transfers, rejection, timeout, undo and nine viewport widths.');
    if(mode==='--guest'){
      const g=await page();
      const sent=[];
      let stats;
      g.on('websocket',ws=>{
        if(!ws.url().endsWith('/control'))return;
        ws.on('framesent',e=>sent.push(JSON.parse(e.payload)));
        ws.on('framereceived',e=>{
          const data=JSON.parse(e.payload);
          if(data.t==='stats')stats=data;
        });
      });
      await g.goto(base+'live.html#mix='+code);
      await ready(g);
      assert.deepEqual(sent,[]);
      assert.ok(!stats.streaming);
      await g.click('#reset');
      await g.waitForFunction(()=>document.getElementById('speech').value==='6'&&
        document.getElementById('fit').value==='normal'&&!document.getElementById('multi').checked);
      await enabled(g);
      try{
        await g.click('#carry-apply');await status(g,'confirmed all');
        assert.deepEqual([...stats.gains,stats.g_rest_db],levels);
        assert.equal(stats.tracks,1);
        assert.equal(stats.profile,'normal');
        assert.equal(stats.streaming,0);
        const restore=async()=>{
          await g.click('#carry-undo');await status(g,'confirmed your previous');
          assert.equal(stats.tracks,0);assert.equal(stats.preset,'cafe');
          assert.deepEqual(stats.gains,state().gains);assert.equal(stats.g_rest_db,-20);
        };
        await restore();
        await g.click('#carry-apply');await status(g,'confirmed all');
        await g.fill('#speech','1');
        await status(g,'changed again');
        assert.ok(await g.isHidden('#carry-undo'));
        assert.equal(stats.g_voice_db,1);
        console.log('PASS live guest echoed all gains and original preset. Later changes cancel stale undo.');
      }finally{
        await g.click('#reset');
        await g.waitForFunction(()=>document.getElementById('speech').value==='6'&&!document.getElementById('multi').checked);
        await g.close();
      }
    }
    assert.deepEqual(errors,[]);
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

/* The Python driver pins the second listener to 127.0.0.1 even with --guest. */
'use strict';
const assert=require('node:assert/strict'),path=require('node:path');
const {chromium,webkit,firefox}=require('playwright-core');
const {spawnSync}=require('node:child_process');
const [base,folder,guest]=process.argv.slice(2);

(async()=>{
  const name=process.env.EARSHOT_PAIR_ENGINE||'chrome';
  const browser=name==='chrome'?await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']}):
    await ({webkit,firefox})[name].launch({headless:true});
  const faults=[],sockets=[];
  let last;
  async function tab(width,height){
    const p=await browser.newPage({viewport:{width,height},reducedMotion:'reduce'});
    p.setDefaultTimeout(9500);
    p.on('pageerror',e=>faults.push(e.message));
    await p.route('**/*',r=>{
      const url=new URL(r.request().url());
      // WebKit reports object URLs here when rendering local previews.
      if(url.protocol==='blob:'&&/^http:\/\/127\.0\.0\.1:\d+$/.test(url.origin))return r.continue();
      if(url.hostname!=='127.0.0.1'||url.protocol!=='http:'){
        faults.push('Non-loopback request '+url.protocol+' '+url.origin);
        return r.abort();
      }
      return r.continue();
    });
    p.on('websocket',ws=>{
      const url=new URL(ws.url());
      if(url.hostname!=='127.0.0.1')faults.push('Non-loopback socket');
      sockets.push(url.pathname.split('/').pop());
      if(url.pathname==='/control')ws.on('framereceived',({payload})=>{
        const msg=JSON.parse(payload);if(msg.t==='stats')last=msg;
      });
    });
    return p;
  }
  const axe=async(p,selector)=>{
    if(!await p.evaluate(()=>!!window.axe))await p.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
    const violations=await p.evaluate(async root=>(await axe.run(document.querySelector(root),{
      runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}
    })).violations.map(v=>[v.id,v.nodes.map(x=>x.target)]),selector);
    assert.deepEqual(violations,[]);
  };
  const fits=async(p,selector)=>assert.equal(await p.evaluate(root=>[document.documentElement,document.querySelector(root)]
    .some(n=>n.scrollWidth>n.clientWidth+1),selector),false);
  try{
    const mac=await tab(1280,890);
    const phone=await tab(375,820);
    await mac.goto(base+'live.html');
    await mac.waitForFunction(()=>document.getElementById('connection').textContent==='QNX ready');
    await mac.click('#pair-toggle');
    await mac.locator('dialog[open]').waitFor();
    assert(await mac.isDisabled('#pair-start'));
    await axe(mac,'#pair-panel');
    await mac.keyboard.press('Escape');
    assert.deepEqual(sockets,['control']);
    await mac.selectOption('#source','recording');
    await mac.click('#pair-toggle');await mac.check('#pair-ok');
    assert(await mac.isDisabled('#pair-start'));
    await mac.click('#pair-x');
    await mac.selectOption('#source','talk_with_friend');
    await mac.click('#pair-toggle');
    assert(!await mac.isChecked('#pair-ok'));
    assert(await mac.isDisabled('#pair-start'));
    await mac.check('#pair-ok');
    const start=async()=>{
      await mac.click('#pair-start');
      await mac.locator('#pair-invite:visible').waitFor();
      const link=await mac.textContent('#pair-url');
      assert.equal(new URL(link).hostname,'127.0.0.1');
      return link;
    };
    const invite=await start();
    const qr=path.join(folder,'pair-qr.png');
    await mac.locator('#pair-qr').screenshot({path:qr});
    if(process.platform==='darwin'){
      const scan=path.join(folder,'scan');
      const result=spawnSync('clang',['-fobjc-arc','-framework','CoreImage','-framework','Foundation',
        'tests/scan_invite.m','-o',scan]);
      assert.equal(result.status,0,String(result.stderr));
      assert.equal(spawnSync(scan,[qr],{input:invite}).status,0,'Decode the displayed code');
    }
    await mac.locator('#pair-panel').screenshot({path:path.join(folder,'pair-invite.png')});
    await mac.click('#pair-address summary');
    for(const width of [320,375,600,840,1024,1280]){
      await mac.setViewportSize({width,height:width<400?650:890});
      await fits(mac,'#pair-panel');
    }
    await axe(mac,'#pair-panel');
    await mac.click('#pair-address summary');
    await phone.goto(invite);
    await fits(phone,'main');await axe(phone,'main');
    const controller=()=>phone.locator('#join').click();
    await controller();
    await phone.locator('#code:visible').waitFor();
    await mac.locator('#pair-digits:visible').waitFor();
    const digits=await phone.textContent('#code');
    assert.match(digits,/^\d{4}$/);assert.equal(await mac.textContent('#pair-digits'),digits);
    assert.equal(await mac.textContent('#pair-url'),'');
    await fits(phone,'main');
    await axe(mac,'#pair-panel');
    await axe(phone,'main');
    await phone.screenshot({path:path.join(folder,'pair-phone.png')});
    await mac.locator('#pair-panel').screenshot({path:path.join(folder,'pair-approve.png')});
    await mac.click('#pair-allow');
    await phone.locator('#hdr-conn.live').waitFor();
    await mac.waitForFunction(()=>document.getElementById('pair-title').textContent==='Phone connected.');
    assert.notEqual(phone.url(),invite);
    assert.equal(new URL(phone.url()).origin,new URL(invite).origin);
    // The original controller URL cannot be opened by a different browser.
    const copy=await mac.request.get(phone.url());
    assert.equal(copy.status(),403);
    await mac.click('#pair-done');
    assert.equal(await mac.isVisible('#challenge'),false);
    assert(await mac.isDisabled('#forward'));
    assert(await mac.locator('#source option[value=microphone]').isDisabled());
    assert(await mac.locator('#source option[value=recording]').isDisabled());
    assert(!await mac.locator('#source option[value=park]').isDisabled());
    const before=last,previous=before.g_voice_db,prior=before.preset;
    const dir=previous<12?'ArrowRight':'ArrowLeft';
    const voice=phone.locator('#slider-voice');
    const valueChanged=async target=>mac.waitForFunction(n=>+document.getElementById('speech').value===n,target);
    try{
      await voice.press(dir);
      await valueChanged(previous+(dir==='ArrowRight'?1:-1));
    }finally{
      // Sending a second fader change before the preset acknowledgement
      // reaches the Mac restores the level but silently selects "custom".
      if(['cafe','street','focus','home','nature','raw'].includes(prior)){
        await phone.click('[data-preset="'+prior+'"]');
      }else{
        await voice.evaluate((el,v)=>{el.value=String(v);el.dispatchEvent(new Event('input'))},previous);
      }
      await valueChanged(previous);
      for(const key of ['preset','g_voice_db','g_rest_db','gains','profile','tracks','horn'])
        assert.deepEqual(last[key],before[key],'Restore QNX '+key);
    }
    await mac.click('#pair-toggle');
    await mac.click('#pair-stop');
    await mac.locator('#pair-setup:visible').waitFor();
    await phone.locator('#hdr-conn.offline').waitFor();
    assert.equal(await mac.textContent('#pair-digits'),'');
    assert.equal(await mac.textContent('#pair-url'),'');
    await mac.click('#pair-x');
    assert(!await mac.locator('#source option[value=microphone]').isDisabled());
    assert(await mac.isVisible('#challenge'));
    await phone.close();
    await mac.click('#pair-toggle');await mac.check('#pair-ok');
    const again=await start();
    assert.notEqual(invite,again);
    await mac.keyboard.press('Escape');
    await mac.waitForFunction(()=>document.getElementById('pair-label').textContent==='Use your phone');
    assert.deepEqual(faults,[]);
    assert.deepEqual(sockets.slice(0,4),['control','pair','join','ws']);
    assert(!sockets.some(s=>s==='listen'));
    console.log('PASS',name,guest?'QNX':'simulated service','on loopback, separate phone browser, same code, live gain and restore, expiry controls, 6 widths, keyboard and automated accessibility.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

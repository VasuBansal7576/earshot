// Verify every return, matched playback, shuffle, label reveal and the handoff to Studio.
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),path=require('node:path');
const data=require('../docs/evidence/field/presets.json');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const p=await browser.newPage({viewport:{width:1280,height:920},reducedMotion:'reduce'});
    p.setDefaultTimeout(12000);
    const errors=[],files=[];
    p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
    p.on('request',r=>{
      if(!r.url().startsWith(origin)||r.method()!=='GET')errors.push(r.url());
      if(r.url().includes('/audio/presets/'))files.push(r.url().split('/').at(-1));
    });
    p.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])});
    await p.addInitScript(()=>{
      const start=AudioBufferSourceNode.prototype.start;
      const set=AudioBufferSourceNode.prototype.connect;
      AudioBufferSourceNode.prototype.connect=function(gain,...args){
        if(gain instanceof GainNode)this.monitor=gain;
        return set.call(this,gain,...args);
      };
      AudioBufferSourceNode.prototype.start=function(at,offset,...args){
        const x=this.buffer;
        let e=0;
        for(let ear=0;ear<x.numberOfChannels;ear++)for(const v of x.getChannelData(ear))e+=v*v;
        const log=window.starts??=[];
        log.push({at,offset,samples:x.length,rate:x.sampleRate,channels:x.numberOfChannels,
          power:e/x.length/x.numberOfChannels,node:this.monitor});
        return start.call(this,at,offset,...args);
      };
    });
    const ready=()=>p.waitForSelector('#listen-set:enabled');
    const shot=name=>p.screenshot({path:path.join(folder,'preset-'+name+'.png'),animations:'disabled'});
    const layout=async name=>{
      for(const width of [320,330,360,375,390,450,540,740,840,875,920,1080,1280]){
        await p.setViewportSize({width,height:920});
        const actual=await p.evaluate(()=>document.documentElement.scrollWidth);
        assert.ok(actual<=width+1,'overflow at '+width+' → '+actual);
        if([1280,390].includes(width))await shot(name+'-'+width);
      }
    };
    const match=async slot=>{
      const button=p.locator('[data-slot="'+slot+'"]');
      await button.click();
      assert.equal(await button.getAttribute('aria-pressed'),'true');
    };
    // Data request is lazy. Merely opening another activity loads no FLAC.
    await p.goto(origin+'compare.html');
    assert.equal(files.length,0);
    // Same length with damaged bytes must also fail when Web Crypto is available.
    await p.route('**/kitchen-nature.flac',async route=>{
      const r=await route.fetch(),body=await r.body();
      body[body.length-1]^=1;
      await route.fulfill({response:r,body});
    },{times:1});
    await p.click('#format-presets');
    await p.waitForSelector('#retry-set:visible');
    assert.ok(await p.isDisabled('#listen-set'));
    await p.click('#retry-set');
    await ready();
    assert.equal(await p.getAttribute('#format-presets','aria-current'),'page');
    assert.ok(await p.isHidden('#recipe'));
    assert.deepEqual(await p.locator('#preset-choices button').allTextContents(),Array.from('ABCDEF'));
    await layout('hidden');
    let studio=null;
    const keys={Flat:'raw',Focus:'focus',Street:'street',Home:'home','Café':'cafe',Nature:'nature'};
    for(const name of ['kitchen','park']){
      await p.click('[data-space="'+name+'"]');
      await ready();
      assert.equal(await p.inputValue('#audition-seek'),'0');
      const room=data.rooms[name];
      await p.evaluate(()=>{window.starts=[]});
      await p.click('#listen-set');
      await p.waitForFunction(()=>Number(document.querySelector('#audition-seek').value)>30);
      const starts=await p.evaluate(()=>starts.map(({node,...rest})=>rest));
      assert.equal(starts.length,7);
      assert.equal(new Set(starts.map(s=>s.at)).size,1);
      assert.ok(starts.every(s=>s.offset===0&&s.samples===95936&&s.rate===16000&&s.channels===2));
      const expected=Object.values(room.audio).map(c=>10**(c.rms_dbfs/10)).sort((a,b)=>a-b);
      const actual=starts.map(s=>s.power).sort((a,b)=>a-b);
      actual.forEach((x,i)=>assert.ok(Math.abs(x-expected[i])<expected[i]*.0001));
      for(let i=1;i<=6;i++){
        await match(i);
        await p.waitForFunction(({i,min})=>{
          const m=starts.slice(-7);
          const output=m.reduce((a,t)=>a+t.node.gain.value**2*t.power,0);
          return m[i].node.gain.value>0&&Math.abs(output-min*.42**2)<min*.0003;
        },{i,min:expected[0]});
      }
      assert.equal(await p.evaluate(()=>starts.length),7);
      assert.ok(Number(await p.inputValue('#audition-seek'))>30);
      await p.click('#even');
      await p.waitForFunction(()=>Math.abs(starts.at(-1).node.gain.value-.42)<.0001);
      await p.click('#listen-set');
      await p.waitForFunction(()=>document.querySelector('#listen-set').textContent==='Play');
      await p.check('#even');
      await p.click('#reveal');
      const order=await p.locator('#preset-choices button').allTextContents();
      assert.deepEqual(order.slice().sort(),Object.keys(keys).sort());
      for(const [i,label] of order.entries()){
        await match(i+1);
        const run=room.runs[keys[label]],settings=run.settings;
        assert.ok((await p.innerText('#audition-setting')).toLowerCase().includes(label.toLowerCase()));
        assert.ok((await p.innerText('#recipe-values')).includes(String(run.ladder.big||0)));
        const link=new URL(await p.getAttribute('#edit-setting','href'),origin);
        assert.equal(await p.getAttribute('#live-setting a','href'),'live.html#mix='+link.searchParams.get('mix'));
        const mix=await p.evaluate(t=>EarshotMix.decode(t),link.searchParams.get('mix'));
        assert.equal(Number(link.searchParams.get('scene')),room.studio_scene);
        assert.deepEqual(mix,{profile:0,levels:[...settings.gains,settings.g_rest_db]});
        if(label==='Nature')studio={link:link.href,mix};
      }
      if(name==='kitchen')await layout('named');
      await match(0);
      assert.ok(await p.isHidden('#edit-setting'));
      assert.ok(await p.isHidden('#live-setting'));
      await p.click('#reveal');
      assert.deepEqual(await p.locator('#preset-choices button').allTextContents(),Array.from('ABCDEF'));
      assert.ok(await p.isHidden('#recipe'));
    }
    await p.click('#listen-set');
    await p.waitForFunction(()=>document.querySelector('#listen-set').textContent==='Pause');
    await p.click('#format-words');
    await p.waitForURL('**/compare.html#words');
    await p.locator('#presets').waitFor({state:'hidden'});
    await p.click('#format-presets');
    await p.locator('#presets').waitFor({state:'visible'});
    assert.equal(await p.innerText('#listen-set'),'Play');
    assert.equal(new Set(files).size,14);
    await p.goto(studio.link);
    await p.waitForFunction(()=>document.getElementById('ack').textContent.includes('Loaded the linked mix'));
    assert.deepEqual(await p.locator('.channel input').evaluateAll(nodes=>nodes.reduce((a,n)=>{
      a[Number(n.id.slice(2))]=Number(n.value);return a;
    },[])),studio.mix.levels);
    assert.deepEqual(errors,[]);
    console.log('PASS six settings in both rooms, 14 files, digest failure, shared clock, levels, 13 widths and 21 linked faders');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

/* Muted, synthetic and local recordings only. Exercise every diagram and waveform. */
'use strict';
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const errors=[],requests=[];
  try{
    const p=await browser.newPage({viewport:{width:1366,height:900},reducedMotion:'reduce'});
    p.setDefaultTimeout(8000);
    p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
    p.on('request',r=>{
      if(r.url().startsWith('blob:'))return;
      if(!r.url().startsWith(origin)||r.method()!=='GET')errors.push('Unexpected request '+r.url());
      requests.push(r.url());
    });
    const shot=async(name)=>p.screenshot({path:path.join(folder,'front-'+name+'.png')});
    const until=async(n)=>p.waitForFunction(n=>{
      const $=s=>document.querySelector(s);
      return $('#console').getAttribute('aria-busy')==='false'&&!$('#play').disabled&&(!n||$('#heading').textContent==='Room '+n);
    },n);
    const text=id=>p.textContent('#'+id);
    const load=async n=>{
      await p.goto(origin+'front.html?room='+n);
      await until(n);
    };
    await p.route('**/front.wasm',r=>r.abort(),{times:1});
    await p.goto(origin+'front.html');
    await p.waitForSelector('#retry');
    assert.ok(await p.isDisabled('#play'));
    await p.click('#retry');
    await until(771043);
    const resize=async (width,height)=>{
      await p.setViewportSize({width,height});
      assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width,'Page overflow '+width);
      assert.ok(await p.evaluate(()=>[...document.querySelectorAll('.route button:not([hidden]),#pick,#play,#console,#take,.counter,.under,.matrix-row')].every(el=>el.scrollWidth<=el.clientWidth+1)),'Clipped controls '+width);
    };
    for(const width of [320,360,390,420,540,680,768,834,841,900,940,955,1024,1200,1366]){
      await resize(width,width<540?844:900);
      if([320,390,841,1366].includes(width))await shot(width.toString());
    }
    assert.equal(await p.locator('.cells button').count(),180);
    const report=require('../docs/evidence/field/direction_hearing.json');
    const comparisons=report.pairs.slice(0,18);
    assert.equal(await p.locator('.listening-case').count(),18);
    assert.equal(await p.locator('.listening-case.lower').count(),comparisons.filter(p=>p.forward<p.speech).length);
    for(const row of comparisons){
      const r=p.locator('[data-seed="'+row.scene+'"]');
      const d=row.forward-row.speech;
      assert.equal(await r.locator('b').textContent(),(d>0?'+':'')+d.toFixed(3));
    }
    assert.equal(await p.locator('#voices g').count(),2);
    assert.ok((await text('limit')).includes('30 of 30'));
    await p.click('#play');
    await p.waitForFunction(()=>Number(document.querySelector('#position').value)>90);
    const at=Number(await p.inputValue('#position'));
    await p.click('[data-path=front]');
    await p.click('[data-path=target]');
    assert.ok(Number(await p.inputValue('#position'))>=at);
    await p.click('#play');
    await p.click('#qnx');await until(771043);
    assert.equal(await p.getAttribute('#qnx','aria-pressed'),'true');
    assert.ok((await text('message')).includes(comparisons[0].speech.toFixed(3)));
    await p.click('[data-path=front]');
    assert.ok((await text('message')).includes(comparisons[0].forward.toFixed(3)));
    assert.ok((await p.getAttribute('#save','href')).endsWith('771043-forward.wav'));
    await shot('qnx');
    await p.locator('#listening').screenshot({path:path.join(folder,'front-listening.png')});
    await p.click('#explore summary');
    assert.equal(await p.locator('#demo-change p').count(),3);
    await resize(355,780);
    await p.locator('#listening').screenshot({path:path.join(folder,'front-listening-phone.png')});
    await resize(1366,900);
    for(const row of [...comparisons.filter(p=>p.forward<p.speech),comparisons[0]]){
      await p.click('[data-seed="'+row.scene+'"]');
      await until(+row.scene);
      await p.waitForFunction(()=>document.getElementById('qnx').getAttribute('aria-pressed')==='true');
      assert.ok((await text('message')).includes(row.speech.toFixed(3)));
      await p.click('[data-path=front]');
      assert.ok((await text('message')).includes(row.forward.toFixed(3)));
    }
    console.log('PASS all 18 paired measurements and every loss linked to its own QNX captures.');
    await p.click('#qnx');await until(771043);
    await p.click('#back');await until(771217);
    assert.ok(await p.isHidden('#swap'));
    await p.click('#next');await until(771043);
    await p.selectOption('#place','off_axis');await until(771047);
    assert.ok((await text('guide')).includes('wrong voice'));
    await shot('side');
    await p.click('[data-measure="0"]');
    assert.equal(await p.locator('.cells button').count(),180);
    const cell=p.locator('.cells button[data-id="0"]');
    await cell.focus();await p.keyboard.press('ArrowRight');
    assert.equal(await p.evaluate(()=>document.activeElement.dataset.id),'6');
    await p.keyboard.press('Home');
    assert.equal(await p.evaluate(()=>document.activeElement.dataset.id),'0');
    await shot('matrix');
    await p.locator('.cells button[data-id="2"]').click();
    await until(771045);
    assert.equal(await p.locator('#voices g').count(),5);
    console.log('PASS 15 widths, full matrix, keyboard, interruption, playback, fitted returns and retry.');
    await p.route('**/771051-room.flac',r=>r.fulfill({status:200,body:'bad'}),{times:1});
    await p.click('#next');await p.waitForSelector('#retry');
    assert.match(await text('message'),/differs|decod/i);
    await p.click('#retry');await until(771051);
    await p.evaluate(()=>{for(let i=0;i<5;i++)document.querySelector('#next').click()});
    await until(771081);
    const marker=requests.length;
    await p.setInputFiles('#private',path.join(folder,'speaker.wav'));
    await p.waitForFunction(()=>document.querySelector('#message').textContent.includes('two different'));
    assert.ok(await p.isDisabled('#play'));
    await p.setInputFiles('#private',path.join(folder,'fake-mic.wav'));
    await until();
    assert.ok(await p.isVisible('#erase'));
    assert.ok(await p.isHidden('[data-path=target]'));
    assert.equal(await p.inputValue('#private'),'');
    await p.click('#play');
    await p.locator('#background').focus();await p.keyboard.press('ArrowRight');
    await p.waitForFunction(()=>document.querySelector('#bed output').textContent==='5%');
    await p.waitForFunction(()=>document.querySelector('[data-path=front]').getAttribute('aria-pressed')==='true');
    const blob=await p.getAttribute('#save','href');
    assert.ok(blob.startsWith('blob:'));
    const info=await p.evaluate(async blob=>{
      const array=await (await fetch(blob)).arrayBuffer(),dv=new DataView(array);
      return [dv.getUint16(20,true),dv.getUint16(22,true),dv.getUint32(24,true),array.byteLength,
        new Float32Array(array,44).every(x=>Number.isFinite(x)&&Math.abs(x)<=.490001)];
    },blob);
    assert.equal(info[0],3);
    assert.equal(info[1],2);
    assert.equal(info[2],16000);
    assert.ok(info[3]>100000&&info[4]);
    assert.ok(requests.slice(marker).every(url=>/\/listen\/front-(core|worker)\.js$/.test(url)));
    await shot('private');
    await p.click('#erase');await until(771081);
    assert.ok(await p.isHidden('#erase'));
    assert.equal(await p.getAttribute('#play','aria-label'),'Play');
    assert.equal(await p.evaluate(url=>fetch(url).then(()=>true,()=>false),blob),false);
    console.log('PASS rejected mono, per-file worker, zero uploads, matched private WAV export, erase, stale requests.');
    await load(771043);
    await p.evaluate(()=>document.querySelector('#collection').scrollIntoView());
    await shot('grid');
    await p.evaluate(()=>scrollTo(0,0));
    const total=await p.evaluate(async()=>{
      const study=await (await fetch('listen/front-data.json')).json();
      const module=await WebAssembly.compile(await (await fetch(study.engine.path)).arrayBuffer());
      const decoder=new OfflineAudioContext(2,1,16000);
      let n=0;
      for(const data of study.rooms){
        const parts=await Promise.all(['room','target'].map(async name=>{
          const info=data.files[name],bytes=await (await fetch(info.path)).arrayBuffer();
          const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('');
          if(hash!==info.sha256)throw Error('Bad recording '+name);
          const raw=await decoder.decodeAudioData(bytes);
          if(raw.length!==96000||raw.numberOfChannels!==(name==='room'?2:1))throw Error('Bad audio length');
          return raw;
        }));
        const room=new Float32Array(192000);
        const a=parts[0].getChannelData(0),b=parts[0].getChannelData(1);
        for(let i=0;i<96000;i++){room[i*2]=a[i]/data.gain;room[i*2+1]=b[i]/data.gain}
        const {voice}=SpatialFilter.run(module,room);
        const tracks=SpatialFilter.match([room.subarray(0,2*95936),
          SpatialFilter.expand(voice,95936,64),SpatialFilter.expand(parts[1].getChannelData(0),95936)]);
        if(!tracks.every(x=>x.some(v=>v!==0)&&x.every(v=>Math.abs(v)<=.490001)))throw Error('Corrupt render '+data.seed);
        if(data.files.forward){
          const qnx=await Promise.all(['speech','forward'].map(k=>EarshotAudio.evidence(data.files[k],1000)));
          if(qnx.some(x=>!x.every(v=>Math.abs(v)<.501188)))throw Error('Bad QNX peak');
          n+=2;
        }
      }
      return [study.rooms.length,n];
    });
    assert.deepEqual(total,[180,36]);assert.deepEqual(errors,[]);
    console.log('PASS all 360 FLAC decodes, 180 separate WebAssembly renders and 36 verified QNX WAVs.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

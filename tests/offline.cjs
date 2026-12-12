// Test the standalone file with no networking and a muted audio device.
'use strict';
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const crypto=require('node:crypto');
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const source=path.resolve(__dirname,'../site/offline.html');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const b=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const context=await b.newContext({viewport:{width:1280,height:892},reducedMotion:'reduce'});
    const p=await context.newPage();
    p.setDefaultTimeout(9000);
    await p.goto(origin);
    const [download]=await Promise.all([p.waitForEvent('download'),p.click('a[download="Earshot.html"]')]);
    assert.equal(download.suggestedFilename(),'Earshot.html');
    const tmp=await download.path();
    assert.equal(hash(fs.readFileSync(tmp)),hash(fs.readFileSync(source)));
    const file=path.join(folder,'Earshot.html');
    await download.saveAs(file);
    await p.goto('about:blank');
    const issues=[],calls=[];
    p.on('pageerror',e=>{issues.push(e.message);console.error(e.message)});
    p.on('console',m=>{if(m.type()==='error'){console.error(m.text().slice(0,140));issues.push(m.text().slice(0,140))}});
    p.on('request',r=>{if(!r.url().startsWith('file:'))calls.push(r.url().slice(0,100))});
    await p.addInitScript(()=>{
      window.inputs=[];window.opens=0;
      const Real=AudioContext,start=AudioBufferSourceNode.prototype.start;
      window.AudioContext=class extends Real{constructor(...args){super(...args);window.opens++}};
      AudioBufferSourceNode.prototype.start=function(...args){
        const b=this.buffer;
        const pair=new Float32Array(2*b.length);
        for(let c=0;c<2;c++){
          const x=b.getChannelData(c);
          for(let i=0;i<b.length;i++)pair[i*2+c]=x[i];
        }
        window.inputs.push({pair,at:args[0],offset:args[1],speed:this.playbackRate.value});
        return start.apply(this,args);
      };
    });
    await context.setOffline(true);
    await p.goto(pathToFileURL(file).href);
    const shot=name=>p.screenshot({path:path.join(folder,'offline-'+name+'.png'),animations:'disabled'});
    const enabled=async()=>{
      await p.waitForFunction(()=>!document.getElementById('play').disabled||!document.getElementById('error').hidden);
      assert.equal(await p.locator('#error').isVisible(),false,await p.innerText('#error'));
    };
    const layout=async mode=>{
      await p.evaluate(()=>scrollTo(0,0));
      for(const width of [320,360,390,420,490,600,755,790,791,840,920,963,968,1024,1280,1600]){
        await p.setViewportSize({width,height:892});
        const overflow=await p.evaluate(()=>[document.documentElement.scrollWidth,window.innerWidth]);
        assert.ok(overflow[0]<=width+1,mode+' '+overflow);
        if([1280,390].includes(width))await shot(mode+'-'+width);
      }
      await p.setViewportSize({width:1280,height:892});
    };
    const switchTo=async mode=>{
      await p.click('button[data-mode="'+mode+'"]');
      await enabled();
      assert.equal(await p.getAttribute('button[data-mode="'+mode+'"]','aria-pressed'),'true');
      await layout(mode);
    };
    const pressed=async id=>assert.equal(await p.getAttribute('#'+id,'aria-pressed'),'true');
    const start=async()=>{
      await p.click('#play');
      await p.waitForFunction(()=>document.querySelector('#play span').textContent==='Pause');
    };
    const pause=async()=>{
      await p.click('#play');
      assert.equal(await p.innerText('#play'),'Play');
    };
    await enabled();await layout('listen');
    assert.equal(await p.evaluate(()=>opens),0);
    await p.click('#answer summary');assert.match(await p.innerText('#words'),/minute/);
    await start();
    await p.click('#b');await pressed('b');await p.uncheck('#simulate');
    await p.focus('#seek');await p.keyboard.press('ArrowRight');
    await pause();
    assert.equal(await p.evaluate(()=>opens),1);
    assert.deepEqual(await p.evaluate(()=>[inputs.length,new Set(inputs.map(x=>x.at)).size]),[8,2]);
    assert.ok(Number(await p.inputValue('#seek'))>200);
    for(const i of [1,2,0]){
      await p.selectOption('#scene',{index:i});await enabled();
      assert.equal(await p.isVisible('#words'),false);
      await p.click('#jump');
      await p.waitForFunction(()=>document.querySelector('#state').textContent.includes('1 of 2'));
      if(i===0){
        await p.waitForFunction(()=>document.getElementById('b').getAttribute('aria-pressed')==='true');
        assert.equal(await p.innerText('#play'),'Pause');
      }
      await pause();
    }
    console.log('PASS saved file, no network, six comparisons, synchronized playback and automatic A/B.');
    await p.click('#repeat summary');
    await p.selectOption('#rp-speed','.65');
    await p.click('#rp-play');
    await p.waitForFunction(()=>document.querySelector('#rp-state').textContent.includes('First · Room'));
    await p.click('#rp-play');
    await p.check('#simulate');await p.click('#rp-twice');
    await p.waitForFunction(()=>document.querySelector('#rp-state').textContent.includes('First · Earshot'));
    await switchTo('front');
    assert.ok(!await p.locator('#repeat').evaluate(d=>d.open));
    assert.match(await p.innerText('#question'),/right/);
    await start();await p.click('#b');await pause();
    await p.setInputFiles('#file',path.join(folder,'speaker.wav'));
    await p.waitForSelector('#error');assert.match(await p.innerText('#error'),/two different stereo/);
    await p.setInputFiles('#file',path.join(folder,'fake-mic.wav'));
    await enabled();assert.equal(await p.inputValue('#file'),'');
    assert.match(await p.innerText('#facts'),/Local filter/);
    await start();await p.click('#b');await pause();
    await p.click('#repeat summary');
    await p.click('#rp-twice');
    await p.waitForFunction(()=>document.querySelector('#rp-state').textContent.includes('First · In front'));
    await p.click('#forget');await enabled();assert.match(await p.innerText('#facts'),/15 of 18/);
    assert.equal(await p.locator('#rp-signal').evaluate(c=>c.width),0);
    await p.setInputFiles('#file',{name:'broken.wav',mimeType:'audio/wav',buffer:Buffer.from('not audio')});
    await p.waitForSelector('#error');assert.equal(await p.isDisabled('#play'),true);
    console.log('PASS genuine stereo sample and malformed, mono and cleared files.');
    await switchTo('alarm');
    for(const key of ['wail','low','co','horn','chime','music']){
      await p.selectOption('#tone',key);await enabled();
      const silent=key==='music';
      const expected={wail:/Siren identified/,low:/Smoke pattern identified/,co:/CO pattern identified/,
        horn:/Horn identified/,chime:/False alert.*siren.*612 ms/,music:/stayed closed/}[key];
      assert.match(await p.innerText('#detector'),expected);
      assert.equal(await p.isDisabled('#jump'),silent,await p.innerText('#detector'));
      await p.click('#left');await enabled();
      assert.match(await p.innerText('#detector'),expected);
      if(!silent)await p.click('#jump');else await start();
      await p.waitForFunction(()=>document.querySelector('#play span').textContent==='Pause');
      await pause();
      const props=await p.evaluate(()=>{
        const [room,out]=inputs.slice(-2).map(x=>x.pair);
        let peak=0,first=-1,active=false;
        for(let i=0;i<out.length;i++){
          if(out[i]&&first<0)first=i;
          if(room[i])active=true;
          peak=Math.max(peak,Math.abs(out[i]));
        }
        return {peak,first,active};
      });
      assert.ok(props.active&&props.peak<=.50119);
      assert.equal(props.first<0,silent,key+' output '+JSON.stringify(props));
    }
    console.log('PASS 12 local warning configurations, peaks, real silence and source sound.');
    for(const sound of ['yelp','ambulance','blast']){
      await p.selectOption('#tone',sound);await enabled();await pressed('a');
      assert.ok(await p.locator('#left').isHidden());
      assert.match(await p.innerText('#facts'),/decisions matched QNX/);
      await start();await p.click('#b');await pause();
      const [room,out]=await p.evaluate(()=>inputs.slice(-2).map(({pair})=>pair.some(x=>x!==0)));
      assert.ok(room);assert.equal(out,sound==='yelp');
      assert.equal(await p.isDisabled('#jump'),!out);
      if(sound==='ambulance')await layout('ambulance');
    }
    console.log('PASS three CC0 recordings replayed offline and compared with actual QNX decisions.');
    await switchTo('crash');await pressed('b');
    await start();await pause();
    const returned=await p.evaluate(async()=>{
      const digest=await crypto.subtle.digest('SHA-256',inputs.at(-1).pair);
      return Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('');
    });
    const original=fs.readFileSync(path.resolve(__dirname,'../site/listen/crash/word-out.wav'));
    assert.equal(returned,hash(original.subarray(original.indexOf('data')+8)));
    assert.equal(await p.innerText('#jump'),'Reveal');
    assert.equal(await p.locator('#marks i').count(),0);
    assert.doesNotMatch(await p.innerText('#show'),/sail|Main|block \d/);
    await p.fill('#seek','1100');
    await p.click('#mark-spot');
    assert.ok(await p.isVisible('#pin'));
    assert.equal(await p.innerText('#spot-text'),'Marked 0.924 s');
    await p.click('#jump');
    assert.match(await p.innerText('#question'),/sail/);
    assert.match(await p.innerText('#spot-result'),/ms before/);
    await layout('revealed');
    await p.click('#your-spot');
    await p.waitForFunction(()=>document.querySelector('#play span').textContent==='Pause');
    assert.ok(Math.abs(await p.evaluate(()=>inputs.at(-1).offset)-.574)<1e-6);
    await pause();
    await p.click('#jump');
    await p.waitForFunction(()=>document.getElementById('state').textContent.includes('Backup'));
    assert.equal(await p.evaluate(()=>inputs.at(-1).speed),.25);
    await shot('sail');
    await p.waitForFunction(()=>document.getElementById('state').textContent.includes('Main'));
    await p.waitForFunction(()=>document.querySelector('#play span').textContent==='Play');
    await p.click('#scores summary');
    assert.equal(await p.locator('#checks li').count(),18);
    const checks=fs.readFileSync(path.resolve(__dirname,'../docs/evidence/field/gate.jsonl'),'utf8').trim().split('\n').map(JSON.parse);
    assert.equal(await p.locator('#checks strong.miss').count(),checks.filter(r=>r.result!=='PASS').length);
    assert.deepEqual(await p.locator('#checks small').allTextContents(),checks.map(r=>r.detail));
    await p.evaluate(()=>document.querySelectorAll('#credits,#credits details').forEach(d=>d.open=true));
    await layout('proof');
    await p.click('#next');await enabled();await pressed('a');
    assert.deepEqual(await p.evaluate(()=>[localStorage.length,sessionStorage.length,opens]),[0,0,2]);
    assert.deepEqual(calls,[]);assert.deepEqual(issues,[]);
    fs.unlinkSync(file);
    console.log('PASS bit-exact QNX return, quarter speed backup and recovery, no requests, all chapters at 16 widths.');
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

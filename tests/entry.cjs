// Run against an assembled submission directory. Never use a real output or network.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {pathToFileURL,fileURLToPath}=require('node:url');
const {createHash}=require('node:crypto');
const {chromium}=require('playwright-core');
const sha=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const read=file=>JSON.parse(fs.readFileSync(file,'utf8'));

(async()=>{
  const dir=fs.realpathSync(process.argv[2]),artifacts=process.argv[3]&&path.resolve(process.argv[3]);
  if(artifacts){
    assert(!artifacts.startsWith(dir+path.sep)&&artifacts!==dir,'Write screenshots outside the kit');
    fs.mkdirSync(artifacts,{recursive:true});
  }
  const f=name=>path.join(dir,name);
  const entry=read(f('Checks/entry.json')),timeline=read(f('Checks/timeline.json')),proof=read(f('Checks/movie.json'));
  assert(entry.local_only&&entry.description_chars<5001);
  assert.equal(sha(f('Earshot.mp4')),entry.movie_sha256);
  assert.equal(sha(f('Source/Earshot.zip')),entry.source_zip_sha256);
  assert.equal(sha(f('Earshot.srt')),proof.captions.srt_sha256);
  assert.equal(sha(f('Earshot.vtt')),proof.captions.vtt_sha256);
  assert.equal(sha(f('Earshot-demo.html')),sha(path.resolve(__dirname,'../site/offline.html')));
  assert.equal(sha(f('Earshot-listen.html')),sha(path.resolve(__dirname,'../site/session.html')));
  assert.equal(sha(f('Earshot-tempest.html')),sha(path.resolve(__dirname,'../site/listen/words/tempest.html')));
  assert.deepEqual(Object.keys(entry.offline),['demo','listen','performance','phone','studio','table','tempest'].map(n=>'Earshot-'+n+'.html'));
  for(const [name,hash] of Object.entries(entry.offline))assert.equal(sha(f(name)),hash);
  assert.equal(proof.captions.count,timeline.captions);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const context=await browser.newContext({offline:true,reducedMotion:'reduce',serviceWorkers:'block'});
    const page=await context.newPage(),errors=[],requests=[];
    page.setDefaultTimeout(12000);
    page.on('pageerror',e=>errors.push(e.message));
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,120))});
    page.on('request',r=>{
      const u=r.url();
      if(u.startsWith('file:')&&fileURLToPath(u).startsWith(dir+path.sep))return;
      if(!u.startsWith('data:')&&!u.startsWith('blob:'))requests.push(u.slice(0,80));
    });
    await page.goto(pathToFileURL(f('Open Earshot.html')).href);
    await page.waitForFunction(()=>Number.isFinite(document.querySelector('video').duration));
    await page.evaluate(()=>document.fonts.ready);
    const meta=await page.locator('#film').evaluate(v=>({w:v.videoWidth,h:v.videoHeight,seconds:v.duration,
      tracks:v.textTracks.length,language:v.textTracks[0]?.language,cues:v.textTracks[0]?.cues.length,paused:v.paused}));
    assert.deepEqual([meta.w,meta.h,meta.tracks,meta.language,meta.cues,meta.paused],[1920,1080,1,'en',timeline.captions,true]);
    assert(Math.abs(meta.seconds-proof.movie.seconds)<.1&&meta.seconds<180);
    for(const url of await page.locator('a').evaluateAll(as=>as.map(a=>a.href))){
      const file=fileURLToPath(url);
      assert(file.startsWith(dir+path.sep)&&fs.statSync(file).isFile(),url);
    }
    const layout=async name=>{
      for(const width of [1440,1160,990,851,850,720,480,390,360,320]){
        await page.setViewportSize({width,height:width>900?945:840});
        const over=await page.evaluate(()=>{
          const cut=[...document.querySelectorAll('summary,button,a,video,h1,h2,h3,figcaption,section')].filter(el=>{
            const b=el.getBoundingClientRect();
            return b.width&&(b.right>innerWidth+1||b.left< -1||el.scrollWidth>el.clientWidth+1);
          }).map(el=>el.textContent.slice(0,100));
          if(document.documentElement.scrollWidth>innerWidth+1)cut.push('page');return cut;
        });
        assert.deepEqual(over,[],name+' '+width+' '+JSON.stringify(over));
        if(artifacts&&(width===1440||width===390)&&name==='landing')
          await page.screenshot({path:path.join(artifacts,'entry-'+width+'.png'),fullPage:true});
      }
    };
    await layout('landing');
    await page.locator('#chapters summary').click();
    await page.locator('#transcript summary').click();
    await layout('expanded');
    const chapters=page.locator('#chapters button'),lines=page.locator('#transcript button');
    const times=await chapters.evaluateAll(items=>items.map(b=>+b.dataset.sec));
    assert(times.length>=3&&times[0]===0&&times.every((s,i)=>s<=meta.seconds-10&&(!i||s>=times[i-1]+10)));
    assert.equal(await lines.count(),timeline.captions);
    const seek=async el=>{
      const sec=Number(await el.getAttribute('data-sec'));
      await el.focus();await page.keyboard.press('Enter');
      await page.waitForFunction(s=>{
        const v=document.querySelector('video');
        return !v.seeking&&Math.abs(v.currentTime-s)<.04&&v.paused&&document.activeElement===v;
      },sec);
    };
    for(const ch of await chapters.all())await seek(ch);
    for(const i of [0,1,Math.floor(timeline.captions/2),timeline.captions-1]){
      await seek(lines.nth(i));
      assert.equal(await lines.nth(i).getAttribute('aria-current'),'time','Caption '+i);
      assert.equal(await lines.nth(i).locator('span').textContent(),await page.locator('#film').evaluate((v,i)=>v.textTracks[0].cues[i].text,i));
    }
    await seek(lines.nth(0));
    await page.locator('#film').evaluate(v=>{v.muted=true;v.textTracks[0].mode='showing';return v.play()});
    await page.waitForFunction(()=>{const v=document.querySelector('video');return v.currentTime>.8&&v.textTracks[0].activeCues.length>0});
    const decoded=await page.locator('#film').evaluate(v=>{v.pause();return v.getVideoPlaybackQuality().totalVideoFrames});
    assert(decoded>2);
    const visit=async(name,check)=>{
      const link=page.locator('a[href="Earshot-'+name+'.html"]');
      await link.click();
      await page.waitForURL(pathToFileURL(f('Earshot-'+name+'.html')).href);
      await check();
      await page.goBack();
      await page.waitForSelector('a.primary');
    };
    await visit('table',()=>require('./table_file.cjs')(page));
    await visit('studio',()=>require('./remix_file.cjs').example(page));
    await visit('phone',async()=>{
      await page.waitForSelector('#spot:visible');
      await page.click('#restart');
      await page.waitForFunction(()=>document.getElementById('step').value==='10');
      await page.click('#spot');
      await page.waitForFunction(()=>document.getElementById('play').textContent.startsWith('Pause'));
      await page.click('#play');
      assert(await page.isHidden('#error'));
    });
    await visit('tempest',async()=>{
      await page.waitForSelector('#sentence:enabled');
      assert.match(await page.innerText('h1'),/tempest/);
      assert.equal(await page.locator('#line button').count(),30);
    });
    await visit('listen',async()=>{
      await page.waitForSelector('#practice:enabled');
      assert.equal(await page.locator('#begin').count(),1);
    });
    await visit('performance',async()=>{
      assert.equal(await page.locator('#plots .plot').count(),4);
      assert.equal(await page.locator('a').count(),0);
      await page.click('[data-stop="60"]');
      assert.equal(await page.locator('#budget').inputValue(),'60');
      assert.equal(await page.locator('#budget').getAttribute('aria-valuetext'),'3.00 ms');
    });
    await page.locator('a.primary').click();
    await page.waitForURL(pathToFileURL(f('Earshot-demo.html')).href);
    await page.waitForFunction(()=>document.querySelector('#play')?.disabled===false);
    await page.click('#play');
    await page.waitForFunction(()=>document.querySelector('#play span')?.textContent==='Pause');
    await page.click('#play');
    assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
    await require('./gallery.cjs')(browser,dir);
    console.log('PASS standalone entry folder, 10 widths, '+times.length+' chapters, '+timeline.captions+
      ' timed cues, muted film, six offline activities and no outside requests');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

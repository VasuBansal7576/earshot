/* Exercise the actual app and all 500 paired recordings. No audible output. */
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),path=require('node:path');
const fs=require('node:fs'),{createHash}=require('node:crypto');
const sha=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const root=path.resolve(__dirname,'..'),index=path.join(root,'site/audio/warnings/index.json');
const data=require(index),evidence=path.join(root,'docs/evidence/field');
const records=require(path.join(evidence,'alarm_playback.json'));
assert.equal(sha(index),records.index_sha256);
const rows=path.join(evidence,''+data.seed,'alarm_route.csv');
assert.equal(sha(rows),data.csv_sha256);
const [header,...fields]=fs.readFileSync(rows,'utf8').trim().split(/\r?\n/).map(line=>line.split(','));
assert.equal(fields.length,500);
data.cases.forEach((c,i)=>{
  const row=Object.fromEntries(header.map((name,j)=>[name,fields[i][j]]));
  assert.equal(c.id,i+1);
  assert.equal(c.kind,row.kind);
  assert.equal(c.room,row.room);
  assert.equal(c.named,row.first_ms?+row.first_ms:null);
  assert.equal(c.opened,+row.first_open_ms);
  assert.ok(Math.abs(c.delta-row.active_delta_db)<1e-6);
  assert.deepEqual(c.ears,[+row.left_db,+row.right_db]);
  assert.equal(c.projection,+row.matched_warning_db);
  assert.equal(c.settled,+row.settled_fraction);
  assert.equal(c.first,+row.first_100ms_settled_fraction);
  assert.equal(c.snr,+row.snr_db);
  assert.equal(c.cue.length,167);
  const code={T3:2,T4:3}[c.kind]||1;
  const at=([[b]])=>((b+1)*96-c.onset)/16;
  const spans=c.spans.filter(([b,k])=>k&&(b+1)*96>c.onset);
  assert.equal(at(spans),c.opened);
  const correct=spans.filter(x=>x[1]===code);
  assert.equal(correct.length?at(correct):null,c.named);
  assert.equal(sha(path.join(path.dirname(index),String(i+1).padStart(3,'0')+'.mp3')),c.mp3);
});
console.log('PASS 500 MP3 hashes, scores, openings and detector classes match public trial rows.');
(async()=>{
  const [origin,folder,...options]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try {
    const p=await browser.newPage({viewport:{width:1440,height:960},reducedMotion:'reduce'});
    p.setDefaultTimeout(9000);
    await p.addInitScript(()=>Object.defineProperty(navigator,'clipboard',{
      value:{writeText:async x=>{window.copiedLink=x}}
    }));
    const errors=[],requests=[];
    p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
    p.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])});
    p.on('request',r=>{if(/\.mp3$/.test(r.url()))requests.push(r.url())});
    const shot=name=>p.screenshot({path:path.join(folder,name+'.png'),animations:'disabled'});
    const ready=async n=>{
      await p.waitForFunction(n=>document.querySelector('#number').value===String(n)&&document.querySelector('#desk').getAttribute('aria-busy')==='false',n);
      assert.ok(await p.isEnabled('#play'),n+' '+await p.textContent('#error'));
    };
    await p.goto(origin+'warnings.html');await ready(407);
    assert.equal(requests.length,1);
    assert.equal(await p.textContent('#play'),'▶ Play');
    assert.equal(await p.textContent('#opened'),'6.470 s');
    assert.equal(await p.textContent('#named'),'Never');
    assert.equal(await p.textContent('#projection'),'−25.14 dB');
    assert.match(await p.textContent('#onset'),/309/);
    assert.equal(await p.locator('#map button.ok').count(),495);
    assert.equal(await p.locator('#map button.dim').count(),4);
    assert.equal(await p.locator('#map button.miss').count(),1);
    await shot('warnings');
    await p.click('#play');await p.waitForFunction(()=>parseFloat(document.querySelector('#pos').textContent)>.25);
    await p.click('#output');await p.click('#play');
    assert.ok(parseFloat(await p.textContent('#pos'))>.2);
    assert.equal(await p.getAttribute('#output','aria-pressed'),'true');
    await p.click('#jump');assert.equal(await p.textContent('#state'),'Unclassified tone');
    await p.click('#restart');assert.equal(await p.textContent('#pos'),'0.000 s');
    await p.fill('#volume','2');assert.equal(await p.textContent('#vol'),'2%');
    await p.click('[data-case="401"]');await ready(401);
    assert.match(await p.textContent('#verdict'),/quieter/);
    assert.equal(await p.textContent('#play'),'▶ Play');
    await p.click('#next');await ready(402);
    assert.equal(await p.getAttribute('#output','aria-pressed'),'true');
    await p.fill('#number','351');await p.press('#number','Enter');await ready(351);
    await p.click('#jump');assert.equal(await p.textContent('#state'),'Unclassified tone');
    await p.fill('#scrub','332');assert.equal(await p.textContent('#state'),'Smoke pattern');
    await p.click('#copy');await p.waitForFunction(()=>window.copiedLink);
    assert.equal(await p.evaluate(()=>window.copiedLink),origin+'warnings.html?case=351#recording');
    await p.click('#map [aria-pressed=true]');await p.keyboard.press('ArrowUp');await ready(251);
    await p.keyboard.press('ArrowRight');await ready(252);await p.keyboard.press('Home');await ready(1);
    assert.ok(await p.isDisabled('#prev'));await p.keyboard.press('End');await ready(500);
    assert.ok(await p.isDisabled('#next'));assert.match(p.url(),/case=500/);
    await p.locator('#grid').scrollIntoViewIfNeeded();await shot('warnings-grid');
    await p.goto(origin+'warnings.html?case=205');await ready(205);
    assert.equal(await p.textContent('#opened'),'4.556 s');
    for(const width of [320,360,375,390,445,540,552,680,840,852,970,1030,1200]){
      await p.setViewportSize({width,height:990});
      const full=await p.evaluate(()=>document.documentElement.scrollWidth);
      assert.ok(full<=width+1,full+' > '+width);
      if(width===390)await shot('warnings-mobile');
    }
    await p.focus('#map [aria-pressed=true]');await p.keyboard.press('ArrowDown');await ready(305);
    await p.route('**/audio/warnings/351.mp3',r=>r.fulfill({body:'tampered',contentType:'audio/mpeg'}));
    await p.click('[data-case="351"]');
    await p.waitForSelector('#error',{state:'visible'});assert.ok(await p.isDisabled('#play'));
    assert.match(await p.textContent('#error'),/integrity/);
    await p.unroute('**/audio/warnings/351.mp3');
    await p.evaluate(()=>{for(const n of [401,205,351,151,407])document.querySelector('[data-case="'+n+'"]').click()});
    await ready(407);
    assert.equal(await p.textContent('#named'),'Never');
    assert.ok(!await p.isVisible('#error'));
    console.log('PASS one-pair fetch, A/B, timing, share, keyboard, 13 widths, damaged file and rapid selection.');
    if(!options.includes('--quick')){
      // All pairs go through the same integrity checker, decoder, split and plot as a real selection.
      for(let n=1;n<=500;n+=25){
        const issue=await p.evaluate(async first=>{
          for(let n=first;n<first+25;n++){
            document.querySelectorAll('#map button')[n-1].click();
            const desk=document.getElementById('desk');
            await new Promise((resolve,reject)=>{
              const timeout=setTimeout(()=>reject(Error('Decode timeout '+n)),5000);
              const observer=new MutationObserver(()=>{
                if(desk.getAttribute('aria-busy')==='true')return;
                clearTimeout(timeout);observer.disconnect();resolve();
              });
              observer.observe(desk,{attributes:true});
            });
            if(document.getElementById('play').disabled)return [n,document.getElementById('error').textContent];
          }
          return null;
        },n);
        assert.equal(issue,null);
      }
      assert.equal(new Set(requests).size,500);
      console.log('PASS all 500 paired recordings decoded, split and drawn by the page.');
    }
    assert.deepEqual(errors,[]);
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

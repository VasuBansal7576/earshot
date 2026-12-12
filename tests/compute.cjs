/* Recount raw timings in Node, separately from the NumPy report generator. */
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const {chromium}=require('playwright-core');
const dir=path.resolve(__dirname,'../docs/evidence/field/native');
const summary=require(path.join(dir,'summary.json'));
const groups=summary.recordings;
const cohorts=groups.map(r=>{
  const bytes=zlib.gunzipSync(fs.readFileSync(path.join(dir,r.trial+'.ns.gz')));
  const mark=bytes.indexOf(10),head=JSON.parse(bytes.toString('utf8',0,mark));
  assert.equal(head.blocks,105000);
  const f=k=>bytes.readInt32LE(mark+1+head.ticks*20+k*4);
  const values={};
  for(const [i,role] of ['SMALL','BIG'].entries()){
    const begin=i*3*head.blocks;
    const all=[],ready=[];
    for(let n=begin;n<begin+head.blocks;n++){
      const ns=f(n+head.blocks);
      if(ns<0)continue;
      all.push(ns);
      ready.push(f(n)+ns+f(n+2*head.blocks));
    }
    values[role]={all,first:all.slice(0,100000),ready};
  }
  return values;
});
(async()=>{
  const [url,folder]=process.argv.slice(2);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const errors=[];
  try{
    const p=await browser.newPage({viewport:{width:1400,height:1020},reducedMotion:'reduce'});
    p.setDefaultTimeout(8000);
    p.on('pageerror',e=>errors.push(e.message));
    p.on('request',r=>{if(!r.url().startsWith(url))errors.push(r.url())});
    await p.goto(url+'compute.html');
    const reports=p.locator('#plots .plot');
    assert.equal(await reports.count(),4);
    assert.equal(await p.locator('#criteria .miss').count(),Object.values(summary.criteria).filter(x=>!x).length);
    for(const a of await p.locator('.source a').all()){
      const u=await a.evaluate(el=>el.href);
      assert.equal((await p.request.head(u)).status(),200,u);
    }
    await p.context().setOffline(true);
    for(const w of [320,355,390,430,540,640,641,700,768,840,960,980,981,1024,1190,1440]){
      await p.setViewportSize({width:w,height:980});
      assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true,'width '+w);
      const cut=await p.evaluate(()=>[...document.querySelectorAll('h1,h2,.plot,.plot-label,.tail-row,.stat,li,button,select')]
        .filter(el=>el.clientWidth>0&&el.scrollWidth>el.clientWidth+1).map(el=>[el.tagName,el.className,el.scrollWidth,el.clientWidth]));
      assert.deepEqual(cut,[],String(w));
      if(w===390||w===1440)await p.screenshot({path:path.join(folder,'compute-'+w+'.png'),fullPage:true});
    }
    for(const lane of ['BIG','SMALL']){
      await p.selectOption('#role',lane);
      for(const mode of ['first','all','ready']){
        await p.selectOption('#window',mode);
        for(const stop of [0,46,60,90,117,120]){
          await p.fill('#budget',String(stop));
          const shown=await p.locator('.plot .excess').allTextContents();
          const calculated=cohorts.map(values=>values[lane][mode].filter(v=>v>stop*50000).length.toLocaleString('en-US'));
          assert.deepEqual(shown,calculated);
          assert.equal(await p.inputValue('#budget'),String(stop));
          assert.equal(await p.getAttribute('#budget','aria-valuetext'),(stop*.05).toFixed(2)+' ms');
          const pressed=p.locator('button[aria-pressed=true]');
          assert.equal(await pressed.count(),[60,90,120].includes(stop)?1:0);
        }
        const labels=await p.locator('.meter b').allTextContents();
        for(const [i,row] of groups.entries()){
          const report=require(path.join(dir,row.trial+'.json'));
          const name={all:'model_compute_all',first:'model_compute',ready:'arrival_to_worker_ready'}[mode];
          const point=report[name][lane].p99_ms;
          assert.equal(labels[i],point.toFixed(3)+' ms'+(point>6?' →':''));
        }
      }
    }
    for(const n of [60,120,90]){
      await p.click('[data-stop="'+n+'"]');
      assert.equal(await p.inputValue('#budget'),String(n));
    }
    await p.locator('#budget').press('ArrowLeft');
    assert.equal(await p.getAttribute('#budget','aria-valuetext'),'4.45 ms');
    for(const width of [320,390,728,1440]){
      await p.setViewportSize({width,height:920});
      const bad=await p.evaluate(()=>{
        const slider=document.getElementById('budget'),role=document.getElementById('role');
        for(const name of ['BIG','SMALL']){
          role.value=name;
          for(let i=0;i<=120;i++){
            slider.value=i;slider.dispatchEvent(new Event('input'));
            for(const el of document.querySelectorAll('.meter')){
              const track=el.getBoundingClientRect(),tag=el.querySelector('b').getBoundingClientRect();
              const x=track.x+track.width*i/120;
              if(tag.x<track.x-1||tag.right>track.right+1||(x>=tag.x-1&&x<=tag.right+1)){
                return [name,i,track.x,x,track.right,tag.x,tag.right];
              }
            }
          }
        }
        return null;
      });
      assert.equal(bad,null,'Deadline visibility at '+width+': '+JSON.stringify(bad));
    }
    const view=await p.locator('.ledger').evaluateAll(rows=>rows.map(row=>[...row.querySelectorAll('strong')].map(b=>b.textContent)));
    assert.deepEqual(view,groups.map(r=>[
      ...[r.main_selected,r.backup_selected,r.raw_selected,r.guest_gaps].map(n=>n.toLocaleString('en-US')),
      r.max_interval_ms.toFixed(2)+' ms',r.cores.toFixed(2)
    ]));
    assert.deepEqual(errors,[]);
    console.log('PASS four complete raw QNX archives, 144 timing counts, two roles, three clocks, 16 widths, keyboard and source access');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

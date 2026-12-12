// Requires the local listening room, Chrome and playwright-core. All playback muted.
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs');
(async()=>{
  const [origin,folder,...options]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const b=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const p=await b.newPage({viewport:{width:1280,height:920},reducedMotion:'reduce'});
    p.setDefaultTimeout(9000);
    const errors=[];
    await p.addInitScript(()=>Object.defineProperty(navigator,'clipboard',{
      value:{writeText:async x=>{window.link=x}}
    }));
    const shot=name=>p.screenshot({path:path.join(folder,name+'.png'),animations:'disabled'});
    p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
    p.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])});
    async function layout(name){
      for(const width of [320,360,390,450,540,570,575,720,840,864,960,1060,1280]){
        await p.setViewportSize({width,height:920});
        const dims=await p.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);
        assert.ok(dims[0]<=width+1,p.url()+' '+dims);
        if(name&&(width===1280||width===390))await shot(name+'-'+width);
      }
    }
    await p.goto(origin+'results.html');
    const data=await p.evaluate(()=>window.measurements);
    const audit=fs.readFileSync(path.resolve(__dirname,'../docs/evidence/field/gate.jsonl'),'utf8').trim().split('\n').map(JSON.parse);
    assert.equal(await p.locator('#checks details').count(),18);
    assert.equal(await p.locator('#types tr').count(),20);
    assert.equal(await p.locator('#controls tr').count(),3);
    assert.equal(data.speech_pairs.pairs,200);
    assert.equal(data.speech_pairs.better+data.speech_pairs.worse,200);
    assert.ok(Math.abs(data.speech_pairs.mean-(data.speech[2][0]-data.speech[3][0]))<1e-7);
    assert.match(await p.locator('#speech-pairs').textContent(),new RegExp(data.speech_pairs.better+' scenes'));
    assert.equal(await p.locator('#delay tr').count(),3);
    assert.equal(await p.locator('#model-time tr').count(),2);
    assert.equal(await p.locator('#costs i').count(),2);
    const shortcuts=require('../docs/evidence/field/shortcuts.json');
    assert.equal(await p.locator('#suggestions tr').count(),3);
    assert.equal(await p.inputValue('#rank-rule'),shortcuts.rule);
    await p.click('#meter-method summary');
    for(const rule of ['original','margin','learned']){
      await p.selectOption('#rank-rule',rule);
      const actual=await p.locator('#meter-values tr').evaluateAll(rows=>rows.map(r=>Array.from(r.cells,c=>c.textContent)));
      assert.deepEqual(actual,shortcuts[rule].scene.classes.map((c,k)=>[
        shortcuts.labels[k].replaceAll('_',' '),String(c.tp),String(c.proposed-c.tp),String(c.present-c.tp)]));
    }
    await p.selectOption('#rank-rule',shortcuts.rule);
    await p.locator('#meters').evaluate(n=>n.scrollIntoView());
    await layout('meters');
    await p.click('#meter-method summary');
    console.log('PASS same 700 polls for three shortcut rules and all 60 per-class results.');
    const fits=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../docs/evidence/field/fit_curves.json')));
    assert.deepEqual(data.fitting,fits);
    assert.equal(await p.locator('#fit-band option').count(),6);
    assert.equal(await p.locator('#fit-plot polyline').count(),2);
    await p.locator('#fit-values summary').click();
    const show=x=>x.toFixed(2).replace('-','−');
    for(const [name,profile] of Object.entries(fits.profiles)){
      await p.selectOption('#fit-profile',name);
      for(const [band] of fits.bands.entries()){
        await p.selectOption('#fit-band',String(band));
        for(const ear of [0,1]){
          await p.selectOption('#fit-ear',String(ear));
          const actual=await p.locator('#fit-table tr').evaluateAll(rows=>rows.map(tr=>Array.from(tr.cells,c=>c.textContent)));
          const expected=fits.input_rms_dbfs.map((v,j)=>[show(v),...['default','reference','clarity'].map(
            key=>show(profile.measured[key][band][j][ear]))]);
          assert.deepEqual(actual,expected);
        }
      }
    }
    await p.locator('#fit-input').fill('0');
    await p.locator('#fit-input').focus();await p.keyboard.press('ArrowRight');
    assert.equal(await p.locator('#fit-table .picked td').first().textContent(),show(fits.input_rms_dbfs[1]));
    await p.locator('#fit-plot').click({position:{x:70,y:91}});
    await p.locator('#fitting').evaluate(n=>n.scrollIntoView());
    await layout('fit');
    await p.evaluate(()=>window.scrollTo(0,0));
    console.log('PASS 324 per-ear measured responses, all profile and frequency controls.');
    assert.ok(data.runs.first&&data.runs.qplms&&data.runs.field&&data.runs[data.primary]);
    assert.equal(await p.locator('#runs tr').count(),Object.keys(data.runs).length);
    for(const row of audit){
      const d=p.locator('#target-'+row.id);
      assert.equal(await d.locator('summary b').textContent(),row.result);
      assert.equal(await d.locator('p').textContent(),row.detail);
      if(row.result!=='PASS')assert.ok(await d.locator('p').isVisible());
    }
    await p.evaluate(()=>document.querySelectorAll('details').forEach(el=>el.open=true));
    await layout('results');
    assert.match(await p.innerText('#soak'),/1,000,000/);
    assert.match(await p.innerText('#talkers'),/200/);
    assert.match(await p.innerText('#listening'),/adaptive/);
    console.log('PASS exact audit, timings, model tables, failed items open, 13 sizes.');
    if(options.includes('--tables'))return;
    const ready=async()=>{
      await p.waitForFunction(()=>!document.getElementById('panel').disabled);
      assert.match(await p.innerText('#headline'),/1,000,000/);
    };
    const primary=data.runs[data.primary];
    await p.click('a[href="faults.html"]');await ready();
    assert.equal(await p.getAttribute('#run-'+data.primary,'aria-current'),'page');
    for(const [key,run] of Object.entries(data.runs).reverse()){
      if(key!==data.primary){await p.click('#run-'+key);await ready()}
      const maximum=+(await p.innerText('#headline')).match(/between outputs was ([\d.]+) ms/)[1];
      assert.ok(Math.abs(maximum-run.finish_interval_ms_p50_p99_max[2])<=.000501);
      const longest=await p.innerText('#readout');
      const requested=['kill','hang','inject_siren','cpu_storm','loud_attack'];
      const kinds=await p.locator('#kind option').evaluateAll(list=>list.map(x=>x.value));
      for(const k of requested)assert.ok(kinds.includes(k));
      for(const kind of kinds.filter(k=>k!=='all')){
        await p.selectOption('#kind',kind);
        const count=await p.locator('#event option').count();
        assert.ok(count>0);
        if(kind==='late'&&run.host_delivery)assert.equal(count,run.intervals_over_12ms);
        if(kind==='held')assert.equal(count,run.host_repeats);
        await p.selectOption('#event',String(count-1));
        assert.match(await p.innerText('#summary'),requested.includes(kind)?/request/:/tick/);
        assert.match(await p.innerText('#readout'),/source/);
        if(['work','slow'].includes(kind))assert.match(await p.innerText('#attribution'),/releasing ticks/);
      }
      await p.locator('#range').fill('0');await p.locator('#cursor').fill('0');
      assert.match(await p.innerText('#readout'),/first tick/);
      await p.locator('#longest').click();
      assert.equal(await p.innerText('#readout'),longest);
      await p.click('#copy');await p.waitForFunction(()=>window.link);
      const link=await p.evaluate(()=>window.link);
      assert.equal(new URL(link).searchParams.get('run'),key);
      assert.ok(+new URL(link).searchParams.get('tick')>0);
      await p.goto(link);await ready();assert.equal(await p.innerText('#readout'),longest);
      await p.evaluate(()=>window.scrollTo(0,0));
      await layout(key===data.primary?'faults':null);
      for(const a of await p.locator('#downloads a').all()){
        assert.ok((await p.request.get(await a.evaluate(n=>n.href))).ok());
        assert.ok((await a.getAttribute('href')).includes(run.folder));
      }
      console.log('PASS',key,'timing flags, fault groups, tick link, original evidence and downloads.');
    }
    const deny='**/listen/'+primary.trace+'/ticks.u32';
    await p.route(deny,r=>r.fulfill({body:Buffer.alloc(primary.trace_rows*4)}));
    await p.goto(origin+'faults.html');
    await p.waitForFunction(()=>document.querySelector('#headline').textContent.includes('mismatch'));
    assert.ok(await p.isDisabled('#longest'));
    await p.unroute(deny);
    await p.goto(origin+'index.html?scene=26');
    assert.equal(await p.inputValue('#scene'),'26');
    await p.click('#remix');
    await p.waitForFunction(()=>!document.getElementById('play').disabled);
    assert.equal(await p.inputValue('#room'),'kitchen_26');
    assert.ok(await p.isVisible('#upload-panel'));
    await p.click('#ab');
    assert.equal(await p.inputValue('#scene'),'26');
    assert.deepEqual(errors,[]);
    console.log('PASS refused altered timeline, Kitchen 26 links in both directions.');
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

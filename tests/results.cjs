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
    const stream=require('../docs/evidence/field/timing.json');
    const alone=require('../docs/evidence/field/benchmark.json');
    assert.match(await p.innerText('#model-budget'),new RegExp(stream.model_compute.BIG.p99_ms.toFixed(3)));
    for(const mode of ['isolated','model_compute_all','model_compute']){
      await p.selectOption('#stream-window',mode);
      const rows=await p.locator('#model-time tr').evaluateAll(nodes=>nodes.map(n=>Array.from(n.querySelectorAll('td'),c=>c.textContent).slice(1)));
      assert.deepEqual(rows,['BIG','SMALL'].map(k=>{
        const r=mode==='isolated'?alone[k.toLowerCase()]:stream[mode][k];
        return [r.p50_ms??r.median_ms,r.p99_ms,r.max_ms].map(x=>x.toFixed(3));
      }));
    }
    const gaps=[...stream.late].sort((a,b)=>b.interval_ms-a.interval_ms);
    assert.equal(await p.locator('#gap-index option').count(),gaps.length);
    for(const [i,r] of gaps.entries()){
      await p.selectOption('#gap-index',String(i));
      assert.deepEqual(await p.locator('#gap-pair span').allTextContents(),
        [r.trigger_interval_ms,r.interval_ms].map(x=>x==null?'Unknown':x.toFixed(3)+' ms'));
      const text=await p.innerText('#gap-story');
      assert.ok(text.includes(r.seq.toLocaleString('en-US'))&&text.includes(r.work_us.toFixed(1)+' µs'));
    }
    if(gaps.length)await p.selectOption('#gap-index','0');
    await p.locator('#stream-report').evaluate(n=>n.scrollIntoView());
    await layout('stream');
    console.log('PASS model windows, isolated model steps and every late output against its release tick.');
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
    const faders=require('../docs/evidence/field/faders.json').observed;
    assert.deepEqual(data.faders,faders);
    await p.click('#move-details summary');
    for(const move of ['-6','6']){
      await p.selectOption('#move',move);
      const db=v=>v.toFixed(2).replace('-','−');
      const actual=await p.locator('#move-values tr').evaluateAll(rows=>rows.map(r=>Array.from(r.cells,c=>c.textContent)));
      assert.deepEqual(actual,faders.classes.map(c=>{
        const v=c[move];
        return [c.label.replaceAll('_',' '),db(v.median_db),db(v.median_abs_rest_db),v.within_2db+' / 5'];
      }));
      assert.ok((await p.innerText('#move-result')).includes(db(faders.all[move].median_db)+' dB'));
    }
    await p.locator('#faders').evaluate(n=>n.scrollIntoView());
    await layout('faders');
    await p.click('#move-details summary');
    console.log('PASS 40 measured gain changes and the rest of the scene.');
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
    assert.ok(data.runs.first&&data.runs.qplms&&data.runs.field&&data.runs.quiet);
    assert.equal(data.primary,'quiet');
    assert.equal(await p.locator('#runs tr').count(),Object.keys(data.runs).length);
    for(const row of audit){
      const d=p.locator('#target-'+row.id);
      assert.equal(await d.locator('summary b').textContent(),row.result);
      assert.equal(await d.locator('p').textContent(),row.detail);
      if(row.result!=='PASS')assert.ok(await d.locator('p').isVisible());
    }
    await p.evaluate(()=>document.querySelectorAll('details').forEach(el=>el.open=true));
    const schedule=require('../docs/evidence/field/clocks/results.json').aggregate;
    assert.deepEqual(data.scheduling,schedule);
    const tableText=selector=>p.locator(selector+' tr').evaluateAll(nodes=>nodes.map(n=>Array.from(n.cells,c=>c.textContent)));
    for(const choice of ['BA','DC']){
      await p.selectOption('#schedule-pair',choice);
      const opts=[...choice].reverse().map(k=>schedule.profiles[k]);
      const t=await tableText('#schedule-data');
      assert.deepEqual(t[0].slice(1),opts.map(v=>String(v.late)));
      assert.deepEqual(t[1].slice(1),opts.map(v=>v.late_by_round.join(' / ')));
      assert.deepEqual(t[5].slice(1),opts.map(v=>v.cpu_cores.toFixed(2)));
    }
    await p.locator('#host-study').evaluate(n=>n.scrollIntoView());
    await layout('host');
    assert.equal(await p.inputValue('#player-run'),data.primary);
    for(const [key,r] of Object.entries(data.runs)){
      if(!r.playout)continue;
      await p.selectOption('#player-run',key);
      const results=JSON.parse(fs.readFileSync(path.resolve(__dirname,'..',r.folder,'playout.json')));
      const t=await tableText('#player-rows');
      for(const [i,label] of ['exact','earlier','adaptive'].entries()){
        const row=results.recorded[label];
        assert.deepEqual(t[i].slice(1),[row.under.toLocaleString('en-US'),row.rebuffer_ms.toFixed(1),
          row.queue_p01_p50_p95_p99_max_ms[1].toFixed(1)]);
      }
      assert.equal(await p.getAttribute('#return-clock','href'),'../'+r.folder+'/returns.ns.gz');
    }
    await p.selectOption('#player-run',data.primary);
    await p.locator('#player-test').evaluate(n=>n.scrollIntoView());
    await layout('playback');
    const reserve=require('../docs/evidence/field/reserve.json');
    const monitor=require('../docs/evidence/field/monitor.json');
    const labels=await p.locator('#buffer-case option').evaluateAll(items=>items.map(item=>item.value));
    assert.equal(labels.length,6);
    for (const option of labels){
      await p.selectOption('#buffer-case',option);
      const actual=await p.locator('#queue-bars small').allTextContents();
      const [kind,part]=option.split('/');
      const ms=x=>x.toLocaleString('en-US',{minimumFractionDigits:1,maximumFractionDigits:1})+' ms';
      assert.equal(actual.length,4);
      for (const [i,id] of ['adaptive','short','reserve','deep'].entries()){
        const row=kind==='browser'?monitor.trials[+part][id].at(-1):reserve[kind][part][id];
        const start=kind==='browser'?row.startup/16:row.startup_ms;
        const waiting=kind==='browser'?row.gapFrames/16:row.waiting_ms;
        assert.ok(actual[i].includes(ms(start)+' startup')&&actual[i].includes(ms(waiting)+' waiting'),option);
      }
    }
    await p.locator('#reserve').evaluate(n=>n.scrollIntoView());
    await layout('queues');
    console.log('PASS six playback queue comparisons including paired browser arrivals');
    await p.evaluate(()=>window.scrollTo(0,0));
    console.log('PASS balanced scheduling pairs and measured host returns through three listening policies.');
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
      if(run.host_delivery){
        const example=require('../site/listen/stalls/index.json')[key];
        assert.equal(example.clock_sha256,run.host_delivery.timing_sha256);
        const checkClip=async mode=>{
          const item=example.clips[mode];
          await p.click('[data-cut="'+mode+'"]');
          await p.waitForFunction(file=>document.querySelector('#stall-save').href?.endsWith('/'+file)&&
            !document.querySelector('#stall-play').disabled,item.file);
          assert.equal(await p.getAttribute('[data-cut="'+mode+'"]','aria-pressed'),'true');
          assert.equal(await p.isVisible('#stall-key'),item.gaps.length>0);
          if(mode!=='file')assert.match(await p.innerText('#stall-status'),new RegExp(item.startup_ms+' ms'));
          await p.click('#stall-near');
          await p.waitForFunction(()=>document.querySelector('#stall-play').textContent==='Pause'&&
            Number(document.querySelector('#stall-position').value)>.06);
          await p.click('#stall-play');
          assert.equal(await p.innerText('#stall-play'),'Play');
          assert(Number(await p.inputValue('#stall-position'))>0);
        };
        await p.waitForSelector('#stall-play:enabled');
        assert((await p.innerText('#stall-fact')).includes((example.return_gap_ns/1e6).toFixed(3)));
        for(const mode of ['adaptive','file','reserve'])await checkClip(mode);
        await p.fill('#stall-position','5.92');
        await p.click('#stall-play');
        await p.waitForFunction(()=>document.querySelector('#stall-play').textContent==='Replay');
        await p.click('#stall-tick');
        assert((await p.innerText('#readout')).includes('source '+example.before_seq.toLocaleString('en-US')+' ·'));
        await p.click('[data-cut="adaptive"]');
        await p.locator('#stall-title').evaluate(el=>el.scrollIntoView());
        await layout(key==='field'?'return-clock':null);
      }else assert(await p.isHidden('#stall'));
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
    const damaged='**/listen/stalls/quiet-adaptive.wav';
    await p.route(damaged,r=>r.fulfill({body:Buffer.alloc(120)}));
    await p.goto(origin+'faults.html?run=quiet#stall');await ready();
    await p.waitForFunction(()=>document.querySelector('#stall-status').textContent.includes('Could not verify'));
    assert(await p.isDisabled('#stall-play'));
    await p.unroute(damaged);
    await p.click('[data-cut="adaptive"]');
    await p.waitForSelector('#stall-play:enabled');
    assert.equal(await p.innerText('#stall-play'),'Play');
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

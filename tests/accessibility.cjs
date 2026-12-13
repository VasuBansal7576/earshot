/* Automated WCAG rules for the listening pages and QNX controller.
 * No device access, network access beyond the loopback application, or user data. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const axe=require.resolve('axe-core/axe.min.js');
const stats={t:'stats',engine:'onnxruntime',pipeline:'core_real',safety_engine:'core_real',high_res_timer:1,
  src:'BIG',streaming:0,source_blocks:1700,blocks:1700,ai_pid:101,ai_ready_pid:101,small_pid:55,small_ready_pid:55,
  action_serial:3,preset:'cafe',profile:'normal',empathy:'normal',g_voice_db:6,g_rest_db:-20,tracks:0,horn:0,
  gains:Array(20).fill(-20),levels:Array(20).fill(-120),meter:Array(20).fill(-120),meter_mask:0,tracks_active:0,
  slack_ms:[5.9,5.6,5.92],in_dbfs:-30.5,out_dbfs:-20.2,peak_dbfs:-16,gr_db:0,ceiling_dbfs:-6,
  intervals_over_12ms:0,safety_missing:0,tx_drops:0,silent_blocks:0,host_repeats:0,worst_interval_ms:6.4};
stats.gains[17]=6;
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const log=[],failures=[];
  async function collect(page,name,viewport){
    const data=await page.evaluate(async()=>{
      const result=await axe.run(document,{
        runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']},
        resultTypes:['violations','incomplete']
      });
      return {version:result.testEngine.version,passes:result.passes.length,
        flagged:result.incomplete.map(x=>[x.id,x.nodes.length]),
        violations:result.violations.map(x=>({id:x.id,impact:x.impact,nodes:x.nodes.map(n=>({
          element:n.target.join(' '),explanation:n.failureSummary,html:n.html.slice(0,180)
        }))}))};
    });
    const issue=data.violations.reduce((sum,x)=>sum+x.nodes.length,0);
    console.log(name,viewport,issue,data.violations.map(x=>x.id+' × '+x.nodes.length).join(', '));
    log.push({name,viewport,...data});
    if(issue)failures.push(name+' '+viewport);
  }
  try{
    const list=fs.readdirSync('site').filter(n=>n.endsWith('.html')).sort();
    list.push('loop.html?mode=mac','compare.html#words','compare.html#presets','phone');
    const choice=process.env.EARSHOT_ACCESSIBILITY?.split(',');
    for(const view of list){
      if(choice&&!choice.includes(view))continue;
      const phone=view==='phone';
      const page=await browser.newPage({viewport:{width:phone?390:1280,height:896},reducedMotion:'reduce'});
      page.setDefaultTimeout(10000);
      page.on('pageerror',e=>failures.push(view+' '+e.message));
      await page.route('**/*',route=>{
        const url=route.request().url();
        if(!url.startsWith(origin))return route.abort();
        if(url===origin+'controller.html')return route.fulfill({contentType:'text/html; charset=utf-8',body:fs.readFileSync('phone/index.html')});
        if(url===origin+'status')return route.fulfill({json:{available:false}});
        return route.continue();
      });
      await page.routeWebSocket('**/*',ws=>{
        if(ws.url().endsWith('/ws')||ws.url().endsWith('/control'))ws.send(JSON.stringify(stats));
        else ws.close();
      });
      await page.goto(origin+(phone?'controller.html':view));
      await page.addScriptTag({path:axe});
      if(phone){
        for(const tab of await page.locator('.tab-btn').all()){
          await tab.click();
          await collect(page,'phone-'+await tab.getAttribute('data-tab'),390);
        }
      }else{
        if(view==='index.html'){
          await page.click('#explore-open');
          await collect(page,'explore-topics',1280);
          await page.setViewportSize({width:390,height:780});
          await page.fill('#explore-query','voice');
          await collect(page,'explore-search',390);
          await page.setViewportSize({width:1280,height:896});
          await page.click('#explore-close');
          await page.click('#reveal summary');
          await page.click('#next-fault');
          await page.locator('#mark-spot:enabled').waitFor();
          await page.fill('#block','97');
          await page.click('#mark-spot');
          await collect(page,'handoff-mark',1280);
          await page.click('#lift');
          await collect(page,'handoff-answer',1280);
          await page.click('#meeting-words summary');
          await page.locator('#meeting-lines button').first().waitFor();
          await page.locator('#meeting-lines button').first().click();
          await page.click('#repeat summary');
          await page.waitForFunction(()=>document.querySelector('#meeting-go').textContent.includes('Resume'));
        }
        if(view==='offline.html'){
          await page.click('[data-mode="crash"]');
          await page.click('#heard-none');
          await collect(page,'offline-mark',1280);
          await page.click('#jump');
          await collect(page,'offline-answer',1280);
          await page.click('[data-mode="listen"]');
        }
        if(view==='studio.html'){
          await page.locator('#play:enabled').waitFor();
          await page.locator('#personal > summary').click();
          await page.locator('#personal-advanced > summary').click();
          await page.setInputFiles('#personal-file',require('./personal.cjs').recording());
          await collect(page,'studio-personal',1280);
          await page.click('#personal-start');
          await page.locator('#personal-return:visible').waitFor({timeout:30000});
          await page.setViewportSize({width:360,height:845});
          await collect(page,'studio-processed',360);
          await page.click('#personal-return');
          await page.locator('#play:enabled').waitFor();
          await page.locator('#personal > summary').click();
          await page.setViewportSize({width:1280,height:896});
        }
        if(view==='focus.html'){
          await page.click('#separate');
          await page.locator('#repeat summary').click({timeout:30000});
        }
        if(view==='live.html'){
          await page.click('#challenge summary');
          await collect(page,'live-choose-word',1280);
          await page.setViewportSize({width:375,height:820});
          await collect(page,'live-choose-word',375);
          await page.setViewportSize({width:1280,height:896});
          await page.click('#challenge summary');
          await page.click('#carry summary');
          await page.fill('#carry-input','1'+'1o'.repeat(21));
          await page.locator('#carry-details:visible').waitFor();
          await collect(page,'live-mix-review',1280);
          await page.click('#carry summary');
          await page.check('#forward');
        }
        if(view==='taps.html'){
          await page.locator('#spot:visible').waitFor();
          await page.click('#notes summary');
        }
        if(view==='table.html'){
          await page.locator('#play:enabled').waitFor();
          await collect(page,'table-play',1280);
          await page.click('#play');
          await page.click('[data-seat="2"]');
          await page.click('#guess');
          await page.waitForSelector('#outcome');
          if(await page.textContent('#play')==='Pause')await page.click('#play');
          await page.click('#personal summary');
          await page.click('.notes summary');
        }
        if(view==='kitchen.html'){
          await page.locator('#go:enabled').waitFor();
          await page.locator('#readout:visible').waitFor();
          await collect(page,'kitchen-example',1280);
          await page.click('#personal summary');
          await page.click('#decision summary');
          await page.locator('#readout .learn summary').first().click();
          await page.click('[data-route="2"]');
        }
        if(view==='lookup.html'){
          await page.click('#show');
          await page.waitForSelector('#deck');
          await page.click('#reference summary');
          await page.click('#matrix summary');
          await page.click('#controls summary');
        }
        if(view==='endurance.html'){
          await page.waitForSelector('#report');
          await page.selectOption('#clock','arm');
          await page.fill('#window','199');
          await page.evaluate(()=>document.querySelectorAll('details').forEach(x=>x.open=true));
        }
        if(view==='passing.html'){
          await page.locator('#scene:enabled').waitFor();
          await page.click('[data-scene="without"]');
          await page.click('[data-mode="combined"]');
          await page.click('#deck summary');
          await page.click('#pairs summary');
          await page.click('#open-answer summary');
          await page.click('#open-get');
          await page.locator('#open-play:enabled').waitFor();
        }
        if(view==='front.html'){
          await page.waitForSelector('.cells button');
          await page.click('[data-take="combined"]');
          await page.click('#conversation-design summary');
          await page.click('#scene-scores summary');
        }
        if(view==='session.html'){
          await collect(page,'first-listen-home',1280);
          await page.check('input[value="A"]');
          await page.click('#begin');
          await collect(page,'first-listen-question',1280);
          await page.click('#play');
          await page.locator('#options button').first().waitFor({timeout:16000});
        }
        if(view==='lab.html')await page.waitForSelector('.scene-btn');
        if(view==='recordings.html'){
          await page.locator('#model-clip:visible').waitFor();
          await page.click('#model-details summary');
          await page.click('#books-details summary');
        }
        await collect(page,view,1280);
        await page.setViewportSize({width:390,height:844});
        await collect(page,view,390);
      }
      await page.close();
    }
    assert.ok(log.length,'No test surfaces');
  }finally{
    fs.writeFileSync(path.join(folder,'accessibility.json'),JSON.stringify(log,null,2)+'\n');
    await browser.close();
  }
  assert.deepEqual(failures,[]);
  console.log('PASS',log.length,'automated states. Manual accessibility and assistive technology review remain separate.');
})().catch(e=>{console.error(e);process.exitCode=1});

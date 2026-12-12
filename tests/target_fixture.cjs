/* Browser failure controls. Intercept both sockets locally, with no guest. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright-core');
const [base,folder]=process.argv.slice(2);
const sample=fs.readFileSync(path.join(__dirname,'../site/listen/crash/word-in.wav'));
const input=sample.subarray(sample.indexOf('data')+8);
const state={t:'stats',engine:'onnxruntime',pipeline:'core_real',safety_engine:'core_real',high_res_timer:1,
  src:'BIG',streaming:0,source_sessions:0,ai_pid:101,ai_ready_pid:101,small_pid:55,small_ready_pid:55,
  action_serial:3,preset:'cafe',profile:'normal',g_voice_db:6,g_rest_db:-20,tracks:0,stopped_pid:0,
  intervals_over_12ms:0,safety_missing:0,restarts:0};
async function check(){
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const errors=[],commands=[];
  try{
    const p=await browser.newPage({viewport:{width:1274,height:863},reducedMotion:'reduce'});
    p.on('pageerror',e=>errors.push(e.message));
    p.setDefaultTimeout(7000);
    let report,socket,sequence,receipt,mode;
    await p.route('**/status',r=>r.fulfill({json:{available:false}}));
    await p.routeWebSocket('**/*',ws=>{
      if(ws.url().endsWith('/control')){
        report=()=>ws.send(JSON.stringify(state));
        ws.onMessage(value=>{
          const {t,action}=JSON.parse(value);
          commands.push([mode,t,action]);
          receipt={serial:++state.action_serial,old:state.ai_pid,new:state.ai_pid+1};
          Object.assign(state,{action:1,action_pid:receipt.old,action_rc:0,ai_pid:receipt.new,
            ai_ready_pid:receipt.new,restarts:state.restarts+1});
          report();
        });
        report();return;
      }
      assert.equal(new URL(ws.url()).search,'?source=talk_with_friend&take=1');
      socket=ws;sequence=0;
      state.streaming=1;state.source_sessions++;report();
      ws.send(JSON.stringify({rate:16000,frames:96,source:'talk_with_friend',can_inspect:mode!=='no-trace'}));
      ws.onMessage(value=>{
        assert.equal(value,'inspect 1530');
        state.streaming=0;report();
        const ticks=Array.from({length:1333},(_,j)=>[j,j*6e6,j>=478&&j<497?1:2,0,.125]);
        const take={schema:1,scene:'talk_with_friend',engine:'onnxruntime',first:197,blocks:1333,
          event:{kind:'kill',ns:ticks[478][1]},ticks,notices:'Controller test fixture'};
        ws.send(JSON.stringify({take,replacement:mode==='changed-pid'?{...receipt,old:88}:receipt}));
      });
    });
    const feed=async n=>{
      while(sequence<n){
        const i=sequence++,b=Buffer.alloc(1544);b.writeUInt32LE(i);
        if(i<1400)input.copy(b,8,i*768,(i+1)*768);
        if((mode==='prefix'&&i===65)||(mode==='ending'&&i===909))b[13]^=1;
        b.writeFloatLE(.125,776);
        socket.send(b);
        if(sequence%80===0)await p.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>resolve())));
      }
    };
    const wait=pattern=>p.waitForFunction(re=>new RegExp(re).test(document.getElementById('word-status').textContent),pattern);
    const prepare=async key=>{
      mode=key;
      socket=null;
      state.streaming=0;report();
      await p.click('#word-start');
      for(let k=0;k<120&&!socket;k++)await p.waitForTimeout(10);
      assert(socket);
    };
    await p.goto(base+'live.html#challenge');
    await p.waitForSelector('#word-start:enabled');
    for(const [width,height] of [[320,650],[375,820],[400,896],[501,800],[840,900],[841,920],[1024,840],[1051,840],[1280,912]]){
      await p.setViewportSize({width,height});
      const overflow=await p.evaluate(()=>[document.documentElement,...document.querySelectorAll('#challenge, #word-choices button')].filter(el=>el.scrollWidth>el.clientWidth+1).map(el=>el.tagName+' '+el.textContent.slice(0,12)));
      assert.deepEqual(overflow,[],String(width)+' '+overflow);
      if(width===375||width===1280)await p.locator('#challenge').screenshot({path:path.join(folder,'choose-'+width+'.png')});
    }
    await prepare('no-trace');await feed(1);await wait('decision log');
    await prepare('prefix');await feed(197);await wait('Different sentence');
    await prepare('interference');await feed(305);
    state.action_serial++;report();await feed(675);await wait('state changed');
    assert.deepEqual(commands,[]);
    for(const kind of ['ending','changed-pid','match']){
      await prepare(kind);
      await feed(330);
      await p.waitForFunction(()=>+document.getElementById('count').textContent>=300);
      await feed(675);await wait('restarted');
      await feed(1530);
      await p.locator('#target-result').waitFor();
      const result=await p.innerText('#target-result');
      if(kind==='match'){
        assert(result.includes('inside “sail”')&&result.includes('19 blocks'));
        await p.click('#target-result summary');
        assert((await p.innerText('#target-result')).includes(receipt.old+' → '+receipt.new));
        await p.click('#target-result summary');
        const focus=async()=>{
          await p.click('#target-result>button');
          await p.waitForFunction(()=>document.querySelector('.tk-play').textContent==='Pause');
          const current=+await p.inputValue('.tk-pad input');
          assert(current>=404&&current<530,current);
        };
        await focus();
        await p.waitForFunction(()=>+document.querySelector('.tk-pad input').value>540);
        await focus();
        await p.click('.tk-play');
        assert.equal(await p.innerText('.tk-play'),'Resume');
        await p.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
        for(const width of [320,375,1024,1280]){
          await p.setViewportSize({width,height:920});
          assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
          if(width===375||width===1280){
            await p.locator('#target-result').screenshot({path:path.join(folder,'result-'+width+'.png')});
            const issues=await p.evaluate(async()=>(await axe.run(document.getElementById('target-result'),{
              runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}
            })).violations.map(v=>v.id));
            assert.deepEqual(issues,[]);
          }
        }
      }else assert(result.includes('cannot place it'));
      await p.click('#take-erase');
      assert.equal(await p.locator('#target-result').textContent(),'');
    }
    assert.deepEqual(commands,['ending','changed-pid','match'].map(key=>[key,'chaos','kill_ai']));
    assert.deepEqual(errors,[]);
    console.log('PASS word-choice UI at 9 widths, no trace, prefix mismatch, competing command, changed suffix, unexpected PID, one confirmed replacement and erase. Local controls only.');
  }finally{await browser.close()}
}
check().catch(e=>{console.error(e);process.exitCode=1});

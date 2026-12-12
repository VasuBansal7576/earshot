/* The real playback and replay processors in muted Chrome. In the local-only
 * control, the browser sees timed packets made from a fixed stereo recording.
 * With --guest, independently collect the WebSocket packets from QNX. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright-core');
const {performance}=require('node:perf_hooks');

const [base,folder,arg]=process.argv.slice(2),guest=arg==='--guest';
assert.match(base,/^http:\/\/127\.0\.0\.1:\d+\/$/);

async function setup(page,audio){
  if(guest){
    page.on('websocket',socket=>{
      if(!socket.url().includes('/listen?source='))return;
      assert(socket.url().endsWith('?source=talk_with_friend&take=1'));
      socket.on('framereceived',({payload})=>{if(Buffer.isBuffer(payload))audio.push(payload)});
    });
    return ()=>{};
  }
  const state={t:'stats',engine:'onnxruntime',pipeline:'core_real',safety_engine:'core_real',high_res_timer:1,
    src:'BIG',streaming:0,source_sessions:0,ai_pid:101,ai_ready_pid:101,small_pid:55,small_ready_pid:55,
    action_serial:3,preset:'cafe',profile:'normal',g_voice_db:6,g_rest_db:-20,tracks:0,stopped_pid:0,
    intervals_over_12ms:0,safety_missing:0,restarts:0};
  const raw=['in','out'].map(k=>{
    const bytes=fs.readFileSync('site/listen/controller/'+k+'.wav');
    return bytes.subarray(bytes.indexOf('data')+8);
  });
  let report,timer;
  await page.route(base+'status',r=>r.fulfill({json:{available:false}}));
  await page.routeWebSocket('**/*',ws=>{
    if(ws.url().endsWith('/control')){
      report=()=>ws.send(JSON.stringify(state));
      report();return;
    }
    assert(ws.url().endsWith('/listen?source=talk_with_friend&take=1'));
    state.streaming=1;state.source_sessions++;report();
    ws.send(JSON.stringify({rate:16000,frames:96,source:'talk_with_friend',can_inspect:false}));
    let i=0;
    const start=performance.now();
    timer=setInterval(()=>{
      const target=Math.min(4800,Math.floor((performance.now()-start)/6));
      while(i<target){
        const block=Buffer.alloc(1544);block.writeUInt32LE(i);
        raw[0].copy(block,8,i*768,(i+1)*768);
        raw[1].copy(block,776,i*768,(i+1)*768);
        audio.push(block);
        ws.send(block);i++;
      }
    },9);
    ws.onClose(()=>clearInterval(timer));
  });
  return ()=>clearInterval(timer);
}

async function run(){
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio','--use-fake-device-for-media-stream']});
  const errors=[],audio=[];
  let release;
  try{
    const page=await browser.newPage({viewport:{width:1360,height:930},reducedMotion:'reduce'});
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{if(r.url().startsWith('http')&&!r.url().startsWith(base))errors.push(r.url())});
    page.setDefaultTimeout(11000);
    await page.addInitScript(()=>{
      const Native=window.AudioWorkletNode;
      window.reports=[];
      window.AudioWorkletNode=class extends Native{
        constructor(ctx,name,opts){
          super(ctx,name,opts);
          if(name==='earshot-rejoin'){
            this.port.addEventListener('message',e=>reports.push(e.data));
            this.port.start();
          }
        }
      };
    });
    release=await setup(page,audio);
    await page.goto(base+'live.html');
    if(!guest)await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
    const phase=(name,timeout=10000)=>page.waitForFunction(x=>document.getElementById('follow-audio').dataset.phase===x,name,{timeout});
    const count=async()=>Number((await page.innerText('#count')).replaceAll(',',''));
    const click=selector=>page.click(selector);
    const check=async width=>{
      await page.setViewportSize({width,height:875});
      const fits=await page.evaluate(()=>{
        const screen=document.documentElement.scrollWidth<=innerWidth+1;
        const audio=document.getElementById('follow-audio');
        return screen&&audio.scrollWidth<=audio.clientWidth+1;
      });
      assert(fits,'Clipping at '+width);
    };
    const shot=async name=>{
      const target=page.locator('#follow-audio').locator('xpath=../..');
      await target.screenshot({path:path.join(folder,'catch-'+name+'.png'),animations:'disabled'});
    };
    await page.waitForFunction(()=>document.getElementById('connection').textContent==='QNX ready');
    assert(await page.isHidden('#follow-audio'));
    await page.selectOption('#source','talk_with_friend');
    await click('#start');
    await phase('wait');
    assert(await page.isDisabled('#again-two'));
    await phase('ready');
    await click('#again-two');
    await phase('repeat');
    const at=await count();
    assert(await page.isDisabled('#ab-room'));
    assert.match(await page.innerText('#again-delay'),/2\.0 s/);
    await phase('catch');
    const during=await count();
    assert(during>at+170);
    for(const width of [320,360,375,390,412,495,540,800,835,841,885,1024,1300]){
      await check(width);
      if(width===390||width===1300){
        await shot(width);
        if(!guest){
          const access=await page.evaluate(async()=>(
            await axe.run('#follow-audio',{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})
          ).violations.map(v=>[v.id,v.nodes.map(n=>n.target)]));
          assert.deepEqual(access,[]);
        }
      }
    }
    assert(await page.isDisabled('#ab-qnx'));
    await phase('current',14000);
    const back=await count();
    assert(back>at+1700);
    assert(!await page.isDisabled('#ab-qnx'));
    assert(await page.isHidden('#again-progress'));
    assert(await page.isHidden('#receipt'));
    await click('#ab-room');await click('#again-two');
    await phase('repeat');
    await click('#again-two');await phase('current');
    assert.equal(await page.getAttribute('#ab-room','aria-pressed'),'true');
    await click('#ab-qnx');await click('#again-two');await phase('repeat');
    const latest=await count();
    await click('#rewind');
    await page.waitForSelector('#receipt');
    assert(await page.isHidden('#follow-audio'));
    const reports=await page.evaluate(()=>reports);
    assert.equal(reports.filter(r=>r.state==='repeat').length,3);
    assert.equal(reports.filter(r=>r.state==='current').length,2);
    const start=reports.find(r=>r.state==='repeat');
    const speeds=reports.filter(r=>r.state==='catch');
    assert.equal(speeds.length,50);
    assert.equal(speeds[0].at,start.at+32000);
    for(const [j,m] of speeds.entries()){
      assert.equal(m.at,start.at+32000+3200*j);
      assert(Math.abs(m.delay-(500-j*10)*64)<=112);
    }
    assert.equal(reports.find(r=>r.state==='current').at,start.at+192000-1);
    // Last phrase is always the latest pair of original tracks, even when
    // the user is listening to an earlier segment of the room.
    const files=[];
    for(const [id,offset] of [['save-in',8],['save-out',776]]){
      const save=page.waitForEvent('download');
      await click('#'+id);
      const bytes=fs.readFileSync(await (await save).path());
      assert.equal(bytes.toString('ascii',0,4),'RIFF');
      assert.equal(bytes.readUInt16LE(20),3);
      assert.equal(bytes.length,44+1333*768);
      const expected=Buffer.concat(audio.map((x,k)=>{
        assert.equal(x.readUInt32LE(),k);
        return x.subarray(offset,offset+768);
      }));
      const pos=expected.indexOf(bytes.subarray(44));
      assert(pos>=0&&pos%768===0,'A saved track changed during playback');
      files.push(pos/768+1333);
    }
    assert(files[0]===files[1]&&files[0]>=latest&&files[0]<=audio.length);
    await click('#forget');
    assert(await page.isHidden('#receipt'));
    assert.deepEqual(errors,[]);
    const view={source:guest?'QNX':'synthetic clock',at,during,back,latest,files,frames:192000,events:reports};
    fs.writeFileSync(path.join(folder,'rejoin-samples.json'),JSON.stringify(view,null,2)+'\n',{flag:'wx'});
    console.log('PASS',view.source,'two seconds repeated, 10 s catch-up, 50 progress points, early return, 13 widths, packet count advanced',back-at,'blocks. Both saved tracks exactly match 1333 original packets ending at',files[0]-1);
  }finally{
    release?.();
    await browser.close();
  }
}
run().catch(e=>{console.error(e);process.exitCode=1});

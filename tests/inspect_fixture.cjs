/* Synthetic signals to exercise the viewer and damage detection, never QNX evidence. */
const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const {capture}=require('./inspect_helpers.cjs');

(async()=>{
  const [base,folder]=process.argv.slice(2);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const errors=[];
  try{
    const context=await browser.newContext({viewport:{width:1140,height:900},reducedMotion:'reduce'});
    const p=await context.newPage();
    p.on('pageerror',e=>errors.push(e.message));
    p.setDefaultTimeout(9500);
    // Load only the viewer. A fixture must never connect to either guest.
    await p.route(base+'fixture.html',route=>route.fulfill({contentType:'text/html',body:`
      <!doctype html><html lang="en"><head>
      <meta charset="utf-8"><title>Signal fixture</title>
      <link rel="icon" href="data:,"><link rel="stylesheet" href="listen/room.css">
      </head><body><main></main><script src="listen/transport.js"></script>
      <script src="listen/take.js"></script></body></html>`}));
    await p.goto(base+'fixture.html');
    const covered=await p.evaluate(()=>{
      const root=document.querySelector('main');
      const a=new Float32Array(1333*192),b=new Float32Array(a.length),ticks=[];
      let ns=0;
      for(let i=0;i<1333;i++){
        const peak=Math.fround(.03+.09*Math.abs(Math.sin(i*.019)));
        for(let j=0;j<192;j++){
          b[i*192+j]=Math.sin(j/5)*peak;
          a[i*192+j]=Math.cos(j/13)*peak;
        }
        b[i*192]=peak;
        ticks.push([i,ns,i<4?0:i>700&&i<735?1:2,i>1100?1:0,peak]);
        if(i===610)ticks.push([i,ns+=23000000,0,0,0]);
        ns+=6000000;
      }
      const data={schema:1,scene:'cafe',engine:'onnxruntime',first:1014,blocks:1333,
        event:{kind:'pause',ns:ticks[698][1]+100,resume_ns:ticks[830][1]},ticks,
        notices:'Synthetic fixture only. </script><b id="should-not-exist">test</b> ◎ 京'};
      const broken=[
        {...data,blocks:1332},{...data,first:-1},{...data,scene:'recording'},
        {...data,engine:'?'},{...data,event:{kind:'kill',ns:ns+1}},
        {...data,ticks:ticks.slice(2)},{...data,ticks:ticks.slice(0,-1)},
        {...data,ticks:[[0,0,2,0,0],...ticks.slice(1)]}
      ];
      for(const o of broken){
        try{EarshotTake.display(root,o,[a,b],.1);return false}catch{}
      }
      for(const v of [Infinity,-1.25,NaN]){
        const bad=b.slice();bad[300]=v;
        try{EarshotTake.display(root,data,[a,bad],.1);return false}catch{}
      }
      window.fixture=EarshotTake.display(root,data,[a,b],.1);
      return true;
    });
    assert(covered);
    const {payload,src}=await capture(p,folder,'fixture',true);
    const damaged=path.join(folder,'test-damage.html');
    fs.writeFileSync(damaged,src.replace(payload,payload.slice(0,-4)+'ABCD'));
    assert.equal(await p.locator('#should-not-exist').count(),0);
    await p.evaluate(()=>fixture.clear());
    await p.goto(pathToFileURL(damaged).href);
    await p.getByText(/could not be verified/).waitFor();
    assert.equal(await p.locator('.tk-play').count(),0);
    assert.deepEqual(errors,[]);
    console.log('PASS replay controls, clocks, CSV, offline file, modified samples, malformed trace, 8 widths and 2 axe screens.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

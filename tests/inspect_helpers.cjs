'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');

function saved(filename){
  const src=fs.readFileSync(filename,'utf8');
  const payload=/<script id="record" type="text\/plain">([^<]+)<\/script>/.exec(src)[1];
  const hash=createHash('sha256').update(payload).digest('base64');
  assert(src.includes('data-digest="'+hash+'"'));
  const [meta,room,out]=payload.split('.').map(a=>Buffer.from(a,'base64'));
  const info=JSON.parse(meta);
  assert.equal(room.length,info.blocks*768);
  assert.equal(out.length,room.length);
  assert.equal(info.schema,1);
  assert(!src.includes('/Users/'));
  const counts=[0,0,0];
  let prior=-1,last=-1,held=0;
  for(const [seq,ns,lane,override,peak] of info.ticks){
    assert(ns>last);
    last=ns;
    if(seq===prior){held++;continue}
    assert.equal(seq,++prior);
    let value=0;
    for(let i=0;i<192;i++)value=Math.max(value,Math.abs(out.readFloatLE(seq*768+i*4)));
    assert.equal(peak,value);
    assert.ok(override>=0&&override<=6);
    ++counts[lane];
  }
  assert.equal(prior,info.blocks-1);
  assert.equal(info.ticks.length,held+info.blocks);
  return {info,counts,held,payload,src,out,room};
}

async function exercise(p,fixture){
  const panel=p.locator('.take-view');
  const current=p.locator('.tk-pad input');
  await panel.locator('.tk-play').waitFor();
  const position=async()=>+(await current.inputValue());
  await panel.locator('.tk-play').click();
  await p.waitForFunction(()=>+document.querySelector('.tk-pad input').value>=15);
  await panel.locator('.tk-in').click();
  assert.equal(await panel.locator('.tk-in').getAttribute('aria-pressed'),'true');
  await panel.locator('.tk-slow').click();
  const i=await position();
  assert(i>0);
  await p.waitForFunction(i=>+document.querySelector('.tk-pad input').value>i+5,i);
  await panel.locator('.tk-out').click();
  await panel.locator('.tk-play').click();
  assert.equal(await panel.locator('.tk-play').innerText(),'Resume');
  await panel.locator('.tk-jump').click();
  assert((await position())>0);
  assert.equal(await p.evaluate(()=>document.activeElement.matches('.tk-pad input')),true);
  const t=await position();
  await current.press('ArrowRight');
  assert.equal(await position(),t+1);
  await panel.locator('.tk-zero').click();
  assert.equal(await position(),0);
  for(const button of await panel.locator('.tk-events button').all()){
    await button.click();
    assert.match(await panel.locator('.tk-clock').innerText(),/Guest/);
  }
  if(fixture)assert.match(await panel.locator('.tk-clock').innerText(),/gap 23\.0 ms/);
  await panel.locator('summary').first().click();
  const [download]=await Promise.all([p.waitForEvent('download'),panel.locator('.tk-csv').click()]);
  const rows=fs.readFileSync(await download.path(),'utf8').trim().split('\n');
  assert.match(rows[0],/^seq,finish_from_first_ns,held,route,override,peak$/);
  assert(rows.length>=81);
  await panel.locator('summary').first().click();
  return rows;
}

async function checkCopy(context,location,folder,fixture=false){
  const p=await context.newPage();
  p.setDefaultTimeout(7500);
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('request',r=>{if(/^https?:\/\//.test(r.url()))errors.push(r.url())});
  p.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
  const name=path.basename(location,'.html');
  try{
    await p.addInitScript({path:require.resolve('axe-core/axe.min.js')});
    await p.goto(pathToFileURL(location).href);
    await p.waitForSelector('.tk-play');
    assert(await p.evaluate(()=>!!window.axe));
    await p.evaluate(()=>document.querySelectorAll('details').forEach(el=>el.open=true));
    for(const width of [1200,915,800,625,480,390,361,320]){
      await p.setViewportSize({width,height:950});
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'width '+width);
      assert.deepEqual(await p.evaluate(()=>[...document.querySelectorAll('button,[role],pre,summary')].filter(el=>el.clientWidth&&el.scrollWidth>el.clientWidth+1).map(el=>el.tagName)),[]);
      if([390,1200].includes(width)){
        {
          const issues=await p.evaluate(async()=>(await axe.run(document,{
            runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']},
            resultTypes:['violations']
          })).violations.map(v=>[v.id,v.nodes.map(n=>n.target)]));
          assert.deepEqual(issues,[]);
        }
        await p.evaluate(()=>document.querySelectorAll('details').forEach(el=>el.open=false));
        await p.screenshot({path:path.join(folder,name+'-'+width+'.png'),fullPage:true});
        await p.evaluate(()=>document.querySelectorAll('details').forEach(el=>el.open=true));
      }
    }
    await p.evaluate(()=>document.querySelectorAll('details').forEach(el=>el.open=false));
    await p.setViewportSize({width:1024,height:990});
    assert(await p.isVisible('.tk-volume'));
    await p.locator('.tk-volume input').fill('7');
    const rows=await exercise(p,fixture);
    assert.deepEqual(errors,[]);
    return rows;
  }finally{await p.close()}
}

async function capture(p,folder,name,fixture=false){
  const result=p.locator('.tk-export a');
  await result.waitFor({timeout:11500});
  const [d]=await Promise.all([p.waitForEvent('download'),result.click()]);
  assert.equal(d.suggestedFilename(),'Earshot-replay.html');
  const filename=path.join(folder,name+'.html');
  await d.saveAs(filename);
  const check=saved(filename);
  const inline=await exercise(p,fixture);
  assert.equal(inline.length-1,check.info.ticks.length);
  const standalone=await checkCopy(p.context(),filename,folder,fixture);
  assert.deepEqual(standalone,inline);
  return check;
}

async function inspect(p,folder,engine){
  await p.waitForSelector('#inspect:enabled');
  await p.click('#inspect');
  await p.waitForFunction(()=>document.querySelector('#inspect-state').textContent.match(/is ready|Could not/));
  assert.match(await p.innerText('#inspect-state'),/is ready/);
  assert.equal(await p.locator('.tk-volume').isVisible(),false);
  const name='take-'+engine;
  await p.locator('#take-wrap').screenshot({path:path.join(folder,name+'-live.png')});
  const check=await capture(p,folder,name);
  const {info,held,counts}=check;
  assert.equal(info.engine,engine);
  assert.equal(info.event.kind,'kill');
  assert.equal(info.blocks,1333);
  assert.ok(counts[1]>0&&counts[2]>0);
  assert.match(info.notices,/CIPIC/);
  const link=await p.getAttribute('.tk-export a','href');
  await p.click('#take-erase');
  await p.waitForSelector('#take-wrap',{state:'hidden'});
  assert.equal(await p.locator('#take *').count(),0);
  assert(await p.evaluate(url=>fetch(url).then(()=>false,()=>true),link));
  console.log('PASS live recording and standalone file',engine,info.blocks,counts,held);
  return {name,counts,held,blocks:info.blocks,event:info.event};
}

module.exports={inspect,capture,saved};

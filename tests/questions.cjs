// Scan all 30 randomized prompts with real, accelerated audio. No hardware in this test.
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const b=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const p=await b.newPage({viewport:{width:1260,height:880},reducedMotion:'reduce'});
    p.setDefaultTimeout(8000);
    await p.addInitScript(()=>{
      const play=HTMLMediaElement.prototype.play;
      HTMLMediaElement.prototype.play=function(){
        window.currentQuestionAudio=this;
        this.playbackRate=10;
        return play.call(this);
      };
    });
    const errors=[],audio=[],seen=new Set();
    p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
    p.on('request',req=>{
      if(req.method()!=='GET'||new URL(req.url()).origin!==new URL(origin).origin)errors.push(req.url());
      if(/room\/\d+s?-\d.mp3$/.test(req.url()))audio.push(req.url());
    });
    async function layout(title){
      for(const width of [320,360,390,540,640,840,860,912,1024,1280]){
        await p.setViewportSize({width,height:920});
        assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow at '+width);
        if(title&&(width===390||width===1280))await p.screenshot({path:path.join(folder,title+'-'+width+'.png')});
      }
    }
    await p.goto(origin+'compare.html#words');await layout('questions');
    assert.equal(audio.length,0);
    await p.route('**/room/*.mp3',r=>r.abort(),{times:1});
    await p.click('#hear');await p.waitForFunction(()=>document.querySelector('#hint').textContent.includes('Could not'));
    assert.ok(await p.isEnabled('#simulation')&&await p.isHidden('#responses'));
    await p.click('#hear');
    await p.evaluate(()=>{ window.interruptedClip=currentQuestionAudio });
    await p.click('#format-pairs');
    await p.waitForSelector('#test');
    assert.equal(await p.evaluate(()=>interruptedClip.paused),true);
    assert.ok(await p.isVisible('#test')&&await p.isHidden('#questions'));
    await p.click('#format-words');await p.waitForSelector('#questions');
    assert.ok(await p.isHidden('#responses')&&await p.isEnabled('#simulation'));
    for(let round=0;round<5;round++){
      const sim=round%2===0, rooms=new Set(), modes=[];
      await p.setChecked('#simulation',sim);
      for(let i=0;i<6;i++){
        rooms.add(await p.innerText('#location'));
        assert.equal(await p.textContent('#progress'),'Detail '+(i+1)+' / 6');
        assert.ok(await p.isHidden('#responses')&&await p.isHidden('#answers'));
        await p.click('#hear');await p.waitForSelector('#responses button');
        const [,id,s,version]=audio.at(-1).match(/room\/(\d+)(s?)-(\d).mp3$/);
        assert.equal(!!s,sim);
        assert.equal(await p.textContent('#question'),await p.evaluate(id=>prompts[id][0],id));
        const answer=await p.evaluate(id=>choices[id][0],id);
        assert.ok(await p.isDisabled('#simulation'));
        assert.equal(await p.locator('#responses button').count(),4);
        assert.equal(seen.has(id),false);seen.add(id);modes.push(version);
        if(!round&&!i){
          await layout('question');
          await p.click('#hear');await p.waitForFunction(()=>document.querySelector('#hear span').textContent.includes('Replay'));
        }
        await p.getByRole('button',{name:i===5?'Couldn’t tell':answer,exact:true}).click();
      }
      assert.equal(rooms.size,6);assert.equal(modes.sort().join(''),'000111');
      assert.equal(await p.locator('#review article').count(),6);
      assert.match(await p.textContent('#score'),/5 of 6/);
      assert.equal((await p.locator('#totals b').allTextContents()).reduce((a,t)=>a+Number(t.match(/(\d) of/)[1]),0),5);
      if(!round)await layout('question-result');
      assert.ok((await p.locator('#review a').first().getAttribute('href')).includes('simulation='+Number(sim)));
      if(round!==4)await p.click('#next-set');
    }
    assert.equal(seen.size,30);
    assert.match(await p.textContent('#next-set'),/Reshuffle/);
    await p.click('#next-set');await p.uncheck('#simulation');
    await p.click('#format-pairs');await p.waitForSelector('#test');
    assert.deepEqual(errors,[]);
    console.log('PASS 30 clips, six rooms and three recordings per condition per round, both profile modes, stop, failure, replay and reveal.');
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

/* Last phrase with decisions from the output owner. One set of controls
 * and integrity checks serves both the local application and saved HTML. */
'use strict';
window.EarshotTake = (()=>{
  const style = `
.take-view{--dark:#132834;--fg:#f7f5ee;--mint:#baffde;--peach:#ffae85;--pale:#d9e8ec;
 color:var(--fg);background:var(--dark);min-width:0;border-radius:21px;padding:clamp(18px,3vw,38px);
 font:16px/1.5 -apple-system,BlinkMacSystemFont,Arial,sans-serif}
.take-view *{box-sizing:border-box}
.take-view [hidden]{display:none!important}
.take-view :focus-visible{outline:3px solid var(--peach);outline-offset:3px}
.take-view h2{font:normal clamp(34px,3.7vw,55px)/1.08 Georgia,serif;letter-spacing:-.05em;max-width:21ch;margin:10px 0 20px}
.take-view p{font-size:16px;color:var(--pale);margin:10px 0;max-width:69ch}
.take-view .tk-kicker,.take-view .tk-label,.take-view .tk-clock{font:600 12px/1.5 ui-monospace,Menlo,monospace;letter-spacing:.04em;color:var(--mint)}
.take-view .tk-kicker{text-transform:uppercase}
.take-view .tk-row{display:flex;align-items:center;flex-wrap:wrap;gap:8px 11px;margin:14px 0}
.take-view button{min-height:44px;border:1px solid #81a1ad;padding:9px 17px;color:var(--fg);background:transparent;
 font:600 15px/1.25 -apple-system,BlinkMacSystemFont,Arial,sans-serif;border-radius:30px;cursor:pointer}
.take-view button:enabled:hover{border-color:white;text-decoration:underline}
.take-view button:disabled{opacity:.55;cursor:default}
.take-view button[aria-pressed=true]{background:var(--fg);color:var(--dark);border-color:var(--fg)}
.take-view button.tk-play{background:var(--mint);border-color:var(--mint);color:var(--dark);min-width:100px}
.take-view .tk-clock{letter-spacing:0;color:var(--fg);font-variant-numeric:tabular-nums}
.take-view .tk-readout{display:grid;gap:5px;font-weight:570;color:white;line-height:1.4;margin:16px 0 0}
.take-view .tk-chart{display:grid;grid-template-columns:auto minmax(0,1fr);gap:13px;margin:20px 0 12px}
.take-view .tk-keys{font-size:14px;line-height:24px;text-align:right;align-self:end;font-weight:580}
.take-view .tk-keys span{display:block;height:24px}
.take-view .tk-pad{position:relative;min-width:0;height:176px}
.take-view canvas,.take-view .tk-pad input[type=range]{width:100%;height:100%;display:block}
.take-view .tk-pad input[type=range]{position:absolute;inset:0;opacity:0;margin:0;cursor:ew-resize}
.take-view .tk-pad:focus-within{outline:2px solid var(--peach);outline-offset:3px}
.take-view .tk-events button{font-weight:550;font-size:14px;padding:8px 13px;border-radius:10px}
.take-view .tk-events{gap:8px}
.take-view .tk-mark{color:var(--peach)}
.take-view .tk-muted,.take-view details,.take-view .tk-info{font-size:14px;color:var(--pale);line-height:1.5}
.take-view details{margin-top:18px;border-top:1px solid #56727d;padding-top:14px}
.take-view summary{font-size:15px;font-weight:600;cursor:pointer;min-height:30px}
.take-view pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px;line-height:1.55}
.take-view a{color:var(--mint);font-size:15px;text-underline-offset:4px}
.take-view .tk-export{margin-top:24px}
.take-view .tk-jump{color:var(--peach);border-color:var(--peach)}
.take-view .tk-volume{display:flex;gap:10px;align-items:center;font-size:15px;max-width:320px;margin:14px 0}
.take-view .tk-volume input{min-width:0;width:100%;height:35px;accent-color:var(--mint)}
@media(max-width:540px){
 .take-view .tk-chart{gap:7px}
 .take-view .tk-keys{font-size:12px}
 .take-view button,.take-view .tk-events button{padding:8px 12px;font-size:14px}
 .take-view button.tk-play{min-width:85px}
 .take-view .tk-row{gap:8px}
 .take-view .tk-clock{font-size:12px}
 .take-view .tk-readout{font-size:15px}
}
@media(forced-colors:active){.take-view button[aria-pressed=true]{outline:3px double CurrentColor}}
`;

  function verify(info, audio){
    function valid(ok){if(!ok)throw Error('Audio and decision log differ.')}
    const n=info.blocks;
    valid(info.schema===1&&Number.isSafeInteger(n)&&n>=80&&n<=1333);
    valid(['talk_with_friend','cafe','kitchen','park','street','home_alone'].includes(info.scene));
    valid(['onnxruntime','neon-speech'].includes(info.engine));
    valid(Number.isSafeInteger(info.first)&&info.first>=0&&info.first<1e9);
    valid(audio.length===2&&audio.every(a=>a instanceof Float32Array&&a.length===n*192));
    valid(audio[0].every(x=>Math.abs(x)<=1)&&audio[1].every(x=>Math.abs(x)<=.501188));
    const blocks=[],ticks=info.ticks;
    valid(Array.isArray(ticks)&&ticks.length>=n&&ticks.length<=3800);
    let last=-1;
    for(const row of ticks){
      valid(Array.isArray(row)&&row.length===5);
      const [offset,ns,lane,open,peak]=row;
      valid([offset,ns,lane,open].every(Number.isSafeInteger)&&offset>=0&&offset<n);
      valid(lane>=0&&lane<=2&&open>=0&&open<=6&&ns>last&&(!blocks.length?ns===0:true));
      valid(Number.isFinite(peak)&&peak>=0&&peak<=.501188);
      const gap=last<0?0:ns-last;
      last=ns;
      if(offset===blocks.length-1){
        const b=blocks[offset];
        b.holds++;b.until=ns;b.gap=Math.max(b.gap,gap);
      }else{
        valid(offset===blocks.length);
        let seen=0;
        for(let i=offset*192;i<offset*192+192;i++)seen=Math.max(seen,Math.abs(audio[1][i]));
        valid(seen===peak);
        blocks.push({ns,until:ns,lane,open,peak,gap,holds:0});
      }
    }
    valid(blocks.length===n&&typeof info.notices==='string'&&info.notices.length<24000);
    const e=info.event;
    if(e!==null){
      valid(['kill','pause'].includes(e.kind)&&Number.isSafeInteger(e.ns)&&e.ns>=0&&e.ns<=last);
      if(e.resume_ns!==undefined)valid(e.kind==='pause'&&Number.isSafeInteger(e.resume_ns)&&e.resume_ns>e.ns&&e.resume_ns<=last);
    }
    return blocks;
  }

  function mount(root, Player, info, audio, blocks, level, offline){
    const $=id=>root.querySelector('.tk-'+id);
    const text=(id,value)=>{if($(id).textContent!==value)$(id).textContent=value};
    const format=n=>n.toLocaleString('en-US');
    const time=s=>s.toFixed(3)+' s';
    const f=info.first,n=blocks.length;
    const names=['Room','Backup','Main'];
    const notes=['','siren','three beeps','four beeps','horn','unclassified tone','monitor unavailable'];
    const labels={talk_with_friend:'A friend in a café',cafe:'Busy café',kitchen:'Kitchen',park:'Park',street:'Street',home_alone:'Home'};
    const engine=info.engine==='neon-speech'?'Arm trial':'ONNX Runtime';
    root.classList.add('take-view');
    root.innerHTML=`<div class="tk-kicker"></div>
    <h2 class="tk-title" tabindex="-1">Which sound got through?</h2>
    <p class="tk-summary"></p>
    <p class="tk-info tk-action"></p>
    <div class="tk-chart">
      <div class="tk-keys" aria-hidden="true">
        <span style="color:#baffde">Main</span><span style="color:#ffae85">Backup</span><span>Room</span><span>Override</span>
      </div>
      <div class="tk-pad"><canvas aria-hidden="true"></canvas>
        <input type="range" aria-label="Returned QNX block" step="1" min="0" value="0">
      </div>
    </div>
    <div class="tk-readout"><span class="tk-where"></span><span class="tk-clock"></span><span class="tk-length tk-info"></span></div>
    <div class="tk-row">
      <button class="tk-play">Play</button>
      <button class="tk-slow" aria-pressed="false" aria-label="Quarter speed">¼ speed</button>
      <button class="tk-zero">Start over</button>
    </div>
    <div class="tk-row" role="group" aria-label="Choose a recording">
      <button class="tk-out" aria-pressed="true">QNX output</button>
      <button class="tk-in" aria-pressed="false">Original room</button>
    </div>
    <label class="tk-volume" hidden>Volume<input min="0" max="60" type="range" value="20"></label>
    <div class="tk-label">Jump to a block</div>
    <div class="tk-events tk-row"></div>
    <p class="tk-muted tk-time"></p>
    <p class="tk-muted">Start quietly. The two recordings have different levels. The graph always shows QNX output. The room and output share packet positions. Filters can delay the sound.</p>
    <p class="tk-export" hidden><a download="Earshot-replay.html">Save a standalone replay ↓</a></p>
    <details>
      <summary>Read the log</summary>
      <p class="tk-muted tk-boundary"></p>
      <p class="tk-muted">Each tick records the chosen mix before an independent stereo override. The first block of a change can blend two routes. An open override can restore the original room, including when the monitor is unavailable.</p>
      <p class="tk-muted">Timing runs from one QNX output finish to the next. A repeated tick holds a source block and adds no packet to this replay. Timing gaps stay in the log. Replay plays the returned audio back to back.</p>
      <p class="tk-muted">The latest successful pause or kill is marked at the first output finish at or after the signal, when it falls inside this excerpt. This is a time reference. A route change can have other causes.</p>
      <p class="tk-muted">Each CSV row gives the input sequence, relative guest time, whether QNX held the previous input, the chosen route, stereo override and linear output peak.</p>
      <a class="tk-csv" download="Earshot-decisions.csv">Save decision log ↓</a>
    </details>
    <details><summary>Credits and licences</summary>
      <p class="tk-muted">Simulated stereo scenes use modified LibriSpeech voices and CIPIC spatial filters. Earshot processed the second recording on QNX. Research demonstration only. Never rely on it to hear a warning.</p>
      <pre class="tk-terms"></pre>
    </details>`;
    const ctx=$('pad').querySelector('canvas'), slider=$('pad').querySelector('input');
    const overrides=blocks.filter(b=>b.open).length;
    const totals=names.map((_,k)=>blocks.filter(b=>b.lane===k).length);
    const worst=blocks.reduce((j,b,i)=>b.gap>blocks[j].gap?i:j,0);
    const countLong=info.ticks.filter((a,i,t)=>i&&a[1]-t[i-1][1]>12000000).length;
    const event=info.event;
    const atEvent=event?blocks.findIndex(b=>b.until>=event.ns):-1;
    const runs=blocks.map((b,i)=>!i||b.lane!==blocks[i-1].lane||!!b.open!==!!blocks[i-1].open?i:-1).filter(i=>i>=0);
    text('kicker',labels[info.scene]+'   /   QNX 8.0   /   '+engine);
    text('summary',format(n)+' returned blocks. Main '+format(totals[2])+', backup '+format(totals[1])+
      ', room '+format(totals[0])+'. Stereo override on '+format(overrides)+'.');
    const held=info.ticks.length-n;
    text('time',format(held)+' held '+(held===1?'tick':'ticks')+' · '+countLong+' '+(countLong===1?'gap':'gaps')+' over 12 ms · longest interval '+
      (blocks[worst].gap/1e6).toFixed(3)+' ms.');
    text('boundary','Verified the logged peak of every returned block. Source sequences '+format(f)+' to '+
      format(f+n-1)+'. Each has 96 stereo frames at 16 kHz. Each block plays for 6 ms at normal speed.');
    text('terms',info.notices);
    $('action').hidden=!event;
    if(event){
      const kind=event.kind==='kill'?'Kill':'Pause';
      const end=event.resume_ns?' The worker resumed '+((event.resume_ns-event.ns)/1e9).toFixed(3)+' s later.':'';
      text('action',kind+' signal at +'+(event.ns/1e6).toFixed(1)+' ms on the guest clock.'+end);
    }
    const span=new Array(n);
    for(const [k,start] of runs.entries()){
      const end=runs[k+1]??n, len=end-start;
      const desc='Same route for '+format(len)+' '+(len===1?'block':'blocks')+' · '+format(6*len)+' ms of audio';
      span.fill(desc,start,end);
    }
    const csv=['seq,finish_from_first_ns,held,route,override,peak'];
    for(const [j,[pos,ns,lane,flag,peak]] of info.ticks.entries())
      csv.push([f+pos,ns,Number(j>0&&pos===info.ticks[j-1][0]),names[lane],notes[flag]||'none',peak].join(','));
    const csvLink=URL.createObjectURL(new Blob([csv.join('\n')+'\n'],{type:'text/csv'}));
    $('csv').href=csvLink;
    let screen,at=0,updated=-1,resize;
    const play=new Player((t,playing)=>{
      if(playing&&performance.now()-updated<28)return;
      updated=performance.now();
      draw(Math.min(n-1,Math.floor(t/.006+.000001)),playing);
    },level);
    function makeStrip(){
      const scale=Math.min(devicePixelRatio||1,2);
      const w=ctx.width=Math.max(1,Math.round(ctx.clientWidth*scale));
      const h=ctx.height=Math.round(176*scale);
      screen=document.createElement('canvas');screen.width=w;screen.height=h;
      const g=screen.getContext('2d');
      g.scale(w/n,scale);
      g.fillStyle='#294958';
      for(let j=0;j<4;j++)g.fillRect(0,83+24*j,n,18);
      const stride=Math.max(1,Math.round(n/(w/scale/3)));
      const colors=['#e3d8ff','#ffae85','#baffde'];
      for(let i=0;i<n;i++){
        const b=blocks[i];
        g.fillStyle=colors[b.lane];
        g.fillRect(i,83+24*(2-b.lane),Math.max(n/w,1.05),18);
        if(b.open){g.fillStyle='#f5ed82';g.fillRect(i,155,Math.max(n/w,1.05),18)}
        if(i%stride===0){
          let peak=b.peak;
          for(let j=i+1;j<Math.min(i+stride,n);j++)peak=Math.max(peak,blocks[j].peak);
          const height=Math.max(2,70*Math.sqrt(peak/.502));
          g.fillStyle='#c1d9e4';g.fillRect(i,38-height/2,stride*.7,height);
        }
      }
      if(atEvent>=0){g.fillStyle='#ff9970';g.fillRect(atEvent,0,3*scale*n/w,176)}
    }
    function draw(i,playing){
      at=i;
      if(!screen)makeStrip();
      const g=ctx.getContext('2d');
      g.drawImage(screen,0,0);
      g.fillStyle='white';
      const mark=Math.max(2,Math.round(ctx.height/60));
      g.fillRect(Math.min(ctx.width-mark,Math.floor(i*ctx.width/n)),0,mark,ctx.height);
      const b=blocks[i],word=names[b.lane]+(b.open?' · '+notes[b.open]:'');
      const desc=word+' · '+time(i*.006)+' / '+time(n*.006);
      text('where',desc);
      text('length',span[i]);
      text('clock','Block '+format(f+i)+' · Guest +'+(b.ns/1e6).toFixed(1)+' ms'+
        (b.holds?' · '+b.holds+' held':'')+(b.gap>12000000?' · gap '+(b.gap/1e6).toFixed(1)+' ms':''));
      text('play',playing?'Pause':i?'Resume':'Play');
      slider.value=String(i);
      slider.setAttribute('aria-valuetext',desc+' · '+$('clock').textContent);
    }
    function go(i){
      play.pause();play.seek(i*.006);
      slider.focus({preventScroll:true});
    }
    const jump=(name,list,mark=false)=>{
      if(!list.length)return;
      const btn=document.createElement('button');btn.textContent=name;
      if(mark)btn.className='tk-jump';
      btn.onclick=()=>go(list.find(i=>i>at)??list[0]);
      $('events').append(btn);
    };
    if(event)jump('Signal',[atEvent],true);
    jump('Next change',runs.slice(1));
    for(const k of [1,0]){
      jump(names[k],runs.filter(i=>blocks[i].lane===k&&(!i||blocks[i-1].lane!==k)));
    }
    jump('Override',runs.filter(i=>blocks[i].open&&(!i||!blocks[i-1].open)));
    jump('Longest interval',[worst]);
    slider.max=String(n-1);
    slider.oninput=()=>play.seek(+slider.value*.006);
    $('play').onclick=async()=>{
      if(play.playing)play.pause();
      else try{await play.play()}catch{text('where','Playback stopped. Check audio access and try again.')}
    };
    $('zero').onclick=()=>go(0);
    $('slow').onclick=()=>{
      const slow=play.speed===1;
      play.seek(play.time(),slow ? .25 : 1);
      $('slow').setAttribute('aria-pressed',String(slow));
    };
    const route=i=>{
      play.select(i);
      $('in').setAttribute('aria-pressed',String(i===0));
      $('out').setAttribute('aria-pressed',String(i===1));
    };
    $('out').onclick=()=>route(1);$('in').onclick=()=>route(0);
    const gain=amount=>{play.volume=amount;play.select(play.channel)};
    if(offline){
      $('volume').hidden=false;
      const input=$('volume').querySelector('input');input.oninput=()=>gain(+input.value/100);
    }
    play.set(audio,1);
    resize=new ResizeObserver(()=>{screen=null;draw(at,play.playing)});
    resize.observe(ctx);
    return {gain,clear(){
      resize.disconnect();play.release();URL.revokeObjectURL(csvLink);
      root.replaceChildren();
    }};
  }
  const encode=bytes=>{
    let s='';
    for(let i=0;i<bytes.length;i+=8192)s+=String.fromCharCode(...bytes.subarray(i,i+8192));
    return btoa(s);
  };
  function decode(data){
    const raw=atob(data);
    const bytes=new Uint8Array(raw.length);
    for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
    return bytes;
  }
  async function hash(s){
    const raw=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s));
    return btoa(String.fromCharCode(...new Uint8Array(raw)));
  }
  async function reopen(){
    const root=document.querySelector('main');
    try{
      const body=document.getElementById('record').textContent;
      if(body.length>3400000||await hash(body)!==root.dataset.digest)throw Error();
      const [note,a,b]=body.split('.');
      const info=JSON.parse(new TextDecoder().decode(decode(note)));
      const audio=[a,b].map(s=>new Float32Array(decode(s).buffer));
      const blocks=verify(info,audio);
      const replay=mount(root,Player,info,audio,blocks,.2,true);
      window.addEventListener('pagehide',e=>{if(!e.persisted)replay.clear()});
    }catch{
      root.textContent='The saved audio and its decision log could not be verified. Use the original file in a recent browser.';
    }
  }
  async function standalone(info,buffers){
    // Only base64 and separators enter the document. Untrusted names and
    // licence text are never interpreted as HTML or executable code.
    const note=encode(new TextEncoder().encode(JSON.stringify(info)));
    const body=[note,...buffers.map(a=>encode(new Uint8Array(a.buffer,a.byteOffset,a.byteLength)))].join('.');
    const code=["'use strict';",'const Player='+window.EarshotPlayer+';',decode,hash,verify,mount,reopen,'reopen();'].join('\n');
    if(code.toLowerCase().includes('</script'))throw Error();
    const html=`<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; script-src 'sha256-${await hash(code)}'; style-src 'unsafe-inline'; img-src data:; form-action 'none'">
<title>Earshot · QNX replay</title><link rel="icon" href="data:,">
<style>body{margin:0 auto;width:min(92%,760px);background:#f7f5ee;color:#132834;font:16px/1.5 -apple-system,BlinkMacSystemFont,Arial,sans-serif}header{padding:24px 0 15px}h1{font-size:27px;margin:0;letter-spacing:-1.2px}footer{padding:18px 0 35px;font-size:14px}button,input{touch-action:manipulation}
${style}</style></head>
<body><header><h1>Earshot</h1></header>
<main data-digest="${await hash(body)}">Checking the saved recording…</main>
<footer>Recorded on QNX 8.0 in QEMU. Opens offline. Avoid high volume.</footer>
<script id="record" type="text/plain">${body}</script>
<script>${code}</script></body></html>`;
    return html;
  }
  function display(root,info,buffers,level){
    const blocks=verify(info,buffers);
    // Keep a handle for the word cue in the local UI. The standalone
    // document uses the base player and contains no trial state or IDs.
    let transport;
    class LocalPlayer extends window.EarshotPlayer {
      constructor(...args){ super(...args);transport=this }
    }
    const view=mount(root,LocalPlayer,info,buffers,blocks,level,false);
    const sheet=document.createElement('style');sheet.textContent=style;root.append(sheet);
    const link=root.querySelector('.tk-export a');
    let gone=false,url;
    standalone(info,buffers).then(html=>{
      const target=URL.createObjectURL(new Blob([html],{type:'text/html;charset=utf-8'}));
      if(gone){URL.revokeObjectURL(target);return}
      link.href=url=target;link.parentNode.hidden=false;
    }).catch(()=>{
      if(gone)return;
      link.parentNode.hidden=false;
      link.parentNode.textContent='Could not prepare the standalone file. The CSV is still available below.';
    });
    return {gain:view.gain,async playFrom(block){
      if(gone||!Number.isInteger(block)||block<0||block>=blocks.length)return;
      transport.pause();
      transport.seek(block*.006);
      await transport.play();
    },clear(){
      gone=true;if(url)URL.revokeObjectURL(url);view.clear();
    }};
  }
  return {display,standalone,verify};
})();

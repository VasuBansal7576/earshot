'use strict';
(() => {
  const $=id=>document.getElementById(id);
  const scope=document.querySelector('.scope');
  const {names,frame,rate,cueAt}=EarshotDSP;
  const labels={wail:1,yelp:1,hilo:1,smoke:2,low:2,co:3,horn:4,chime:0,music:0};
  const allowed=Object.keys(labels);
  const titles={1:'Siren',2:'Smoke pattern',3:'CO pattern',4:'Horn'};
  const stamped = b => (b*.006).toFixed(3)+' s';
  const text=(name,s)=>{ if($(name).textContent!==s)$(name).textContent=s };
  const pressed=(name,v)=>$(name).setAttribute('aria-pressed',String(v));
  let version=0, timer, worker, result, file, ear='right', opening=-1, source='routed';
  const player=new EarshotPlayer((t,playing)=>{
    if(!result)return;
    const b=Math.min(result.classes.length-1,Math.floor(t*rate/frame));
    $('scrub').value=b;
    $('scrub').setAttribute('aria-valuetext',stamped(b)+', '+names[result.classes[b]]);
    text('state',names[result.classes[b]]);
    text('pos',stamped(b));
    text('play',playing?'Ⅱ Pause':'▶ Play');
    $('cursor').style.left=100*t/player.duration+'%';
  });
  const reset=()=>{
    clearTimeout(timer);
    version++;
    player.clear();
    result=null;
    opening=-1;
    $('exports').hidden=true;
    $('issue').hidden=true;
    for(const id of ['out','room','trace']){
      if($(id).hasAttribute('href'))URL.revokeObjectURL($(id).href);
      $(id).removeAttribute('href');
    }
    for(const id of ['play','restart','jump','raw','routed','scrub'])$(id).disabled=true;
    text('play','▶ Play');
    text('duration','');
    text('state','');
    text('pos',stamped(0));
    text('prompt-mark','');
    text('status','Preparing…');
    $('cursor').style.left='0';
    scope.setAttribute('aria-busy','true');
    const c=$('signal'); c.getContext('2d').clearRect(0,0,c.width,c.height);
  };
  function error(message) {
    reset();
    text('result','Unable to run the test');
    text('subtitle','Select another sound or retry the test.');
    text('status','No audio loaded');
    $('issue').hidden=false;
    text('issue',message);
    scope.setAttribute('aria-busy','false');
  }
  function draw(){
    if(!result)return;
    const canvas=$('signal'), rect=canvas.getBoundingClientRect();
    const dpr=Math.min(2,devicePixelRatio||1);
    const W=canvas.width=Math.round(rect.width*dpr), H=canvas.height=Math.round(rect.height*dpr);
    if(!W || !H) return;
    const ctx=canvas.getContext('2d'),n=result.classes.length;
    const peak=x=>x.reduce((a,v)=>Math.max(a,Math.abs(v)),.02);
    const scale=.19*H/Math.max(peak(result.room),peak(result.out));
    function plot(a,y,color){
      ctx.fillStyle='#ffffff30';
      ctx.fillRect(0,y,W,1);
      ctx.fillStyle=color;
      const width=Math.max(2,Math.round(2*dpr)),total=a.length/2;
      for(let x=0;x<W;x+=width) {
        let p=0;
        const end=Math.min(total,Math.ceil((x+width)/W*total));
        for(let j=Math.floor(x/W*total);j<end;++j)p=Math.max(p,Math.abs(a[2*j]),Math.abs(a[2*j+1]));
        if(p>0)ctx.fillRect(x,y-p*scale,width-1,Math.max(1,2*p*scale));
      }
    }
    ctx.fillStyle='#ffffff25';
    ctx.fillRect(0,.48*H,W,.04*H);
    for(let i=0;i<n;i++){
      const v=result.classes[i];
      if(v) {
        const color=v===5?'#ff9463':'#baffde';
        ctx.fillStyle=color+'16';ctx.fillRect(W*i/n,.54*H,Math.ceil(W/n),.44*H);
        ctx.fillStyle=color;ctx.fillRect(W*i/n,.48*H,Math.ceil(W/n),.04*H);
      }
    }
    plot(result.room,.247*H,'#e4ecf3');
    plot(result.out,.75*H,'#baffde');
    if(!['music','custom'].includes($('kind').value)) {
      ctx.strokeStyle='#ff9463';
      ctx.lineWidth=dpr;
      ctx.setLineDash([4*dpr,3*dpr]);
      ctx.beginPath();ctx.moveTo(W*150/n,.01*H);ctx.lineTo(W*150/n,.46*H);ctx.stroke();
    }
  }
  new ResizeObserver(draw).observe($('signal'));
  const label = b=>b<0 ? 'none' : stamped(b);
  function describe(kind,classes) {
    const exp=labels[kind], first=classes.findIndex(x=>x>0&&x<5);
    const name=titles[classes[first]];
    opening=classes.findIndex(x=>x>0);
    const title=opening<0 && kind==='horn' && !$('horn').checked ? 'Horn detection is off.' : opening<0 ? (exp ? 'The warning was missed.' : 'The room stayed muted.') :
      exp===0 ? 'A false opening.' :
      first<0 ? 'A tone opened the room.' :
      exp&&exp!==classes[first] ? 'A different pattern was named.' : name+' detected.';
    text('result',title);
    const known=exp!==undefined&&kind!=='music';
    text('prompt-mark',known?'Sound at 0.900 s':'');
    const detail=first<0?'No pattern named.':name+' named at '+label(first)+'.';
    let sentence;
    if(opening<0 && kind==='horn' && !$('horn').checked)sentence='Enable the horn detector to test this sound.';
    else if(opening<0)sentence=exp ? 'No opening at this setting. Try a stronger signal.' :
      kind==='custom'?'No opening in this clip. That doesn’t rule out a warning.':'No opening during this control.';
    else if(known && opening>=150)
      sentence='Room opened '+(opening-150)*6+' ms after the sound began. '+detail;
    else sentence='Room opened at '+label(opening)+'. '+detail;
    text('subtitle',sentence);
    text('duration',classes.length.toLocaleString('en-US')+' × 6 ms');
    $('jump').disabled=opening<0;
    text('status',classes.reduce((n,c)=>n+Number(c!==0),0)+' open blocks · WebAssembly');
  }
  function save(result) {
    $('room').href=EarshotAudio.wav(result.room,true);
    $('out').href=EarshotAudio.wav(result.out,true);
    const rows=['block,start_ms,code,decision,open,reduction_db'];
    result.classes.forEach((code,i)=>rows.push([i,i*6,code,names[code],+!!code,result.reduction[i].toFixed(6)].join(',')));
    $('trace').href=URL.createObjectURL(new Blob([rows.join('\n')+'\n'],{type:'text/csv'}));
    $('exports').hidden=false;
  }
  function complete({data}) {
    if(data.id!==version) return;
    if(data.error){error(data.error);return}
    result=data;
    $('scrub').max=data.classes.length-1;
    describe($('kind').value,data.classes);
    player.set([data.room,data.out],source==='raw'?0:1);
    for(const id of ['play','restart','raw','routed','scrub'])$(id).disabled=false;
    save(data);draw();
    scope.setAttribute('aria-busy','false');
  }
  function update(debounce=0) {
    reset();
    const id=version, kind=$('kind').value, snr=Number($('snr').value);
    const own=kind==='custom';
    if(!own) {
      file=null;
      $('fileinfo').innerHTML='First 20 seconds · 25 MB max.<br> Stays in this tab.';
    }
    $('forget').hidden=!own;
    $('custom').hidden=!own;
    $('drop').classList.remove('over');
    $('settings').hidden=own||kind==='music';
    $('no-cue').hidden=kind!=='music';
    $('hornbox').hidden=!own&&kind!=='horn';
    const horn=!$('hornbox').hidden&&$('horn').checked;
    text('type',own?'Your audio':labels[kind]?'Generated':'Control');
    text('level',(snr>0?'+':'')+snr+' dB');
    pressed('left',ear==='left');pressed('right',ear==='right');
    text('result','Listening…');text('subtitle','Checking every 6 ms block.');
    timer=setTimeout(()=>{
      if(id!==version)return;
      try {
        if(!worker) {
          worker=new Worker('listen/dsp-worker.js');
          worker.onmessage=complete;
          worker.onerror=()=>{worker.terminate();worker=null;error('Open this page from the hosted site or Listen.command.')};
        }
        worker.postMessage({id,kind,snr,ear,room:own ? file : null,settings:{horn}});
      } catch(e){error(e.message)}
    },debounce);
  }
  function select(kind) {
    $('kind').value=kind;
    $('horn').checked=kind==='horn';
    update();
  }
  async function choose(f) {
    if(!f) return;
    reset();
    const ticket=version;
    text('result','Reading audio…'); text('subtitle','Processing in this tab.');
    try {
      const x=await EarshotAudio.decode(f,20);
      if(ticket!==version)return;
      file=x;
      text('fileinfo',f.name+' · '+(file.length/32000).toFixed(2)+' s · local');
      select('custom');
    } catch(e) {if(ticket===version)error(e.message)}
  }
  $('kind').onchange=()=>select($('kind').value);
  $('snr').oninput=()=>update(75);
  $('horn').onchange=()=>update();
  for(const id of ['left','right'])$(id).onclick=()=>{if(ear!==id){ear=id;update()}};
  for(const id of ['raw','routed'])$(id).onclick=()=>{
    source=id;player.select(id==='raw'?0:1);
    pressed('raw',source==='raw'); pressed('routed',source==='routed');
  };
  $('play').onclick=()=>player.playing?player.pause():player.play().catch(e=>error(e.message));
  $('restart').onclick=()=>player.seek(0);
  $('jump').onclick=()=>player.seek(Math.max(0,opening*.006-.24));
  $('scrub').oninput=()=>player.seek(Number($('scrub').value)*.006);
  $('pick').onclick=()=>$('file').click();
  $('file').onchange=()=>{choose($('file').files[0]);$('file').value=''};
  $('forget').onclick=()=>select('smoke');
  const drop=$('drop');
  drop.ondragover=e=>{e.preventDefault();drop.classList.add('over')};
  drop.ondragleave=()=>drop.classList.remove('over');
  drop.ondrop=e=>{e.preventDefault();drop.classList.remove('over');choose(e.dataTransfer.files[0])};
  for(const b of document.querySelectorAll('[data-scene]'))b.onclick=()=>{
    ear='right';$('snr').value=b.dataset.db;select(b.dataset.scene);
    $('kind').focus({preventScroll:true});
    document.querySelector('.test').scrollIntoView({block:'start'});
  };
  const requested=new URLSearchParams(location.search).get('sound');
  select(allowed.includes(requested)?requested:'smoke');
  addEventListener('pagehide',e=>{
    if(e.persisted){player.pause();return}
    reset();worker?.terminate();player.release();
  });
})();

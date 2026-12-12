'use strict';
(()=>{
  const $=id=>document.getElementById(id);
  const colors=['#d5c19e','#baffde','#75abff'],lanes=['Room','Backup','Main'];
  const labels={kill:'Stop worker',hang:'Pause worker',cpu_storm:'CPU load',inject_siren:'Siren',loud_attack:'Gain spike',
    late:'All late intervals',slow:'Trigger over 12 ms',work:'Trigger at most 12 ms',unknown:'Missing trigger stamp',held:'Held input'};
  const fmt=n=>n.toLocaleString('en-US');
  function canvas(id){
    const c=$(id),w=c.clientWidth,h=c.clientHeight,ratio=Math.min(2,devicePixelRatio||1);
    c.width=Math.round(w*ratio);c.height=Math.round(h*ratio);
    const g=c.getContext('2d');g.scale(ratio,ratio);return {g,w,h};
  }
  async function main(){
    const {runs,primary}=window.measurements;
    const params=new URLSearchParams(location.search),requested=params.get('run');
    const chosen=Object.hasOwn(runs,requested)?requested:primary;
    const info=runs[chosen];
    for(const [key,r] of Object.entries(runs).reverse()){
      const a=document.createElement('a');
      a.href='faults.html?run='+key;a.id='run-'+key;a.textContent=r.label;
      if(key===chosen)a.setAttribute('aria-current','page');
      $('recordings').append(a);
    }
    const folder='listen/'+(info.trace?info.trace+'/':'');
    const links={'faults.csv':'Measured windows','attempts.jsonl':'All requests','endurance.json':'Counts and hashes'};
    const measured=!!info.host_delivery;
    if(measured)Object.assign(links,{'signals.jsonl':'Guest signals','timing.json':'Lane timing','late.json':'All late intervals','playout.json':'Monitor test'});
    for(const [path,label] of Object.entries(links)){
      const a=document.createElement('a');a.className='more';
      a.href='../'+info.folder+'/'+path;a.textContent=label+' ↓';$('downloads').append(a);
    }
    $('windows').textContent=measured?
      'Each window starts just before a guest signal confirmed by its serial number. A pause includes the recorded hold and 250 ms after the resume. Other windows extend 500 ms after the signal. Both boundary intervals are counted.':
      'In these earlier runs, kill windows begin just before the guest signal. Other windows use a status sample before the request. Pauses include the requested hold and up to 250 ms of recovery.';
    const [r,file]=await Promise.all([fetch(folder+'events.json'),fetch(folder+'ticks.u32')]);
    if(!r.ok||!file.ok)throw Error('Missing recording');
    const data=await r.json(),buf=await file.arrayBuffer();
    if(buf.byteLength!==data.ticks*4||info.trace_rows!==data.ticks)throw Error('Incomplete recording');
    if(!globalThis.crypto?.subtle)throw Error('Use HTTPS or localhost for recording checks');
    const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',buf));
    if(Array.from(hash,v=>v.toString(16).padStart(2,'0')).join('')!==data.sha256)throw Error('Recording hash mismatch');
    const ticks=new Uint32Array(buf),n=ticks.length,seq=new Int32Array(n);
    const ms=i=>(ticks[i]&0xfffffff)/1000,lane=i=>(ticks[i]>>>28)&3,held=i=>ticks[i]>>>31;
    const stamps=new Map((data.late||[]).map(x=>[x.tick,x]));
    const late=i=>ms(i)>12||stamps.has(i);
    const groups={};
    const point=(k,i)=>{(groups[k]??=[]).push([i+1,k,Math.max(0,i-69),Math.min(n,i+70),0,i])};
    for(const ev of data.events)(groups[ev[1]]??=[]).push(ev);
    let s=-1,count=0;
    for(let i=0;i<n;i++){
      if(held(i))point('held',i);
      else s++;
      seq[i]=s;
      if(late(i)){
        count++;point('late',i);
        if(measured){
          const x=stamps.get(i);
          if(!x||Math.abs(x.interval_ms-ms(i))>.000501||x.seq!==s||x.interval_ms<=12)throw Error('Mismatched late tick');
          point(x.trigger_interval_ms===null?'unknown':x.trigger_interval_ms>12?'slow':'work',i);
        }
      }
    }
    if(s+1!==data.blocks||info.blocks!==data.blocks)throw Error('Source count mismatch');
    if(measured&&(count!==info.intervals_over_12ms||stamps.size!==count))throw Error('Incomplete timing results');
    const kind=$('kind'),events=$('event'),slider=$('cursor'),range=$('range');
    $('headline').textContent=fmt(data.blocks)+' source blocks. '+fmt(n-data.blocks)+' extra ticks with the input held. '+
      fmt(info.intervals_over_12ms)+' intervals exceeded 12 ms. The longest interval between outputs was '+
      ms(data.slowest).toFixed(3)+' ms. The target was 6 ms.';
    $('host').textContent=measured?
      info.host_conditions+' QEMU wake-up spin was set to '+info.wfi_spin_us+' μs. Of the late intervals, '+
      (groups.slow?.length||0)+' followed a trigger interval over 12 ms, '+(groups.work?.length||0)+
      ' followed shorter intervals and '+(groups.unknown?.length||0)+' lack a paired trigger stamp.':
      'Earlier build. Individual trigger stamps are unavailable. The chart uses the recorded microsecond precision.';
    range.max=n-1;
    kind.add(new Option('Entire run','all'));
    for(const key of Object.keys(labels)){
      if(groups[key])kind.add(new Option(labels[key]+' ('+fmt(groups[key].length)+')',key));
    }
    let a,b,index,peak,overview,copyTimer;
    function overviewDraw(){
      const {w,h,g}=canvas('global');
      overview=[];
      for(let x=0;x<w;x++){
        const l=Math.floor(x*n/w),r=Math.floor((x+1)*n/w);
        let at=l;
        for(let j=l+1;j<r;j++)if(ms(j)>ms(at))at=j;
        overview.push(at);
        const y=h*Math.sqrt(ms(at)/ms(data.slowest));
        g.fillStyle=late(at)?'#ff9463':'#7997a0';g.fillRect(x,h-y,1,y);
      }
    }
    function plot(){
      const {w,h,g}=canvas('scope'),d=w/(b-a),height=h-56,top=Math.max(15,ms(peak)*1.04);
      g.font='12px monospace';g.fillStyle='#dce9ed';
      g.fillText('Peak '+ms(peak).toFixed(3)+' ms',0,13);
      const y=v=>height+24-height*v/top;
      g.fillStyle='#70909b';g.fillRect(0,y(6),w,1);
      for(let i=a;i<b;i++){
        const x=(i-a)*d,v=ms(i);
        g.fillStyle=colors[lane(i)];g.fillRect(x,h-22,Math.max(1,d),8);
        if(held(i)){g.fillStyle='#fcf7ed';g.fillRect(x,h-10,Math.max(1,d),5)}
        if(!late(i)){g.fillStyle=colors[lane(i)];g.fillRect(x,y(v),Math.max(1,d-.6),v*height/top)}
      }
      for(let i=a;i<b;i++)if(late(i)){
        g.fillStyle='#ff9463';g.fillRect((i-a)*d,y(ms(i)),Math.max(1,d-.6),ms(i)*height/top);
      }
      g.fillStyle='#fff';g.fillRect((index-a+.5)*d-1,20,2,h-20);
      const duration=stamps.has(index)?stamps.get(index).interval_ms.toFixed(6):ms(index).toFixed(3);
      $('readout').textContent='Tick '+fmt(index+1)+' · source '+fmt(seq[index])+' · '+lanes[lane(index)]+' · '+
        (index?duration+' ms':'first tick')+(held(index)?' · input held':'')+((ticks[index]>>>30)&1?' · alarm flag':'');
      const x=stamps.get(index);
      const active=data.events.filter(([,k,start,end])=>index>start&&index<end)
        .map(([i,k])=>labels[k]+' request '+i).join(' · ');
      $('attribution').textContent=(x?
        (x.trigger_interval_ms===null?'The releasing tick could not be paired. ':
          'The releasing ticks were '+x.trigger_interval_ms.toFixed(3)+' ms apart. From trigger to finish took '+
          x.trigger_to_finish_us.toFixed(1)+' μs. ')+'The output process spent '+x.work_us.toFixed(1)+' μs on this block. ':
        (late(index)?'Late interval. ':''))+(active||'Outside the recorded fault windows.');
      range.value=index;slider.value=index;
      slider.setAttribute('aria-valuetext',$('readout').textContent);
    }
    function focus(l,r,selected,description){
      a=Math.max(0,l);b=Math.min(n,r);peak=a;let missed=0;
      for(let i=a;i<b;i++){if(ms(i)>ms(peak))peak=i;if(i>a&&late(i))missed++}
      slider.min=a;slider.max=b-1;index=selected??peak;
      $('summary').textContent=description+' · '+fmt(b-a)+' ticks · '+missed+' intervals over 12 ms';
      plot();
    }
    function jump(i){
      kind.value='all';events.replaceChildren(new Option('Free selection',''));events.disabled=true;
      focus(i-69,i+70,i,'Near tick '+fmt(i+1));
    }
    function event(){
      const [id,key,l,r,hold,at]=groups[kind.value][Number(events.value)];
      focus(l,r,at,labels[key]+(at===undefined?' · request '+id:' · tick '+fmt(id))+(hold?' · '+hold+' ms requested':''));
    }
    kind.onchange=()=>{
      if(kind.value==='all'){jump(index);return}
      events.disabled=false;events.replaceChildren();
      const options=groups[kind.value].map(([id,,,,,at],i)=>new Option((at===undefined?'Request ':'Tick ')+fmt(id),i));
      events.append(...options);
      event();
    };
    events.onchange=event;
    slider.oninput=()=>{index=+slider.value;plot()};
    range.oninput=()=>jump(+range.value);
    $('longest').onclick=()=>jump(data.slowest);
    $('scope').onclick=e=>{index=Math.max(a,Math.min(b-1,a+Math.floor(e.offsetX*(b-a)/$('scope').clientWidth)));plot()};
    $('global').onclick=e=>jump(overview[Math.min(overview.length-1,Math.max(0,Math.floor(e.offsetX)))]);
    $('copy').onclick=async()=>{
      const u=new URL(location.href);u.searchParams.set('run',chosen);u.searchParams.set('tick',index+1);
      try{await navigator.clipboard.writeText(u.href);$('copy').textContent='Link copied'}
      catch{history.replaceState(null,'',u);$('copy').textContent='Link in address bar'}
      clearTimeout(copyTimer);copyTimer=setTimeout(()=>$('copy').textContent='Copy link to this tick',2500);
    };
    const at=Number(params.get('tick'));
    $('panel').disabled=false;
    overviewDraw();jump(Number.isInteger(at)&&at>0&&at<=n?at-1:data.slowest);
    if(measured)window.earshotStall(chosen,info,source=>{
      const i=seq.indexOf(source);
      if(i<0)return;
      jump(i);slider.focus({preventScroll:true});
      slider.scrollIntoView({block:'center'});
    }).catch(()=>{
      $('stall').hidden=false;
      $('stall').textContent='The listening excerpt could not be verified. The guest trace above remains available.';
    });
    let frame;
    window.addEventListener('resize',()=>{
      cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>{overviewDraw();plot()});
    });
  }
  main().catch(e=>{$('headline').textContent=e.message+'. Open this page through Live.command or the hosted site.'});
})();

'use strict';
(()=>{
  const $=id=>document.getElementById(id),data=window.measurements.fitting;
  if(!data){$('fitting').hidden=true;return}
  const profile=$('fit-profile'),band=$('fit-band'),ear=$('fit-ear'),level=$('fit-input'),plot=$('fit-plot');
  const inputs=data.input_rms_dbfs;
  data.bands.forEach((f,i)=>band.add(new Option(f<1000?f+' Hz':(f/1000)+' kHz',String(i))));
  band.value='2';
  const fmt=(x,d=1)=>x.toFixed(d).replace('-','−');
  const line=(x,y,a,b,color,extras='')=>'<line x1="'+x+'" y1="'+y+'" x2="'+a+'" y2="'+b+'" stroke="'+color+'" '+extras+'/>';
  const label=(x,y,t,anchor='middle')=>'<text x="'+x+'" y="'+y+'" font-size="12" fill="#d8e1e5" text-anchor="'+anchor+'">'+t+'</text>';
  const mint='#baffde',orange='#ff9463';
  let left,right;
  function draw(){
    const p=data.profiles[profile.value],i=+band.value,e=+ear.value,k=+level.value;
    const at=key=>p.measured[key][i].map(v=>v[e]);
    const standard=at('default'),reference=at('reference'),target=at('clarity');
    const width=Math.max(200,plot.clientWidth),height=Math.min(325,Math.max(232,width*.47));
    left=36;right=width-17;
    const bottom=height-30,top=12;
    const x=j=>left+j*(right-left)/(inputs.length-1);
    const y=v=>bottom-((v+90)/100)*(bottom-top);
    const path=(curve,color)=>'<polyline fill="none" stroke="'+color+'" stroke-width="2.5" stroke-linejoin="round" points="'+
      curve.map((v,j)=>x(j)+','+y(v)).join(' ')+'"/>';
    const point=(j,v,kind,color)=>{
      const r=k===j?5.5:3;
      const mark=kind?'<rect width="'+(2*r)+'" height="'+(2*r)+'" x="'+(-r)+'" y="'+(-r)+'" transform="rotate(45)"/>':'<circle r="'+r+'"/>';
      return '<g transform="translate('+x(j)+' '+y(v)+')" fill="'+color+'" stroke="#132834" stroke-width="1.3">'+mark+'</g>';
    };
    plot.setAttribute('viewBox','0 0 '+width+' '+height);
    const description='For '+fmt(inputs[k])+' dBFS input, the everyday mode produced '+fmt(standard[k])+
      ' dBFS and the reference mode produced '+fmt(reference[k])+' dBFS before limiting.';
    const graph=['<title id="fit-description">'+description+'</title>'];
    for(let d=-80;d<=0;d+=20){
      graph.push(label(left-8,y(d)+4,fmt(d,0),'end'),line(left,y(d),right,y(d),'#41515e'));
    }
    inputs.forEach((v,j)=>{if(width>430||j%2===0)graph.push(label(x(j),bottom+19,fmt(v,0)))});
    graph.push(line(left,y(inputs[0]),right,y(inputs.at(-1)),'#a9bac4','stroke-width="1.5" stroke-dasharray="5 5"'),
      line(x(k),top,x(k),bottom,'#fff','stroke-opacity=".67"'),path(standard,mint),path(reference,orange));
    inputs.forEach((_,j)=>graph.push(point(j,reference[j],true,orange),point(j,standard[j],false,mint)));
    plot.innerHTML=graph.join('');
    $('fit-readout').innerHTML=['Input','Everyday','Reference'].map((name,j)=>
      '<span>'+name+'<b>'+fmt([inputs,standard,reference][j][k])+'</b></span>').join('');
    level.setAttribute('aria-valuetext',description);
    $('fit-table').innerHTML=inputs.map((v,j)=>'<tr'+(j===k?' class="picked"':'')+'>'+
      [v,standard[j],reference[j],target[j]].map(t=>'<td>'+fmt(t,2)+'</td>').join('')+'</tr>').join('');
    const gain=j=>standard[j]-inputs[j],lo=gain(0),hi=gain(inputs.length-1);
    const plus=v=>(v>0?'+':'')+fmt(v)+' dB';
    const worst=Math.max(...Object.values(data.profiles).flatMap(v=>v.by_band_worst_db));
    $('fit-explanation').textContent='At '+data.bands[i]+' Hz, everyday gain goes from '+plus(lo)+' for the quietest tone to '+plus(hi)+
      ' for the loudest. The reference mode matched PyClarity within '+(worst<.001?'0.001':worst.toFixed(3))+
      ' dB at all 324 measured points. The listening study used the everyday mode.';
  }
  function pick(event){
    const px=event.clientX-plot.getBoundingClientRect().left;
    const k=Math.max(0,Math.min(inputs.length-1,Math.round((px-left)*(inputs.length-1)/(right-left))));
    if(+level.value!==k){level.value=String(k);draw()}
  }
  plot.addEventListener('pointerdown',event=>{plot.setPointerCapture(event.pointerId);pick(event)});
  plot.addEventListener('pointermove',event=>{if(plot.hasPointerCapture(event.pointerId))pick(event)});
  for(const control of [profile,band,ear,level])control.addEventListener('input',draw);
  let last=0;
  new ResizeObserver(([entry])=>{
    const w=Math.round(entry.contentRect.width);
    if(w!==last){last=w;draw()}
  }).observe(plot);
  draw();
})();

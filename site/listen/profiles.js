(()=>{
 const rows=window.profilePairs,buttons=[...document.querySelectorAll('[data-aid]')];
 const labels={cafe:'Café',home_alone:'Home alone',kitchen:'Kitchen',park:'Park',street:'Street',talk_with_friend:'With a friend'};
 const signed=x=>(x>0?'+':'')+x.toFixed(3);
 let current='moderate',selected;
 const note=document.getElementById('paired-result'),plot=document.getElementById('paired');
 function describe(){
   const set=rows.filter(r=>r.profile===current);
   const n=set.filter(r=>r.delta>0).length;
   const diff=set.reduce((s,r)=>s+r.delta,0)/set.length;
   const text=buttons.map(b=>b.textContent+' '+signed(rows.find(r=>r.profile===b.dataset.aid&&r.scene===selected)?.delta||0));
   note.textContent=selected?labels[selected]+' · '+text.join('   /   '):'Mean change '+signed(diff)+' · Improved in '+n+' of 6 recordings.';
   for(const row of plot.children)row.setAttribute('aria-pressed',String(selected===row.dataset.scene));
 }
 function render(profile){
   current=profile;
   for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.aid===profile));
   plot.replaceChildren();
   for(const r of rows.filter(r=>r.profile===profile)){
     const b=document.createElement('button');
     const pct=n=>100*n+'%';
     b.dataset.scene=r.scene;
     b.setAttribute('aria-label',labels[r.scene]+', original '+r.unaided.toFixed(3)+', Earshot '+r.earshot.toFixed(3)+'. Compare profiles.');
     b.style.setProperty('--a',pct(r.unaided));b.style.setProperty('--b',pct(r.earshot));
     b.style.setProperty('--tone',r.delta>0?'var(--blue)':'#ad3916');
     b.innerHTML='<span>'+labels[r.scene]+'</span><span class="rail"><i></i></span><span>'+r.unaided.toFixed(3)+' → '+r.earshot.toFixed(3)+'</span>';
     b.onclick=()=>{selected=selected===r.scene?undefined:r.scene;describe()};
     plot.append(b);
   }
   describe();
 }
 for(const b of buttons)b.onclick=()=>{selected=undefined;render(b.dataset.aid)};
 const lower=rows.filter(r=>r.delta<0).sort((a,b)=>a.delta-b.delta);
 const more=rows.filter(r=>r.delta>0).length;
 const ears={mild:'mild',moderate:'moderate',sloping_hf:'high-frequency loss'};
 document.getElementById('profile-note').textContent=more+' of '+rows.length+' combinations improved. '+
   (lower.length?'The largest drop was in '+labels[lower[0].scene]+' with the '+ears[lower[0].profile]+' profile. ':'')+
   'Select a room to compare profiles.';
 render(current);
})();

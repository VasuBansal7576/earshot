/* Make a local HTML download. No recording, file name or gain is part of
 * the template request. A new mix or recording invalidates the old link. */
'use strict';
(()=>{
  const prepare=$('make-project'),link=$('take-project'),status=$('project-status');
  let edition=0,template;
  function reset(){
    ++edition;
    if(link.hasAttribute('href'))URL.revokeObjectURL(link.href);
    link.removeAttribute('href');
    link.hidden=true;
    status.textContent='';
    prepare.disabled=!channels||!recordingMeta;
  }
  async function readShell(){
    if(template)return template;
    const res=await fetch('listen/remix-template.json',{credentials:'omit',referrerPolicy:'no-referrer'});
    if(!res.ok)throw Error('Could not load the offline player. Try again.');
    const bytes=await res.arrayBuffer();
    if(await EarshotRemix.sha(bytes)!==window.remixFingerprint)
      throw Error('The offline player has changed. Refresh Studio before saving.');
    const parts=JSON.parse(new TextDecoder().decode(bytes)).split('@@REMIX_DATA@@');
    if(parts.length!==2)throw Error('Invalid player template.');
    template=parts;
    return parts;
  }
  prepare.onclick=async()=>{
    if(!channels||!recordingMeta)return;
    reset();
    const id=edition;
    const meta={n,offset:Math.max(0,Math.min(n-1,Math.floor(now()*16000))),
      profile:+$('profile').value,levels:levels.slice(),solo,...recordingMeta};
    prepare.disabled=true;
    status.textContent='Preparing the editable recording…';
    let data;
    try{
      const [a,b]=await readShell();
      if(id!==edition)return;
      data=new Float32Array(n*22);
      for(let i=0;i<n;i++){
        data[i]=original[2*i];
        data[i+n]=original[2*i+1];
      }
      for(let c=0;c<20;c++)data.set(channels[c][0],n*(c+2));
      const packet=await EarshotRemix.encode(meta,data);
      if(id!==edition)return;
      const file=new Blob([a,packet,b],{type:'text/html;charset=utf-8'});
      link.href=URL.createObjectURL(file);
      link.hidden=false;
      status.textContent=(file.size/1e6).toFixed(1)+' MB · Starts at '+(meta.offset/16000).toFixed(2)+' s.';
      if(document.activeElement===prepare||document.activeElement===document.body)link.focus({preventScroll:true});
    }catch(e){
      if(id===edition)status.textContent=e.message;
    }finally{
      data?.fill(0);
      if(id===edition)prepare.disabled=false;
    }
  };
  window.addEventListener('studio-source',reset);
  window.addEventListener('studio-ready',reset);
  window.addEventListener('mixchange',reset);
  window.addEventListener('pagehide',reset);
  $('profile').addEventListener('change',reset);
  $('seeker').addEventListener('input',reset);
  $('save-project').addEventListener('toggle',()=>{if(!$('save-project').open)reset()});
  reset();
})();

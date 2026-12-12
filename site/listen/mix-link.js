/* 21 integer dB values (20 classes and the residual) plus a hearing profile.
 * Carries neither the recording nor identifying information. */
'use strict';
window.EarshotMix = (() => {
  const encode=mix=>mix.profile+mix.levels.map(x=>(x+60).toString(36).padStart(2,'0')).join('');
  const decode=text=>{
    if(typeof text!=='string'|| !/^[0-3][a-z0-9]{42}$/.test(text))return null;
    const profile=Number(text[0]);
    const data=text.slice(1).match(/../g).map(v=>parseInt(v,36)-60);
    return data.every(v=>v>=-60&&v<=12)?{levels:data,profile}:null;
  };
  return {encode,decode};
})();

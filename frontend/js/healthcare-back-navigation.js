/* Clear, safe back navigation helper. Does not alter app routing or API calls. */
(()=>{
  if(document.getElementById('hc-back-navigation')) return;
  const isFabric=!!document.querySelector('.shell') && !!document.querySelector('.shell nav');
  const bar=document.createElement('div');bar.id='hc-back-navigation';
  Object.assign(bar.style,{position:'sticky',top:'0',zIndex:'25',display:'flex',justifyContent:'flex-end',padding:'8px 0',pointerEvents:'none'});
  const btn=document.createElement('button');btn.type='button';btn.textContent=isFabric?'← Back to Overview':'← Back';btn.setAttribute('aria-label',btn.textContent);
  Object.assign(btn.style,{pointerEvents:'auto',border:'1px solid var(--ui-line,#cbd5e1)',borderRadius:'10px',padding:'8px 13px',fontWeight:'650',cursor:'pointer',background:'var(--ui-panel,#fff)',color:'var(--ui-text,#172033)'});
  btn.addEventListener('click',()=>{
    if(isFabric){location.hash='#overview';const top=document.querySelector('.shell main');if(top)top.scrollIntoView({behavior:'smooth',block:'start'});return;}
    const sameOrigin=(()=>{try{return document.referrer && new URL(document.referrer).origin===location.origin;}catch(_){return false;}})();
    if(sameOrigin && history.length>1){history.back();return;}
    location.href=new URL('welcome.html',location.href).href;
  });
  bar.appendChild(btn);
  const main=document.querySelector('.shell main')||document.querySelector('main');
  if(main)main.prepend(bar);
})();

(function(){
  const names=["--bg","--card","--ink","--mute","--line","--accent","--danger","--ok"];
  function lum(c){const m=c.match(/\d+/g).map(Number);const f=v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)};return .2126*f(m[0])+.7152*f(m[1])+.0722*f(m[2])}
  function ratio(a,b){const x=lum(a),y=lum(b);return ((Math.max(x,y)+.05)/(Math.min(x,y)+.05))}
  function draw(){
    const cs=getComputedStyle(document.documentElement), box=document.getElementById("sw"); box.innerHTML="";
    const tmp=document.createElement("span"); document.body.appendChild(tmp);
    const rgb=n=>{tmp.style.color="var("+n+")";return getComputedStyle(tmp).color};
    names.forEach(n=>{box.insertAdjacentHTML("beforeend",`<div class="sw"><i style="background:var(${n})"></i><span>${n}<br>${cs.getPropertyValue(n).trim()}</span></div>`)});
    const pairs=[["--ink","--card","text on card"],["--mute","--card","hint text on card"],["--accent","--card","accent on card"],["--danger","--card","danger on card"]];
    document.getElementById("contrast").textContent="Contrast: "+pairs.map(p=>p[2]+" "+ratio(rgb(p[0]),rgb(p[1])).toFixed(1)+":1").join(" · ")+" (AA needs 4.5:1)";
    tmp.remove();
  }
  window.addEventListener("DOMContentLoaded",()=>{draw();document.getElementById("theme-toggle").addEventListener("click",()=>setTimeout(draw,50));document.getElementById("palette-select").addEventListener("change",()=>setTimeout(draw,50));});
})();

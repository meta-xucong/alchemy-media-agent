// 摄影机光圈 · 暗色 · AISELF
// 仅依赖本目录中的脚本与素材。页面卸载时调用 destroy()。
;(()=>{
'use strict'
const f={"id":"filmclass","title":"摄影机光圈","kind":"optic","origin":"campus","hint":"移动指针查看光源细节，点按重新触发光圈与光流。"}, options=window.FX_SETTINGS, theme=options.theme
const art=k=>options.media[k], siteView=false, solo=true, showroom=false, autoplay=false
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;'), pad=i=>String(i).padStart(2,'0'), many=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const icons={"logo":"M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5","campus":"m2 9 10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7","star":"M11 3c.6 5.6 2.4 8 8 9-5.6.8-7.5 3.1-8 9-.8-5.9-2.5-8.2-8-9 5.5-1 7.2-3.4 8-9Z M19 2v5m-2.5-2.5h5","port":"M2 19q2 2 5 0 2 2 5 0 2 2 5 0 2 2 5 0M5 16 2 11l10-3 10 3-3 5M6 9V5h12v4M12 8v8M10 5V2h4v3","sun":"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19","moon":"M21 14A9 9 0 0 1 10 3 9.1 9.1 0 1 0 21 14Z","pause":"M8 5v14m8-14v14","play":"M6 4l13 8-13 8z","full":"M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6","exit":"M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6","edit":"M14 5l5 5m-16 11 1-6L16 3q1.5-1.5 3 0l2 2q1.5 1.5 0 3L9 20z","prev":"M21 12H3m7-7-7 7 7 7","next":"M3 12h18M14 5l7 7-7 7","menu":"M8 6h13M8 12h13M8 18h13M3 6h.3M3 12h.3M3 18h.3","close":"m5 5 14 14M5 19 19 5","add":"M5 12h14M12 5v14","minus":"M5 12h14","home":"M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16","save":"M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5","load":"M12 15V3m-5 5 5-5 5 5M3 15v5h18v-5","copy":"M8 8h13v13H8zM16 5V3H3v13h2","check":"m4 12 6 6L21 6","zoom":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6m-11-14v6m-3-3h6","reset":"M4 10a8 8 0 1 1 2 8M4 4v6h6","eye":"M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0","down":"m5 9 7 7 7-7","magic":"m4 20 12-12 2 2L6 22ZM12 4V1M3 12h3M5 4l2 2m11 10 2 2M20 1v5m-2.5-2.5h5","pointer":"m4 3 6 18 3-8 8-3Z M14 14l6 6","book":"M12 6Q8 3 2 5V19Q8 17 12 20Q16 17 22 19V5Q16 3 12 6V20","codeBox":"M7 6 1 12l6 6m10-12 6 6-6 6M14 3l-4 18"}, icon=(key,cls='')=>`<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${key==='pause'?3:1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key]}"/></svg>`
document.documentElement.dataset.theme=theme

function opticArt(f,tone){return (tone==='light'?'day-':'fx-')+f.id}

function daylightOptics(g,view,id,t,at){
 const {w,h,xy}=view,U=w/1050,T=Math.PI*2,{cos,sin}=Math
 const anchors={filmclass:[.811,.487],usb:[.59,.64],oceanlab:[.89,.282],umbrella:[.358,.19],mill:[.655,.718],port:[.426,.786],relay:[.67,.672],carlab:[.373,.624]}
 const [x,y]=xy(...anchors[id])
 g.save();g.lineCap='round';g.lineJoin='round'
 function star(X,Y,r,col='#ff971a',intensity=1){
  g.save();g.globalAlpha=Math.max(0,intensity)
  const bloom=g.createRadialGradient(X,Y,0,X,Y,Math.max(.01,4*r))
  bloom.addColorStop(0,'#fff');bloom.addColorStop(.24,col+'a8');bloom.addColorStop(1,col+'00')
  g.fillStyle=bloom;g.fillRect(X-4*r,Y-4*r,8*r,8*r)
  g.beginPath();g.moveTo(X-r*2,Y);g.quadraticCurveTo(X,Y,X,Y-2.6*r);g.quadraticCurveTo(X,Y,X+r*2,Y);g.quadraticCurveTo(X,Y,X,Y+2.6*r);g.quadraticCurveTo(X,Y,X-r*2,Y);g.fillStyle='#fff';g.fill();g.restore()
 }
 function track(fn,col,phase,a=1,b=.9){
  const draw=(s,e,n,c,thickness)=>{
   g.strokeStyle=c;g.lineWidth=thickness*U;g.beginPath()
   for(let i=0;i<=n;i++)g.lineTo(...fn(s+(e-s)*i/n))
   g.stroke()
  }
  draw(0,1,80,col+'89',1.65*a)
  draw(Math.max(0,phase-.15),phase,15,col,3.8*a)
  draw(Math.max(0,phase-.12),phase,15,'#fffeeb',1.85*a)
  star(...fn(phase),5.2*U*a,col,b)
 }
 function fan(angle,spread,d){
  const grad=g.createLinearGradient(x,y,x+d*cos(angle),y+d*sin(angle))
  grad.addColorStop(0,'#fffef6');grad.addColorStop(.18,'#ffdd77e0');grad.addColorStop(1,'#ffc03408')
  g.beginPath();g.moveTo(x,y);for(const v of [angle-spread,angle+spread])g.lineTo(x+d*cos(v),y+d*sin(v))
  g.closePath();g.fillStyle=grad;g.fill();star(x,y,8*U)
 }
 if(id==='filmclass'){
  fan(Math.PI+.08*sin(1.19*t),.155,w*.46)
  for(let k=0;k<3;k++)track(q=>[x+w*(.023+k*.009)*cos(q*T),y+w*(.034+.011*k)*sin(q*T)],k===1?'#087bb4':'#e99512',(t*.22+.33*k)%1,.79)
 }else if(id==='usb'){
  for(let k=0;k<5;k++){
   const l=k*.024,pts=[[.58-l,.66-l],[.49-l,.74-l],[.32-l,.74-l],[.24-l,.66-l],[.13,.66-l],[.01,.8-l]]
   const line=q=>{const v=Math.min(4.99999,q*5),i=Math.floor(v),f=v-i;return xy(...pts[i].map((p,j)=>p+(pts[i+1][j]-p)*f))}
   track(line,k%2?'#2185dc':'#089d98',(t*.34+k*.19)%1)
  }
  star(x,y,U*10)
 }else if(id==='oceanlab'){
  fan(Math.PI-.055+.17*cos(t*.85),.091,w*.63)
  for(let k=0;k<6;k++)track(q=>xy(.48+.41*q,.4+.013*k+.004*cos(t*2+q*15+k)),k%2?'#ffae1f':'#27a9ce',(t*.22+k*.27)%1,.48,.62)
 }else if(id==='umbrella'){
  for(let k=0;k<76;k++){
   const f=(t*(.42+.23*(k%4))+k*.377)%1
   const X=(.06+.51*((k*.607)%1)),Y=(.86-Math.max(0,.67-3.54*Math.abs(.365-X)))*f
   g.strokeStyle='#197cc88e';g.lineWidth=1.4*U;g.beginPath();g.moveTo(...xy(X,Y));g.lineTo(...xy(X-.009,Y+.045));g.stroke()
   if(f>.884)star(...xy(X,Y+.034),2.3*U,'#108def',.7)
  }
  track(q=>xy(.35+.17*cos(q*T),.805+.036*sin(q*T)),'#128cc2',t*.28%1,.94)
 }else if(id==='mill'||id==='relay'){
  const X=at?.x??x,Y=at?.y??y
  g.shadowBlur=4*U;g.shadowColor='#ff9f12'
  for(let j=0;j<67;j++){
   const q=(t*(.85+(j%9)*.042)+j*.517)%1,a=2.68+sin(j*6.9)*1.65,d=w*(.032+.128*(.5+.5*cos(j*12.43)))
   g.globalAlpha=1-q;g.strokeStyle=j%3?'#ff7805':'#fffbd6';g.lineWidth=(1+j%3*.67)*U
   const p=v=>[X+v*d*cos(a),Y+v*d*(sin(a)+v*.99)]
   g.beginPath();g.moveTo(...p(Math.max(0,q-.17)));g.lineTo(...p(q));g.stroke()
  }
  g.globalAlpha=1;star(X,Y,10*U*(1+.14*sin(t*13)))
 }else{
  const isPort=id==='port'
  fan(2.8,.1,w*.27)
  for(let k=0;k<5;k++)track(q=>xy((isPort?.42:.36)+q*.63,(isPort?.77:.66)+.026*k-q*.116+.09*sin(q*3.4)),k%2?'#10a0d7':'#f69814',(k*.178+t*.33)%1,.72)
 }
 if(at&&t<.91){
  const p=t/.91
  g.globalAlpha=1-p;g.strokeStyle='#158ad8';g.lineWidth=2*U
  g.beginPath();g.arc(at.x,at.y,w*p*.21,0,T);g.stroke()
 }
 g.restore()
}

function engine(host,id,stopped=false){
 const q=s=>host.querySelector(s),releases=[],signal=new AbortController()
 let dead=false,held=stopped,animate=null,rewind=null,controls=[]
 const on=(node,evt,fn)=>node.addEventListener(evt,fn,{signal:signal.signal})
 const attach=(kill,pause)=>{if(kill)releases.push(kill);if(pause)controls.push(pause)}
 const bg=(key,cls='')=>`<img class="fxPhoto ${cls}" draggable="false" alt="" src="${art(key)}">`
 const canvas='<canvas class="fxScreen" aria-hidden="true"></canvas>'
 const put=s=>{host.innerHTML=s}
 const area=()=>host.getBoundingClientRect()
 const xy=e=>{const r=area();return [(e.clientX-r.x)/r.width,(e.clientY-r.y)/r.height]}
 function loop(draw,initial=0){
  let tm=initial,prev=-1,frame=0,raf=0
  function play(now){
   raf=0
   if(held||dead||document.hidden)return
   if(now-frame>29){
    tm+=prev<0?0:Math.min(.08,(now-prev)/1000)
    prev=frame=now;draw(tm)
   }
   raf=requestAnimationFrame(play)
  }
  function sync(){cancelAnimationFrame(raf);prev=-1;if(!held&&!document.hidden)raf=requestAnimationFrame(play)}
  on(document,'visibilitychange',sync)
  draw(tm);sync();attach(()=>cancelAnimationFrame(raf),sync)
  return v=>{tm=v;draw(tm)}
 }
 function sized(node,draw){
  const update=()=>{const w=host.clientWidth,h=host.clientHeight,r=Math.min(devicePixelRatio||1,2,1920/Math.max(1,w))
   if(!w||!h)return
   node.width=Math.round(w*r);node.height=Math.round(h*r)
   const g=node.getContext('2d');g.setTransform(r,0,0,r,0,0);draw(g,w,h)
  }
  const ro=new ResizeObserver(update);ro.observe(host);update();attach(()=>ro.disconnect())
 }
 function sparkle(){
  if(host.closest(".reading"))return
  let off=[]
  function state(v){
   off.forEach(stop=>stop());off=[]
   if(!v)off=[FX.prismHover(q('.fxPrism'),host),FX.goldClicks(q('.fxBurst'))]
  }
  state(held);attach(()=>state(true),state)
 }
 const bursts='<canvas class="fxPrism" hidden></canvas><div class="fxBurst"></div>'
 const tone=theme,night=tone==='dark'
 host.dataset.type=f.kind==='day'?'campus':f.kind
 host.dataset.tone=tone
 {
  put(bg(opticArt(f,tone))+canvas+bursts)
  let layer,at
  const im=q('img')
  function paint(t){
   if(!layer||!im.naturalWidth)return
   const {g,w,h}=layer,k=Math.max(w/im.naturalWidth,h/im.naturalHeight),ww=im.naturalWidth*k,hh=im.naturalHeight*k
   g.clearRect(0,0,w,h)
   const view={w:ww,h:hh,xy:(x,y)=>[(w-ww)*.5+x*ww,(h-hh)*.5+y*hh]}
   if(night)FX.prismScene(g,w,h,t,Math.max(.5,Math.min(w/1060,h/590)),view,id,at)
   else daylightOptics(g,view,id,t,at)
  }
  sized(q('canvas'),(g,w,h)=>{layer={g,w,h};paint(2.7)})
  on(im,'load',()=>paint(2.7))
  rewind=loop(paint,held?2.7:0)
  on(host,'click',e=>{at={x:e.clientX-area().x,y:e.clientY-area().y};rewind(0)})
  sparkle()
 }
 host.dataset.rest=String(stopped)
 host.style.setProperty('--held',stopped?'paused':'running')
 host.setAttribute('aria-label',f.title+'。'+f.hint)
 const destroy=()=>{if(dead)return;dead=true;signal.abort();releases.reverse().forEach(fn=>fn());host.replaceChildren()}
 destroy.pause=v=>{if(held===v)return;held=v;if(!v)host.dataset.rest='false';host.style.setProperty('--held',v?'paused':'running');controls.forEach(fn=>fn(v))}
 return destroy
}

const stage=document.querySelector('#effect')
let runtime=null,paused=matchMedia('(prefers-reduced-motion: reduce)').matches
function pause(value=true){
 paused=!!value
 document.documentElement.classList.toggle('paused',paused)
 runtime?.pause(paused)
}
function destroy(){runtime?.();runtime=null}
function start(value=false){
 destroy()
 stage.className='fxStage bigStage'
 pause(value)
 runtime=engine(stage,f.id,paused)
}
window.AISelfFX={pause,resume:()=>pause(false),replay:()=>start(),destroy}
document.addEventListener('keydown',e=>{
 if(e.ctrlKey||e.metaKey||e.altKey)return
 if(e.key.toLowerCase()==='r')start()
 if(e.key.toLowerCase()==='d')pause(!paused)
})
window.addEventListener('pagehide',e=>{if(!e.persisted)destroy()})
start(paused)
})()

// 莫比乌斯环 · 亮色 · AISELF
// 仅依赖本目录中的脚本与素材。页面卸载时调用 destroy()。
;(()=>{
'use strict'
const f={"id":"loop","title":"莫比乌斯环","kind":"loop","origin":"campus","hint":"按住光环向任意方向拖动，松手后看它惯性翻转。"}, options=window.FX_SETTINGS, theme=options.theme
const art=k=>options.media[k], siteView=false, solo=true, showroom=false, autoplay=false
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;'), pad=i=>String(i).padStart(2,'0'), many=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const icons={"logo":"M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5","campus":"m2 9 10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7","star":"M11 3c.6 5.6 2.4 8 8 9-5.6.8-7.5 3.1-8 9-.8-5.9-2.5-8.2-8-9 5.5-1 7.2-3.4 8-9Z M19 2v5m-2.5-2.5h5","port":"M2 19q2 2 5 0 2 2 5 0 2 2 5 0 2 2 5 0M5 16 2 11l10-3 10 3-3 5M6 9V5h12v4M12 8v8M10 5V2h4v3","sun":"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19","moon":"M21 14A9 9 0 0 1 10 3 9.1 9.1 0 1 0 21 14Z","pause":"M8 5v14m8-14v14","play":"M6 4l13 8-13 8z","full":"M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6","exit":"M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6","edit":"M14 5l5 5m-16 11 1-6L16 3q1.5-1.5 3 0l2 2q1.5 1.5 0 3L9 20z","prev":"M21 12H3m7-7-7 7 7 7","next":"M3 12h18M14 5l7 7-7 7","menu":"M8 6h13M8 12h13M8 18h13M3 6h.3M3 12h.3M3 18h.3","close":"m5 5 14 14M5 19 19 5","add":"M5 12h14M12 5v14","minus":"M5 12h14","home":"M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16","save":"M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5","load":"M12 15V3m-5 5 5-5 5 5M3 15v5h18v-5","copy":"M8 8h13v13H8zM16 5V3H3v13h2","check":"m4 12 6 6L21 6","zoom":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6m-11-14v6m-3-3h6","reset":"M4 10a8 8 0 1 1 2 8M4 4v6h6","eye":"M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0","down":"m5 9 7 7 7-7","magic":"m4 20 12-12 2 2L6 22ZM12 4V1M3 12h3M5 4l2 2m11 10 2 2M20 1v5m-2.5-2.5h5","pointer":"m4 3 6 18 3-8 8-3Z M14 14l6 6","book":"M12 6Q8 3 2 5V19Q8 17 12 20Q16 17 22 19V5Q16 3 12 6V20","codeBox":"M7 6 1 12l6 6m10-12 6 6-6 6M14 3l-4 18"}, icon=(key,cls='')=>`<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${key==='pause'?3:1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key]}"/></svg>`
document.documentElement.dataset.theme=theme

function mountPaperMotion({host,id,loop,sized,node,on,xy,paused}){
 const {sin,cos,PI,sqrt}=Math,T=2*PI
 let box,a=.08,b=-.11,va=.00057,vb=0,drag=null,step=0,tx=0,ty=0,dx=0,dy=0,lastT=0
 const petals=Array.from({length:2100},(_,i)=>{const y=i/1050-1,r=sqrt(Math.max(0,1-y*y));return [r*cos(i*2.399963),y,r*sin(i*2.399963)]})
 const color=(i,v=1)=>`hsla(${[198,219,183,36,22,232][i%6]},80%,${34+(i%4)*6}%,${v})`
 function setBox(g,w,h){box={g,w,h}}
 sized(node,setBox)
 function draw(t){
  if(!box)return
  const {g,w,h}=box,dt=Math.min(.1,t-lastT)
  lastT=t
  if(!drag){
   a+=va+dt*(id==='orb'?.17:.032);b+=vb;va*=.959;vb*=.955
  }
  dx+=(tx-dx)*.11;dy+=(ty-dy)*.12
  const project=(x,y,z)=>{
   const X=cos(a)*x+sin(a)*z,Z=cos(a)*z-sin(a)*x,Y=cos(b)*y-sin(b)*Z,D=sin(b)*y+cos(b)*Z,F=6/(6-D)
   return [X*F,Y*F,D]
  }
  g.clearRect(0,0,w,h);g.save();g.translate(w*.5,h*.5);g.scale(w/1000,h/562.5);g.lineCap='round'
  function drawLine(points,col,width,close=false){
   g.beginPath();points.forEach(p=>g.lineTo(p[0],p[1]))
   if(close){g.closePath();g.fillStyle=col;g.fill()}
   g.lineWidth=width;g.strokeStyle=col;g.stroke()
  }
  function glint(x,y,r,c){
   g.save();g.translate(x,y)
   const v=g.createRadialGradient(0,0,0,0,0,Math.max(.1,r*4))
   v.addColorStop(0,'#ffffff');v.addColorStop(.17,c);v.addColorStop(1,c+'00')
   g.fillStyle=v;g.fillRect(-4*r,-4*r,8*r,8*r)
   g.fillStyle='#fff';g.beginPath();g.moveTo(-2*r,0);g.lineTo(-r*.18,-r*.19);g.lineTo(0,-r*2.5);g.lineTo(.17*r,-r*.18);g.lineTo(2*r,0);g.lineTo(.18*r,.17*r);g.lineTo(0,2.5*r);g.lineTo(-r*.19,.15*r);g.fill();g.restore()
  }
  if(id==='loop'){
   const strip=(u,v)=>{
    const twist=u*.5+t*.22,q=.18*v
    const p=project(1.38*cos(u)+q*cos(twist)*cos(2*u),.602*sin(2*u)+q*sin(u)*cos(twist)+.09*cos(u),.49*sin(u)+q*sin(twist))
    return [192*p[0],192*p[1],p[2]]
   }
   const steps=190,quads=[]
   for(let i=0;i<steps;i++){
    const left=i*T/steps,right=(i+1)*T/steps
    const p=[strip(left,-1),strip(left,1),strip(right,1),strip(right,-1)]
    quads.push({p,left,right,depth:p.reduce((s,P)=>s+P[2],0)})
   }
   quads.sort((x,y)=>x.depth-y.depth)
   for(const {left,right,p}of quads){
    const u=(left+right)/2,k=.5+.5*sin(2*u+t*.7),light=.5+.5*sin(5*u-t*1.2)
    const hue=k>.55?`hsla(195,76%,${38+light*34}%,.62)`:`hsla(35,87%,${49+light*26}%,.62)`
    drawLine(p,hue,.65,true)
    for(let j=0;j<=12;j++){
     const v=j/6-1
     const intensity=(.5+.5*cos(u*4-j*.5-t*3))**6
     drawLine([strip(left,v),strip(right,v)],j%6===0?'#fffceb':`rgba(255,255,255,${.11+intensity*.88})`,j%6===0?1.65:.91)
    }
   }
   for(let i=0;i<10;i++){
    const p=strip((.41*t+i*.628)%T,i%2?1:-1)
    glint(p[0],p[1],4+i%4,i%2?'#157edc':'#ffb931')
   }
  }else if(id==='silk'){
   for(let j=0;j<130;j++){
    const f=j/129-.5,phase=t*.54+f*1.9+step*1.7
    const line=q=>{
     const shifted=q-.5
     const ripple=Math.exp(-Math.pow((shifted-dx)*5,2))*dy*130
     const X=1100*shifted
     const Y=(step===2?cos(6*q+phase)*84:0)+sin(q*(step===1?6:4.8)+t*.62+f*3.3)*81+sin(8*q-phase)*42+f*108*sin(10*q+phase)+ripple
     return step===2?[X*.72+cos(q*T*2+phase)*134,Y]:[X,Y]
    }
    const pts=Array.from({length:96},(_,k)=>line(k/95))
    const col=j<61?`hsla(${34+j*.12},93%,${42+16*sin(2*phase+j)}%,.46)`:`hsla(${188+(j-61)*.26},85%,44%,.37)`
    drawLine(pts,col,j%10?.98:2)
    if(j%3===0){
     const v=(.14*t+j*.383)%1
     drawLine([line(v),line(v+.02)],'#fff9de',1.71)
     glint(...line(v),2+j%5,j<61?'#fa9608':'#148af1')
    }
   }
  }else{
   const bg=g.createRadialGradient(-68,-68,2,0,0,166)
   bg.addColorStop(0,'#fffffe');bg.addColorStop(.75,'#b3edfc');bg.addColorStop(1,'#3088d77f')
   g.fillStyle=bg;g.beginPath();g.arc(0,0,162,0,T);g.fill()
   for(const P of petals){
    const [x,y,z]=project(...P);g.fillStyle=z<0?'#529cdb39':'#115db4be'
    g.beginPath();g.arc(x*161,y*161,1.34+.76*z,0,T);g.fill()
   }
   for(let j=0;j<13;j++){
    const r=203+j*8,angle=-.3+.012*j+.1*sin(t*.35)
    const p=f=>[r*cos(T*f)*cos(angle)-r*.21*sin(T*f)*sin(angle),r*cos(T*f)*sin(angle)+r*.21*sin(T*f)*cos(angle)]
    drawLine(Array.from({length:100},(_,i)=>p((i/99)*1.01)),color(j,j%4?.2:.6),j%4?.8:1.4)
    for(let k=0;k<24;k++){
     const v=(t*.093+k/24+j*.048)%1,X=p(v)
     g.fillStyle=color(j,.73);g.fillRect(X[0],X[1],1+k%3,1+k%3)
     if(k===1)glint(X[0],X[1],5,j%2?'#ffb22d':'#2cabff')
    }
   }
  }
  g.restore()
 }
 loop(draw,paused()?1.88:0)
 on(host,'pointerdown',e=>{
  if(e.button!==0)return
  host.setPointerCapture(e.pointerId);drag=xy(e);va=vb=0
 })
 on(host,'pointermove',e=>{
  const [x,y]=xy(e)
  tx=x-.5;ty=y-.5
  if(!drag||id==='silk')return
  va=(x-drag[0])*5.2;vb=(y-drag[1])*4.5;a+=va;b+=vb;drag=[x,y]
  if(paused())draw(lastT)
 })
 const up=()=>{drag=null}
 for(const ev of ['pointerup','pointercancel','lostpointercapture'])on(host,ev,up)
 if(id==='silk')on(host,'click',()=>{step=(step+1)%3;host.dataset.phase=String(step);if(paused())draw(lastT)})
 host.dataset.ready='true'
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
  put(canvas+bursts)
  mountPaperMotion({host,id,loop,sized,node:q('canvas'),on,xy,paused:()=>held})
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

// 光匣开场 · 亮色 · AISELF
// 仅依赖本目录中的脚本与素材。页面卸载时调用 destroy()。
;(()=>{
'use strict'
const f={"id":"chest","title":"光匣开场","kind":"study","origin":"campus","hint":"点击重播。光匣打开时，留意纸飞机飞向哪里。","n":0,"key":"campus-dark-entry"}, options=window.FX_SETTINGS, theme=options.theme
const art=k=>options.media[k], siteView=false, solo=true, showroom=false, autoplay=false
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;'), pad=i=>String(i).padStart(2,'0'), many=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const icons={"logo":"M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5","campus":"m2 9 10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7","star":"M11 3c.6 5.6 2.4 8 8 9-5.6.8-7.5 3.1-8 9-.8-5.9-2.5-8.2-8-9 5.5-1 7.2-3.4 8-9Z M19 2v5m-2.5-2.5h5","port":"M2 19q2 2 5 0 2 2 5 0 2 2 5 0 2 2 5 0M5 16 2 11l10-3 10 3-3 5M6 9V5h12v4M12 8v8M10 5V2h4v3","sun":"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19","moon":"M21 14A9 9 0 0 1 10 3 9.1 9.1 0 1 0 21 14Z","pause":"M8 5v14m8-14v14","play":"M6 4l13 8-13 8z","full":"M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6","exit":"M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6","edit":"M14 5l5 5m-16 11 1-6L16 3q1.5-1.5 3 0l2 2q1.5 1.5 0 3L9 20z","prev":"M21 12H3m7-7-7 7 7 7","next":"M3 12h18M14 5l7 7-7 7","menu":"M8 6h13M8 12h13M8 18h13M3 6h.3M3 12h.3M3 18h.3","close":"m5 5 14 14M5 19 19 5","add":"M5 12h14M12 5v14","minus":"M5 12h14","home":"M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16","save":"M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5","load":"M12 15V3m-5 5 5-5 5 5M3 15v5h18v-5","copy":"M8 8h13v13H8zM16 5V3H3v13h2","check":"m4 12 6 6L21 6","zoom":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6m-11-14v6m-3-3h6","reset":"M4 10a8 8 0 1 1 2 8M4 4v6h6","eye":"M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0","down":"m5 9 7 7 7-7","magic":"m4 20 12-12 2 2L6 22ZM12 4V1M3 12h3M5 4l2 2m11 10 2 2M20 1v5m-2.5-2.5h5","pointer":"m4 3 6 18 3-8 8-3Z M14 14l6 6","book":"M12 6Q8 3 2 5V19Q8 17 12 20Q16 17 22 19V5Q16 3 12 6V20","codeBox":"M7 6 1 12l6 6m10-12 6 6-6 6M14 3l-4 18"}, icon=(key,cls='')=>`<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${key==='pause'?3:1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key]}"/></svg>`
document.documentElement.dataset.theme=theme

const campusSubjects=["entry","pacific","shuffle","manager","maker","horizon"],fxKey=(f)=>f.key||'fx-'+f.id,toolOrbit=[]

function studyArt(f,tone){return tone==='light'?'campus-light-'+campusSubjects[f.n]:fxKey(f)}

function toolSatellites(){
 return `<div class="workSatellites" aria-hidden="true">${toolOrbit.map((svg,j)=>{
  const a=2*Math.PI*(j+.5)/12
  return `<span style="--angle:${j};--x:${Math.cos(a)};--y:${Math.sin(a)}">${svg}</span>`
 }).join('')}</div>`
}

function mountStudyAccent({host,on,sized,loop,paused,id,node}){
 let size
 sized(node,(g,w,h)=>size={g,w,h})
 const rewind=loop(t=>{
  if(!size)return
  const {g,w,h}=size,{cos,sin,PI}=Math
  g.clearRect(0,0,w,h);g.save()
  if(id==='chest'){
   g.translate(.63*w,.71*h);g.scale(w/900,w/900)
   const v=1-Math.exp(-2*Math.max(0,t-.47)),rise=Math.min(1,t*2)
   const poly=(coords,fill,stroke='#a56921')=>{
    g.beginPath();coords.forEach(([x,y])=>g.lineTo(x,y));g.closePath();g.fillStyle=fill;g.fill();g.strokeStyle=stroke;g.lineWidth=1.4;g.stroke()
   }
   g.globalAlpha=rise
   const y=-48-62*v
   poly([[-77,-48],[39,-32],[52,y+16],[-67,y]],'#634629')
   poly([[-77,-48],[39,-32],[79,-51],[-35,-66]],'#be7013')
   poly([[-77,-48],[39,-32],[39,20],[-77,4]],'#e8aa4b')
   poly([[39,-32],[79,-51],[79,0],[39,20]],'#9b6018')
   poly([[-22,-38],[-6,-36],[-6,-20],[-22,-22]],'#fff4bb')
   const glow=g.createRadialGradient(0,-52,2,0,-52,145)
   glow.addColorStop(0,'#fffef1');glow.addColorStop(.32,'#ffe28bdc');glow.addColorStop(1,'#ffbb1600')
   g.globalAlpha=v;g.fillStyle=glow;g.fillRect(-145,-197,290,290)
   for(let i=0;i<32;i++){
    const f=(t*.36+i*.127)%1
    g.globalAlpha=Math.max(0,v*(1-f));g.fillStyle=i%3?'#ff9816':'white';g.beginPath();g.arc(sin(i*83)*95*f,-44-185*f,1.7+i%3,0,2*PI);g.fill()
   }
  }else{
   g.translate(.78*w,.49*h);g.scale(w/1000,w/1000);g.rotate(.08*t)
   for(let i=0;i<120;i++){
    g.rotate(PI/60);g.strokeStyle=i%5?'#3277b788':'#a65d07';g.lineWidth=i%5?1:2.7
    g.beginPath();g.moveTo(209,0);g.lineTo(i%5?216:223,0);g.stroke()
   }
  }
  g.restore()
 },paused()?3.4:0)
 on(host,'click',()=>{if(!paused())rewind(0)})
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
  put(bg(studyArt(f,tone),'chapterScene')+canvas+(f.n===4?toolSatellites():'')+(!night&&[0,3].includes(f.n)?'<canvas class="paperEffect"></canvas>':'')+bursts)
  host.dataset.scene=String(f.n)
  const panel=q('.fxScreen')
  if(!night&&[0,5].includes(f.n))panel.dataset.plane=art('campus-light-plane')
  const obj=FX.paintChapter(panel,f.n,held,night?true:'day')
  if(q('.paperEffect'))mountStudyAccent({host,on,sized,loop,paused:()=>held,id,node:q('.paperEffect')})
  attach(()=>obj.destroy(),v=>obj.update(!v))
  let initiated=false
  animate=e=>{
   if(held)return
   initiated=true
   if(f.n!==1)obj.seek(0)
   if(f.n===1||f.n===2)obj.trigger(...(e&&e.clientX!=null?xy(e):[.64,.45]))
   if(f.n===4)q('.workSatellites').outerHTML=toolSatellites()
  }
  on(host,'click',animate)
  if(f.n===1&&!held)loop(t=>{if(!initiated&&t>.58){initiated=true;obj.trigger(.63,.41)}})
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

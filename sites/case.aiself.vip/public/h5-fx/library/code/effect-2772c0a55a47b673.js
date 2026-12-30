// 轨道工坊 · 亮色 · AISELF
// 仅依赖本目录中的脚本与素材。页面卸载时调用 destroy()。
;(()=>{
'use strict'
const f={"id":"maker","title":"轨道工坊","kind":"study","origin":"campus","hint":"点按重播，观察十二件工具飞入轨道，跟随刻度追光。","n":4,"key":"campus-dark-maker"}, options=window.FX_SETTINGS, theme=options.theme
const art=k=>options.media[k], siteView=false, solo=true, showroom=false, autoplay=false
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;'), pad=i=>String(i).padStart(2,'0'), many=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const icons={"logo":"M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5","campus":"m2 9 10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7","star":"M11 3c.6 5.6 2.4 8 8 9-5.6.8-7.5 3.1-8 9-.8-5.9-2.5-8.2-8-9 5.5-1 7.2-3.4 8-9Z M19 2v5m-2.5-2.5h5","port":"M2 19q2 2 5 0 2 2 5 0 2 2 5 0 2 2 5 0M5 16 2 11l10-3 10 3-3 5M6 9V5h12v4M12 8v8M10 5V2h4v3","sun":"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19","moon":"M21 14A9 9 0 0 1 10 3 9.1 9.1 0 1 0 21 14Z","pause":"M8 5v14m8-14v14","play":"M6 4l13 8-13 8z","full":"M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6","exit":"M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6","edit":"M14 5l5 5m-16 11 1-6L16 3q1.5-1.5 3 0l2 2q1.5 1.5 0 3L9 20z","prev":"M21 12H3m7-7-7 7 7 7","next":"M3 12h18M14 5l7 7-7 7","menu":"M8 6h13M8 12h13M8 18h13M3 6h.3M3 12h.3M3 18h.3","close":"m5 5 14 14M5 19 19 5","add":"M5 12h14M12 5v14","minus":"M5 12h14","home":"M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16","save":"M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5","load":"M12 15V3m-5 5 5-5 5 5M3 15v5h18v-5","copy":"M8 8h13v13H8zM16 5V3H3v13h2","check":"m4 12 6 6L21 6","zoom":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6m-11-14v6m-3-3h6","reset":"M4 10a8 8 0 1 1 2 8M4 4v6h6","eye":"M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0","down":"m5 9 7 7 7-7","magic":"m4 20 12-12 2 2L6 22ZM12 4V1M3 12h3M5 4l2 2m11 10 2 2M20 1v5m-2.5-2.5h5","pointer":"m4 3 6 18 3-8 8-3Z M14 14l6 6","book":"M12 6Q8 3 2 5V19Q8 17 12 20Q16 17 22 19V5Q16 3 12 6V20","codeBox":"M7 6 1 12l6 6m10-12 6 6-6 6M14 3l-4 18"}, icon=(key,cls='')=>`<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${key==='pause'?3:1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key]}"/></svg>`
document.documentElement.dataset.theme=theme

const campusSubjects=["entry","pacific","shuffle","manager","maker","horizon"],fxKey=(f)=>f.key||'fx-'+f.id,toolOrbit=["<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\"><path d=\"M80,144v40a16,16,0,0,1-16,16H48a16,16,0,0,1-16-16V128H64A16,16,0,0,1,80,144Zm112-16a16,16,0,0,0-16,16v40a16,16,0,0,0,16,16h32V128Z\" opacity=\"0.2\"></path><path d=\"M201.89,54.66A104.08,104.08,0,0,0,24,128v56a24,24,0,0,0,24,24H64a24,24,0,0,0,24-24V144a24,24,0,0,0-24-24H40.36A88.12,88.12,0,0,1,190.54,65.93,87.39,87.39,0,0,1,215.65,120H192a24,24,0,0,0-24,24v40a24,24,0,0,0,24,24h24a24,24,0,0,1-24,24H136a8,8,0,0,0,0,16h56a40,40,0,0,0,40-40V128A103.41,103.41,0,0,0,201.89,54.66ZM64,136a8,8,0,0,1,8,8v40a8,8,0,0,1-8,8H48a8,8,0,0,1-8-8V136Zm128,56a8,8,0,0,1-8-8V144a8,8,0,0,1,8-8h24v56Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\"><path d=\"M128,129.09V232a8,8,0,0,1-3.84-1l-88-48.18a8,8,0,0,1-4.16-7V80.18a8,8,0,0,1,.7-3.25Z\" opacity=\"0.2\"></path><path d=\"M223.68,66.15,135.68,18a15.88,15.88,0,0,0-15.36,0l-88,48.17a16,16,0,0,0-8.32,14v95.64a16,16,0,0,0,8.32,14l88,48.17a15.88,15.88,0,0,0,15.36,0l88-48.17a16,16,0,0,0,8.32-14V80.18A16,16,0,0,0,223.68,66.15ZM128,32l80.34,44-29.77,16.3-80.35-44ZM128,120,47.66,76l33.9-18.56,80.34,44ZM40,90l80,43.78v85.79L40,175.82Zm176,85.78h0l-80,43.79V133.82l32-17.51V152a8,8,0,0,0,16,0V107.55L216,90v85.77Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\"><path d=\"M224,56V200a8,8,0,0,1-8,8H40a8,8,0,0,1-8-8V56a8,8,0,0,1,8-8H216A8,8,0,0,1,224,56Z\" opacity=\"0.2\"></path><path d=\"M128,128a8,8,0,0,1-3,6.25l-40,32a8,8,0,1,1-10-12.5L107.19,128,75,102.25a8,8,0,1,1,10-12.5l40,32A8,8,0,0,1,128,128Zm48,24H136a8,8,0,0,0,0,16h40a8,8,0,0,0,0-16Zm56-96V200a16,16,0,0,1-16,16H40a16,16,0,0,1-16-16V56A16,16,0,0,1,40,40H216A16,16,0,0,1,232,56ZM216,200V56H40V200H216Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\"><path d=\"M192,56V200H64V56Z\" opacity=\"0.2\"></path><path d=\"M176,16H80A24,24,0,0,0,56,40V216a24,24,0,0,0,24,24h96a24,24,0,0,0,24-24V40A24,24,0,0,0,176,16ZM72,64H184V192H72Zm8-32h96a8,8,0,0,1,8,8v8H72V40A8,8,0,0,1,80,32Zm96,192H80a8,8,0,0,1-8-8v-8H184v8A8,8,0,0,1,176,224Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\"><path d=\"M208,96v64H48V96Z\" opacity=\"0.2\"></path><path d=\"M56,96v64a8,8,0,0,1-16,0V96a8,8,0,0,1,16,0ZM88,24a8,8,0,0,0-8,8V224a8,8,0,0,0,16,0V32A8,8,0,0,0,88,24Zm40,32a8,8,0,0,0-8,8V192a8,8,0,0,0,16,0V64A8,8,0,0,0,128,56Zm40,32a8,8,0,0,0-8,8v64a8,8,0,0,0,16,0V96A8,8,0,0,0,168,88Zm40-16a8,8,0,0,0-8,8v96a8,8,0,0,0,16,0V80A8,8,0,0,0,208,72Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\"><path d=\"M224,56V178.06l-39.72-39.72a8,8,0,0,0-11.31,0L147.31,164,97.66,114.34a8,8,0,0,0-11.32,0L32,168.69V56a8,8,0,0,1,8-8H216A8,8,0,0,1,224,56Z\" opacity=\"0.2\"></path><path d=\"M216,40H40A16,16,0,0,0,24,56V200a16,16,0,0,0,16,16H216a16,16,0,0,0,16-16V56A16,16,0,0,0,216,40Zm0,16V158.75l-26.07-26.06a16,16,0,0,0-22.63,0l-20,20-44-44a16,16,0,0,0-22.62,0L40,149.37V56ZM40,172l52-52,80,80H40Zm176,28H194.63l-36-36,20-20L216,181.38V200ZM144,100a12,12,0,1,1,12,12A12,12,0,0,1,144,100Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\"><path d=\"M32,176H224v24a8,8,0,0,1-8,8H40a8,8,0,0,1-8-8ZM216,48H40a8,8,0,0,0-8,8V80H224V56A8,8,0,0,0,216,48Z\" opacity=\"0.2\"></path><path d=\"M216,40H40A16,16,0,0,0,24,56V200a16,16,0,0,0,16,16H216a16,16,0,0,0,16-16V56A16,16,0,0,0,216,40ZM40,88h80v80H40Zm96-16V56h32V72Zm-16,0H88V56h32Zm0,112v16H88V184Zm16,0h32v16H136Zm0-16V88h80v80Zm80-96H184V56h32ZM72,56V72H40V56ZM40,184H72v16H40Zm176,16H184V184h32v16Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\"><path d=\"M200,72V184a8,8,0,0,1-8,8H32a8,8,0,0,1-8-8V72a8,8,0,0,1,8-8H192A8,8,0,0,1,200,72Z\" opacity=\"0.2\"></path><path d=\"M251.77,73a8,8,0,0,0-8.21.39L208,97.05V72a16,16,0,0,0-16-16H32A16,16,0,0,0,16,72V184a16,16,0,0,0,16,16H192a16,16,0,0,0,16-16V159l35.56,23.71A8,8,0,0,0,248,184a8,8,0,0,0,8-8V80A8,8,0,0,0,251.77,73ZM192,184H32V72H192V184Zm48-22.95-32-21.33V116.28L240,95Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\"><path d=\"M224,64V208H32V48H208A16,16,0,0,1,224,64Z\" opacity=\"0.2\"></path><path d=\"M232,208a8,8,0,0,1-8,8H32a8,8,0,0,1-8-8V48a8,8,0,0,1,16,0V156.69l50.34-50.35a8,8,0,0,1,11.32,0L128,132.69,180.69,80H160a8,8,0,0,1,0-16h40a8,8,0,0,1,8,8v40a8,8,0,0,1-16,0V91.31l-58.34,58.35a8,8,0,0,1-11.32,0L96,123.31l-56,56V200H224A8,8,0,0,1,232,208Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\"><path d=\"M224,128a96,96,0,1,1-96-96A96,96,0,0,1,224,128Z\" opacity=\"0.2\"></path><path d=\"M128,24h0A104,104,0,1,0,232,128,104.12,104.12,0,0,0,128,24Zm88,104a87.61,87.61,0,0,1-3.33,24H174.16a157.44,157.44,0,0,0,0-48h38.51A87.61,87.61,0,0,1,216,128ZM102,168H154a115.11,115.11,0,0,1-26,45A115.27,115.27,0,0,1,102,168Zm-3.9-16a140.84,140.84,0,0,1,0-48h59.88a140.84,140.84,0,0,1,0,48ZM40,128a87.61,87.61,0,0,1,3.33-24H81.84a157.44,157.44,0,0,0,0,48H43.33A87.61,87.61,0,0,1,40,128ZM154,88H102a115.11,115.11,0,0,1,26-45A115.27,115.27,0,0,1,154,88Zm52.33,0H170.71a135.28,135.28,0,0,0-22.3-45.6A88.29,88.29,0,0,1,206.37,88ZM107.59,42.4A135.28,135.28,0,0,0,85.29,88H49.63A88.29,88.29,0,0,1,107.59,42.4ZM49.63,168H85.29a135.28,135.28,0,0,0,22.3,45.6A88.29,88.29,0,0,1,49.63,168Zm98.78,45.6a135.28,135.28,0,0,0,22.3-45.6h35.66A88.29,88.29,0,0,1,148.41,213.6Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\"><path d=\"M216.86,207.57a28,28,0,0,1-24.66-7.77L150.09,152H172a51.94,51.94,0,0,0,51.2-61h0l16.36,84.17A28,28,0,0,1,216.86,207.57Z\" opacity=\"0.2\"></path><path d=\"M176,112H152a8,8,0,0,1,0-16h24a8,8,0,0,1,0,16ZM104,96H96V88a8,8,0,0,0-16,0v8H72a8,8,0,0,0,0,16h8v8a8,8,0,0,0,16,0v-8h8a8,8,0,0,0,0-16ZM241.48,200.65a36,36,0,0,1-54.94,4.81c-.12-.12-.24-.24-.35-.37L146.48,160h-37L69.81,205.09l-.35.37A36.08,36.08,0,0,1,44,216,36,36,0,0,1,8.56,173.75a.68.68,0,0,1,0-.14L24.93,89.52A59.88,59.88,0,0,1,83.89,40H172a60.08,60.08,0,0,1,59,49.25c0,.06,0,.12,0,.18l16.37,84.17a.68.68,0,0,1,0,.14A35.74,35.74,0,0,1,241.48,200.65ZM172,144a44,44,0,0,0,0-88H83.89A43.9,43.9,0,0,0,40.68,92.37l0,.13L24.3,176.59A20,20,0,0,0,58,194.3l41.92-47.59a8,8,0,0,1,6-2.71Zm59.7,32.59-8.74-45A60,60,0,0,1,172,160h-4.2L198,194.31a20.09,20.09,0,0,0,17.46,5.39,20,20,0,0,0,16.23-23.11Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\"><path d=\"M232,120v72a8,8,0,0,1-8,8H32a8,8,0,0,1-8-8V120Z\" opacity=\"0.2\"></path><path d=\"M224,64H176V56a24,24,0,0,0-24-24H104A24,24,0,0,0,80,56v8H32A16,16,0,0,0,16,80V192a16,16,0,0,0,16,16H224a16,16,0,0,0,16-16V80A16,16,0,0,0,224,64ZM96,56a8,8,0,0,1,8-8h48a8,8,0,0,1,8,8v8H96ZM32,80H224v32H192v-8a8,8,0,0,0-16,0v8H80v-8a8,8,0,0,0-16,0v8H32ZM224,192H32V128H64v8a8,8,0,0,0,16,0v-8h96v8a8,8,0,0,0,16,0v-8h32v64Z\"></path></svg>"]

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

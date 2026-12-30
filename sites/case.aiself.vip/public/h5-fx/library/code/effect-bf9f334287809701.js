// 江港昼夜 · 暗色 · AISELF
// 仅依赖本目录中的脚本与素材。页面卸载时调用 destroy()。
;(()=>{
'use strict'
const f={"id":"seaway","title":"江港昼夜","kind":"seaway","origin":"port","hint":"拖动日夜交界，或点击画面切换港城的日与夜。","tags":["日景","夜景"]}, options=window.FX_SETTINGS, theme=options.theme
const art=k=>options.media[k], siteView=false, solo=true, showroom=false, autoplay=false
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;'), pad=i=>String(i).padStart(2,'0'), many=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const icons={"logo":"M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5","campus":"m2 9 10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7","star":"M11 3c.6 5.6 2.4 8 8 9-5.6.8-7.5 3.1-8 9-.8-5.9-2.5-8.2-8-9 5.5-1 7.2-3.4 8-9Z M19 2v5m-2.5-2.5h5","port":"M2 19q2 2 5 0 2 2 5 0 2 2 5 0 2 2 5 0M5 16 2 11l10-3 10 3-3 5M6 9V5h12v4M12 8v8M10 5V2h4v3","sun":"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19","moon":"M21 14A9 9 0 0 1 10 3 9.1 9.1 0 1 0 21 14Z","pause":"M8 5v14m8-14v14","play":"M6 4l13 8-13 8z","full":"M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6","exit":"M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6","edit":"M14 5l5 5m-16 11 1-6L16 3q1.5-1.5 3 0l2 2q1.5 1.5 0 3L9 20z","prev":"M21 12H3m7-7-7 7 7 7","next":"M3 12h18M14 5l7 7-7 7","menu":"M8 6h13M8 12h13M8 18h13M3 6h.3M3 12h.3M3 18h.3","close":"m5 5 14 14M5 19 19 5","add":"M5 12h14M12 5v14","minus":"M5 12h14","home":"M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16","save":"M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5","load":"M12 15V3m-5 5 5-5 5 5M3 15v5h18v-5","copy":"M8 8h13v13H8zM16 5V3H3v13h2","check":"m4 12 6 6L21 6","zoom":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6m-11-14v6m-3-3h6","reset":"M4 10a8 8 0 1 1 2 8M4 4v6h6","eye":"M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0","down":"m5 9 7 7 7-7","magic":"m4 20 12-12 2 2L6 22ZM12 4V1M3 12h3M5 4l2 2m11 10 2 2M20 1v5m-2.5-2.5h5","pointer":"m4 3 6 18 3-8 8-3Z M14 14l6 6","book":"M12 6Q8 3 2 5V19Q8 17 12 20Q16 17 22 19V5Q16 3 12 6V20","codeBox":"M7 6 1 12l6 6m10-12 6 6-6 6M14 3l-4 18"}, icon=(key,cls='')=>`<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${key==='pause'?3:1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key]}"/></svg>`
document.documentElement.dataset.theme=theme

const allRoute=[[54,148],[130,204],[218,166],[289,243],[379,148],[447,226],[578,229],[642,151],[727,205],[805,151],[881,212],[948,112]]
const drawLine=pts=>pts.slice(1).reduce((d,[x,y],i)=>{let [a,b]=pts[i];return d+' Q '+(x+a)/2+' '+(Math.min(y,b)-30)+' '+x+' '+y},'M'+pts[0].join(' '))
function river(ctx,home,points=route){
 const night=ctx.theme==='dark'
 const plan=home?points:[]
 const line=home?drawLine(points):''
 return `<img class="waterfront" src="${art('port-'+ctx.theme)}" alt="" fetchpriority="high"><svg class="sailing" aria-hidden="true" viewBox="0 0 1000 333" preserveAspectRatio="none">
 <defs><linearGradient id="ferry"><stop offset="0" stop-color="#ff8743"/><stop offset="0.48" stop-color="#fff2be"/><stop offset="1" stop-color="#71fcdf"/></linearGradient><radialGradient id="sunbeam"><stop stop-color="#ffc151"/><stop offset="1" stop-color="#ffd462" stop-opacity="0"/></radialGradient></defs>
 <g class="sunrise"><circle cx="515" cy="187" r="34" fill="url(#sunbeam)"/></g>
 <g class="wake" fill="none" stroke="#fff6cb" stroke-linecap="round">${many(30,i=>`<path d="M${513+Math.sin(i*32)*i*.93} ${200+i*4.45}h${Math.sin(i*.22)*6+8}" opacity=".6" stroke-width="${.8+i*.04}" style="animation-delay:-${i*.39}s"/>`)}</g>
 <path class="road" stroke="#ffe7a1" d="M232 193H810" stroke-width="1.9"/><path class="road sub" d="M700 225 Q750 240 999 266" fill="none" stroke="#f6cf7c" stroke-width="1.7"/>
 <g fill="none" stroke="${night?'#ffefc1':'#153f4c'}" stroke-linecap="round" class="swifts">${[[219,76],[201,84],[241,91],[752,82],[764,71]].map(([x,y],i)=>`<path transform="translate(${x} ${y}) scale(${i%2?.66:1})" d="M-6 0Q-2 0 0 3Q2 -1 6 -2" stroke-width="1.4"/>`).join('')}</g>
 ${home?`<g fill="none" stroke-linecap="round" class="passage"><path d="${line}" stroke="#103340" stroke-width="3.4" opacity=".72"/><path d="${line}" stroke="url(#ferry)" stroke-width="1.7"/><path class="stream" d="${line}" stroke="#fffae1" stroke-width="3.2" pathLength="1200"/></g>`:''}</svg>`
}

let svgSerial=0

function localSvg(markup){
 const prefix='fxRef'+(++svgSerial)+'-'
 return markup.replace(/\bid="([^"]+)"/g,(_,id)=>`id="${prefix}${id}"`).replace(/url\(#([^)]+)\)/g,(_,id)=>`url(#${prefix}${id})`)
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
 function light(target,id,mode){
  const list=[],light=photon(target,{paused:held,clean:list},id,mode,allNodes)
  attach(()=>list.forEach(fn=>fn()),v=>list.forEach(fn=>fn.pause(v)))
  on(target,'pointermove',e=>{const [a,b]=xy(e);light.zoom(2*a-1,2*b-1)})
  on(target,'pointerleave',()=>light.zoom(0,0))
  return light
 }
 function hand(draw,initial=.5){
  let state=initial,start=null,drag=false,target=initial
  const set=(v,immediate=false)=>{target=Math.min(1,Math.max(0,v));if(immediate||held){state=target;draw(state)}}
  loop(()=>{if(Math.abs(target-state)>.0002){state+=(target-state)*.177;if(Math.abs(target-state)<.002)state=target;draw(state)}})
  draw(initial)
  on(host,'pointerdown',e=>{if(e.button!==0)return;start=e.clientX;drag=false;host.setPointerCapture(e.pointerId)})
  on(host,'pointermove',e=>{if(start===null)return;if(Math.abs(e.clientX-start)>3)drag=true;if(drag)set(xy(e)[0],true)})
  on(host,'pointerup',()=>{if(start===null)return;if(!drag)set(state<.5?1:0);start=null})
  on(host,'pointercancel',()=>start=null)
  animate=()=>set(target<.5?1:0)
  return set
 }
 function sized(node,draw){
  const update=()=>{const w=host.clientWidth,h=host.clientHeight,r=Math.min(devicePixelRatio||1,2,1920/Math.max(1,w))
   if(!w||!h)return
   node.width=Math.round(w*r);node.height=Math.round(h*r)
   const g=node.getContext('2d');g.setTransform(r,0,0,r,0,0);draw(g,w,h)
  }
  const ro=new ResizeObserver(update);ro.observe(host);update();attach(()=>ro.disconnect())
 }
 const tone=theme,night=tone==='dark'
 host.dataset.type=f.kind==='day'?'campus':f.kind
 host.dataset.tone=tone
 {
  const port=f.kind==='seaway'
  const imm=i=>port?localSvg(river({theme:i?'light':'dark'},true,allRoute)):fxPlate(f.pair[i?0:1])
  put(`<div class="layerA">${imm(0)}</div><div class="layerB">${imm(1)}</div>${port?'':'<span class="plateVeil"></span><span class="plateLumen"></span>'}<span class="seam"><b>‹　›</b></span><span class="sideA">${f.tags[0]}</span><span class="sideB">${f.tags[1]}</span>`)
  const glow=port?null:light(host,id,'photo')
  let was=null,used=false
  const set=hand(v=>{
   host.style.setProperty('--cut',(v*100).toFixed(2)+'%')
   host.style.setProperty('--tagL',Math.min(1,v*4));host.style.setProperty('--tagR',Math.min(1,(1-v)*4))
   if(was!==(v<.5)){
    was=v<.5;glow?.activate(was)
    if(!port&&!held){const flash=q('.plateLumen');flash.replaceWith(flash.cloneNode())}
   }
  },.48)
  on(host,'pointerdown',()=>{used=true})
  if(!held)loop(t=>{if(!used&&t<2.8)set(.49+.27*Math.sin(t*2.24),true)})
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

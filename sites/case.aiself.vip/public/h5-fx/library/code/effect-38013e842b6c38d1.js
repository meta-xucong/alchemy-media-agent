// 机械透视 · 暗色 · AISELF
// 仅依赖本目录中的脚本与素材。页面卸载时调用 destroy()。
;(()=>{
'use strict'
const f={"id":"press-03.4","title":"机械透视","kind":"press","origin":"port","hint":"点按切换机械传动与感知控制，拖动可分步展开。","chart":"03.4"}, options=window.FX_SETTINGS, theme=options.theme
const art=k=>options.media[k], siteView=false, solo=true, showroom=false, autoplay=false
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;'), pad=i=>String(i).padStart(2,'0'), many=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const icons={"logo":"M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5","campus":"m2 9 10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7","star":"M11 3c.6 5.6 2.4 8 8 9-5.6.8-7.5 3.1-8 9-.8-5.9-2.5-8.2-8-9 5.5-1 7.2-3.4 8-9Z M19 2v5m-2.5-2.5h5","port":"M2 19q2 2 5 0 2 2 5 0 2 2 5 0 2 2 5 0M5 16 2 11l10-3 10 3-3 5M6 9V5h12v4M12 8v8M10 5V2h4v3","sun":"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19","moon":"M21 14A9 9 0 0 1 10 3 9.1 9.1 0 1 0 21 14Z","pause":"M8 5v14m8-14v14","play":"M6 4l13 8-13 8z","full":"M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6","exit":"M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6","edit":"M14 5l5 5m-16 11 1-6L16 3q1.5-1.5 3 0l2 2q1.5 1.5 0 3L9 20z","prev":"M21 12H3m7-7-7 7 7 7","next":"M3 12h18M14 5l7 7-7 7","menu":"M8 6h13M8 12h13M8 18h13M3 6h.3M3 12h.3M3 18h.3","close":"m5 5 14 14M5 19 19 5","add":"M5 12h14M12 5v14","minus":"M5 12h14","home":"M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16","save":"M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5","load":"M12 15V3m-5 5 5-5 5 5M3 15v5h18v-5","copy":"M8 8h13v13H8zM16 5V3H3v13h2","check":"m4 12 6 6L21 6","zoom":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6m-11-14v6m-3-3h6","reset":"M4 10a8 8 0 1 1 2 8M4 4v6h6","eye":"M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0","down":"m5 9 7 7 7-7","magic":"m4 20 12-12 2 2L6 22ZM12 4V1M3 12h3M5 4l2 2m11 10 2 2M20 1v5m-2.5-2.5h5","pointer":"m4 3 6 18 3-8 8-3Z M14 14l6 6","book":"M12 6Q8 3 2 5V19Q8 17 12 20Q16 17 22 19V5Q16 3 12 6V20","codeBox":"M7 6 1 12l6 6m10-12 6 6-6 6M14 3l-4 18"}, icon=(key,cls='')=>`<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${key==='pause'?3:1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key]}"/></svg>`
document.documentElement.dataset.theme=theme

const v8charts={"03.4":"<defs><pattern id=\"hatched\" width=\"8\" height=\"8\" patternUnits=\"userSpaceOnUse\" patternTransform=\"rotate(35)\"><rect width=\"8\" height=\"8\" fill=\"#0e3946\"/><path d=\"M0 0V8\" stroke=\"#59b4aa\" stroke-width=\"2\" opacity=\".63\"/></pattern></defs><g transform=\"translate(21 22) rotate(0) scale(1)\" ><path d=\"M-9 0H9M0-9V9\" stroke=\"#46707a\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /></g><g transform=\"translate(779 22) rotate(0) scale(1)\" ><path d=\"M-9 0H9M0-9V9\" stroke=\"#46707a\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /></g><g transform=\"translate(21 498) rotate(0) scale(1)\" ><path d=\"M-9 0H9M0-9V9\" stroke=\"#46707a\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /></g><g transform=\"translate(779 498) rotate(0) scale(1)\" ><path d=\"M-9 0H9M0-9V9\" stroke=\"#46707a\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /></g><g class=\"press\"><path d=\"M69 265V192L183 161L273 96H492L603 153L701 177L737 227V266Z\" stroke=\"#72d4c0\" stroke-width=\"4\" fill=\"url(#hatched)\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M216 160L288 116H486L563 160Z\" stroke=\"#fff2ce\" stroke-width=\"2\" fill=\"#092f40\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M383 110L383 164\" stroke=\"#fff2ce\" stroke-width=\"4\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><circle cx=\"199\" cy=\"260\" r=\"59\" stroke=\"#fff2ce\" fill=\"#092f40\" stroke-width=\"4\"/><circle cx=\"199\" cy=\"260\" r=\"34\" stroke=\"#72d4c0\" fill=\"url(#hatched)\" stroke-width=\"2\"/><circle cx=\"608\" cy=\"260\" r=\"59\" stroke=\"#fff2ce\" fill=\"#092f40\" stroke-width=\"4\"/><circle cx=\"608\" cy=\"260\" r=\"34\" stroke=\"#72d4c0\" fill=\"url(#hatched)\" stroke-width=\"2\"/><g class=\"disappears\"><text x=\"398\" y=\"231\" text-anchor=\"middle\" fill=\"#fff2ce\" font-weight=\"600\" font-size=\"31\">机械传动</text></g><g class=\"appears\"><g transform=\"translate(399 219) rotate(0) scale(0.58)\" ><g transform=\"translate(0 0) rotate(0) scale(1)\" ><path d=\"M-42 -57L-42 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M-28 -57L-28 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M-14 -57L-14 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M0 -57L0 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M14 -57L14 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M28 -57L28 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M42 -57L42 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /></g><g transform=\"translate(0 0) rotate(90) scale(1)\" ><path d=\"M-42 -57L-42 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M-28 -57L-28 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M-14 -57L-14 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M0 -57L0 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M14 -57L14 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M28 -57L28 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M42 -57L42 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /></g><g transform=\"translate(0 0) rotate(180) scale(1)\" ><path d=\"M-42 -57L-42 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M-28 -57L-28 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M-14 -57L-14 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M0 -57L0 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M14 -57L14 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M28 -57L28 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M42 -57L42 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /></g><g transform=\"translate(0 0) rotate(270) scale(1)\" ><path d=\"M-42 -57L-42 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M-28 -57L-28 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M-14 -57L-14 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M0 -57L0 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M14 -57L14 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M28 -57L28 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M42 -57L42 -72\" stroke=\"#fff2ce\" stroke-width=\"3\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /></g><rect x=\"-57\" y=\"-57\" width=\"114\" height=\"114\" rx=\"6\" stroke=\"#ff9358\" stroke-width=\"2.1\" fill=\"url(#hatched)\"/><rect x=\"-46\" y=\"-46\" width=\"92\" height=\"92\" rx=\"1\" stroke=\"#ff9358\" stroke-width=\"2.1\" fill=\"#092f40\"/><text x=\"0\" y=\"12\" text-anchor=\"middle\" fill=\"#fff2ce\" font-weight=\"600\" font-size=\"40\">AI</text></g><path d=\"M74 214H350M443 216H610V261M399 263V304H199V255\" stroke=\"#ff9358\" stroke-width=\"2.8\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><path d=\"M74 214H350M443 216H610V261M399 263V304H199V255\" pathLength=\"100\" class=\"trace\" stroke=\"#fff2ce\" fill=\"none\" stroke-width=\"4\" style=\"--t:4.5s\"/><text x=\"399\" y=\"373\" text-anchor=\"middle\" fill=\"#ff9358\" font-weight=\"600\" font-size=\"30\">感知　·　计算　·　控制</text></g><g class=\"disappears\"><path d=\"M40 407L760 407\" stroke=\"#46707a\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><circle cx=\"40\" cy=\"407\" r=\"5\" stroke=\"#ff9358\" fill=\"#ff9358\" stroke-width=\"2\"/><text x=\"400\" y=\"470\" text-anchor=\"middle\" fill=\"#fff2ce\" font-weight=\"600\" font-size=\"34\">每接管一个新动作都需要适配</text></g><g class=\"appears\"><path d=\"M40 407L760 407\" stroke=\"#46707a\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\" stroke-linejoin=\"round\" /><circle cx=\"40\" cy=\"407\" r=\"5\" stroke=\"#ff9358\" fill=\"#ff9358\" stroke-width=\"2\"/><text x=\"400\" y=\"470\" text-anchor=\"middle\" fill=\"#ff9358\" font-weight=\"600\" font-size=\"34\">整车控制系统支持持续升级</text></g></g>"}

function blueprintInk(svg,tone){
 if(tone==='dark')return svg
 const palette={'#092f40':'#f9f5e7','#0e3946':'#eff8ff','#46707a':'#a3b9bd','#59b4aa':'#176a7d','#72d4c0':'#0b8184','#ff9358':'#cc540b','#fff2ce':'#14466b'}
 return svg.replace(/#[\da-f]{6}/gi,m=>palette[m]||m)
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
  put(`<svg class="schematic" viewBox="0 0 800 520" role="img" aria-label="${f.title}">${localSvg(blueprintInk(v8charts[f.chart],tone))}</svg>`)
  let touched=false
  const steps=[...host.querySelectorAll('.appears')].slice(0,-1)
  const set=hand(v=>{
   host.style.setProperty('--phase',v);host.dataset.phase=v>=.5?1:0
   if(steps.length>1)steps.forEach((item,j)=>{item.style.opacity=Math.max(0,Math.min(1,v*steps.length-j))})
  },0)
  on(host,'pointerdown',()=>touched=true)
  if(!held)loop(t=>{if(!touched)set((t%7.4)>2.4&&(t%7.4)<6.4?1:0)})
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

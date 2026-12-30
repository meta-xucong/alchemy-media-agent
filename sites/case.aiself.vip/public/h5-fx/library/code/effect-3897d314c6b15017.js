// 双星对决 · 亮色 · AISELF
// 仅依赖本目录中的脚本与素材。页面卸载时调用 destroy()。
;(()=>{
'use strict'
const f={"id":"dual","title":"双星对决","kind":"dual","origin":"campus","hint":"点按任意一条能量带，为双星加速，触发碰撞和冲击波。"}, options=window.FX_SETTINGS, theme=options.theme
const art=k=>options.media[k], siteView=false, solo=true, showroom=false, autoplay=false
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;'), pad=i=>String(i).padStart(2,'0'), many=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const icons={"logo":"M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5","campus":"m2 9 10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7","star":"M11 3c.6 5.6 2.4 8 8 9-5.6.8-7.5 3.1-8 9-.8-5.9-2.5-8.2-8-9 5.5-1 7.2-3.4 8-9Z M19 2v5m-2.5-2.5h5","port":"M2 19q2 2 5 0 2 2 5 0 2 2 5 0 2 2 5 0M5 16 2 11l10-3 10 3-3 5M6 9V5h12v4M12 8v8M10 5V2h4v3","sun":"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19","moon":"M21 14A9 9 0 0 1 10 3 9.1 9.1 0 1 0 21 14Z","pause":"M8 5v14m8-14v14","play":"M6 4l13 8-13 8z","full":"M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6","exit":"M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6","edit":"M14 5l5 5m-16 11 1-6L16 3q1.5-1.5 3 0l2 2q1.5 1.5 0 3L9 20z","prev":"M21 12H3m7-7-7 7 7 7","next":"M3 12h18M14 5l7 7-7 7","menu":"M8 6h13M8 12h13M8 18h13M3 6h.3M3 12h.3M3 18h.3","close":"m5 5 14 14M5 19 19 5","add":"M5 12h14M12 5v14","minus":"M5 12h14","home":"M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16","save":"M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5","load":"M12 15V3m-5 5 5-5 5 5M3 15v5h18v-5","copy":"M8 8h13v13H8zM16 5V3H3v13h2","check":"m4 12 6 6L21 6","zoom":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6m-11-14v6m-3-3h6","reset":"M4 10a8 8 0 1 1 2 8M4 4v6h6","eye":"M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0","down":"m5 9 7 7 7-7","magic":"m4 20 12-12 2 2L6 22ZM12 4V1M3 12h3M5 4l2 2m11 10 2 2M20 1v5m-2.5-2.5h5","pointer":"m4 3 6 18 3-8 8-3Z M14 14l6 6","book":"M12 6Q8 3 2 5V19Q8 17 12 20Q16 17 22 19V5Q16 3 12 6V20","codeBox":"M7 6 1 12l6 6m10-12 6 6-6 6M14 3l-4 18"}, icon=(key,cls='')=>`<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${key==='pause'?3:1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key]}"/></svg>`
document.documentElement.dataset.theme=theme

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
  const duel=f.kind==='dual'
  put(canvas+(duel?many(2,i=>`<div class="duelFlow" style="top:${30+i*39}%"><i></i><b data-sun></b><i></i></div>`):many(5,i=>`<i class="sunDot" data-sun style="left:${10+i*19}%;top:${[68,58,52,44,36][i]}%;width:${[5,6.2,7.1,8.4,11][i]}%"></i>`))+bursts)
  let stage
  function play(){stage?.dispose();stage=FX.entrySky(host,q('canvas'),{night,duel,still:held})}
  play()
  attach(()=>stage.dispose(),v=>stage.pause(v))
  const stars=[...host.querySelectorAll('[data-sun]')]
  const layer=document.createElement('canvas')
  layer.className='collisionLight';host.append(layer)
  let box,time=0,last=duel?-.05:-8,spot=0
  sized(layer,(g,w,h)=>{box={g,w,h}})
  const beam=(g,x,y,r,col,power)=>{
   if(power<=0||r<=0)return
   g.globalAlpha=Math.min(1,power)
   const light=g.createRadialGradient(x,y,0,x,y,r)
   light.addColorStop(0,'#ffffff');light.addColorStop(.075,col);light.addColorStop(.38,col+'72');light.addColorStop(1,col+'00')
   g.fillStyle=light;g.fillRect(x-r,y-r,2*r,2*r)
  }
  loop(t=>{
   time=t
   if(!box)return
   const {g,w,h}=box
   g.clearRect(0,0,w,h)
   g.save();g.globalCompositeOperation=night?'lighter':'source-over'
   if(duel&&t-last>4.55){last=t;spot=1-spot}
   const age=t-last
   if(age>2.5){g.restore();return}
   const cx=duel?.5*w:(.10+spot*.19)*w,cy=(duel?.30+spot*.39:[.68,.58,.52,.44,.36][spot])*h
   const u=duel?age-.92:age
   if(duel&&u<.27){
    for(const s of [-1,1]){
     const col=s<0?'#1dbfff':'#ffae42'
     for(let j=18;j>=0;j--){
      const v=Math.max(0,Math.min(1,(age-j*.014)/.92))
      const x=cx+s*w*.41*(1-v**1.86),y=cy+Math.sin(v*Math.PI*2)*h*.05*s
      const q=1-j/19
      beam(g,x,y,w*(j===0?.057:.019*q),col,q*Math.min(1,v*8)*Math.min(1,(.27-u)*5))
     }
    }
   }
   if(u>=0&&u<1.58){
    const a=Math.pow(1-u/1.58,2),v=1-Math.exp(-u*3.3)
    const main=duel||spot===4?'#ffbd64':'#62bbff'
    beam(g,cx,cy,w*(duel?.25:.15),main,Math.exp(-u*5)*.92)
    g.save();g.translate(cx,cy);g.scale(1,.042);beam(g,0,0,w*.52,main,a);g.restore()
    for(let j=0;j<3;j++){
     const radius=(duel?.24:.13)*w*(.18+v*(1-j*.19))
     g.beginPath();g.ellipse(cx,cy,radius,radius*(duel?.52:.93),-.2+j*.26,0,Math.PI*2)
     g.globalAlpha=a*(.63-j*.12);g.lineWidth=Math.max(1,w*.002*a);g.strokeStyle=j===1?'#85edff':main;g.stroke()
    }
    for(let j=0;j<100;j++){
     const rad=2.39996*j,dist=(.03+v*(.047+((j*53)%103)*.00195))*w
     const x=Math.cos(rad)*dist,y=Math.sin(rad)*dist*(duel?.61:.93)
     g.strokeStyle=j%2?'#fff6d7':'#92d4ff';g.lineWidth=w*.00135
     g.globalAlpha=a*(.4+.6*Math.abs(Math.sin(j+t*7)))
     g.beginPath();g.moveTo(cx+x,cy+y);g.lineTo(cx+x*(1-a*.096),cy+y*(1-a*.096));g.stroke()
    }
   }
   g.restore()
  })
  on(host,'click',e=>{
   if(held)return
   const [x,y]=xy(e)
   if(duel){spot=y<.5?0:1;last=time;play();return}
   const i=stars.findIndex(n=>{const b=n.getBoundingClientRect();return Math.hypot(e.clientX-b.x-b.width/2,e.clientY-b.y-b.height/2)<Math.max(22,b.width*.9)})
   if(i===-1){last=-8;play()}else{spot=i;last=time}
  })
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

// 流光数据柱 · 亮色 · AISELF
// 仅依赖本目录中的脚本与素材。页面卸载时调用 destroy()。
;(()=>{
'use strict'
const f={"id":"meter","title":"流光数据柱","kind":"meter","origin":"star","hint":"点选柱体聚焦数值，点空白对比首尾。右上角可切换横条图。"}, options=window.FX_SETTINGS, theme=options.theme
const art=k=>options.media[k], siteView=false, solo=true, showroom=false, autoplay=false
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;'), pad=i=>String(i).padStart(2,'0'), many=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const icons={"logo":"M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5","campus":"m2 9 10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7","star":"M11 3c.6 5.6 2.4 8 8 9-5.6.8-7.5 3.1-8 9-.8-5.9-2.5-8.2-8-9 5.5-1 7.2-3.4 8-9Z M19 2v5m-2.5-2.5h5","port":"M2 19q2 2 5 0 2 2 5 0 2 2 5 0 2 2 5 0M5 16 2 11l10-3 10 3-3 5M6 9V5h12v4M12 8v8M10 5V2h4v3","sun":"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19","moon":"M21 14A9 9 0 0 1 10 3 9.1 9.1 0 1 0 21 14Z","pause":"M8 5v14m8-14v14","play":"M6 4l13 8-13 8z","full":"M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6","exit":"M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6","edit":"M14 5l5 5m-16 11 1-6L16 3q1.5-1.5 3 0l2 2q1.5 1.5 0 3L9 20z","prev":"M21 12H3m7-7-7 7 7 7","next":"M3 12h18M14 5l7 7-7 7","menu":"M8 6h13M8 12h13M8 18h13M3 6h.3M3 12h.3M3 18h.3","close":"m5 5 14 14M5 19 19 5","add":"M5 12h14M12 5v14","minus":"M5 12h14","home":"M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16","save":"M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5","load":"M12 15V3m-5 5 5-5 5 5M3 15v5h18v-5","copy":"M8 8h13v13H8zM16 5V3H3v13h2","check":"m4 12 6 6L21 6","zoom":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6m-11-14v6m-3-3h6","reset":"M4 10a8 8 0 1 1 2 8M4 4v6h6","eye":"M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0","down":"m5 9 7 7 7-7","magic":"m4 20 12-12 2 2L6 22ZM12 4V1M3 12h3M5 4l2 2m11 10 2 2M20 1v5m-2.5-2.5h5","pointer":"m4 3 6 18 3-8 8-3Z M14 14l6 6","book":"M12 6Q8 3 2 5V19Q8 17 12 20Q16 17 22 19V5Q16 3 12 6V20","codeBox":"M7 6 1 12l6 6m10-12 6 6-6 6M14 3l-4 18"}, icon=(key,cls='')=>`<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${key==='pause'?3:1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key]}"/></svg>`
document.documentElement.dataset.theme=theme

// Composited light over real matte plates. No deformation of the scene.

const pi=Math.PI, tau=pi*2, cobalt='#7cbdff',amber='#ffd18a',white='#fffbeb'
const frac=x=>x-Math.floor(x),curve=(a,b,c,p)=>a*(1-p)**2+2*b*p*(1-p)+c*p*p,rand=n=>frac(Math.sin(n*421.77+1.14)*28137)
const allNodes=Array.from({length:12},(_,i)=>{const u=i<6?5-i:i-6;return [500+(i<6?-1:1)*(44+u*80),293-62*(1-(u/5)**1.7)]})
// x, y: local light origin chosen for the illustrated action.
const cues={
 ch01:[494,99,'tracks'],ch02:[537,147,'spark'],ch03:[512,180,'rift'],ch04:[440,282,'whirl'],ch05:[530,173,'spark'],ch06:[529,174,'ports'],
 ch07:[488,193,'scan'],ch08:[477,170,'lens'],ch09:[451,184,'rise'],ch10:[492,159,'sweep'],ch11:[500,176,'lens'],ch12:[515,179,'spark'],
 agent:[502,142,'task'],power:[562,185,'tracks'],factory:[450,164,'spark'],lab:[522,185,'spark'],tesla:[516,210,'speed'],vehicle:[520,183,'scan'],transfer:[407,183,'drift'],limit:[515,139,'rise'],wage:[580,137,'sweep'],world:[560,184,'speed'],people:[489,199,'lens'],talent:[449,199,'rise'],live:[495,130,'lens'],loss:[510,177,'spark'],income:[510,169,'drift'],open:[514,173,'sweep'],umbrella:[462,142,'sweep'],studio:[507,121,'drift'],park:[490,187,'speed'],orders:[517,145,'tracks'],deal:[497,149,'spark'],learn:[526,196,'spark'],outcome:[556,132,'lens'],agentgap:[391,148,'sweep'],suit:[493,162,'sweep'],mobile:[496,188,'task'],control:[486,165,'scan'],port:[550,224,'speed'],desktop:[500,156,'task'],opc:[428,205,'drift'],agi:[502,158,'whirl'],cross:[484,190,'ports'],market:[486,188,'ports'],choice:[563,193,'scan'],time:[445,152,'lens'],small:[450,168,'rise'],product:[518,191,'spark'],schedule:[480,165,'lens'],expert:[521,122,'drift'],goal:[515,169,'lens'],connector:[499,159,'spark'],modelPick:[494,167,'sweep'],plan:[534,186,'scan'],build:[518,166,'sweep'],sub:[494,193,'whirl'],feedback:[510,142,'sweep'],account:[445,134,'drift'],cane:[507,172,'scan'],base:[524,210,'rise'],dayTwo:[500,167,'rise'],close:[500,150,'drift']
}
const palette=[amber,cobalt,white,'#9d94ff']
function photon(box,ctx,id,mode='photo',points=nodes){
 const canvas=document.createElement('canvas');canvas.className='photons';canvas.setAttribute('aria-hidden','true');box.append(canvas)
 const d=canvas.getContext('2d',{alpha:true,desynchronized:false})
 let key=0;for(let a of id)key=(key*31+a.charCodeAt(0))%1771
 const globe=mode==='globe',back=mode==='ambient'
 const [cx,cy,fx]=cues[id]||[413+key%135,123+key%87,['drift','sweep','rise','drift','sweep'][key%5]]
 let selected=-1,burst=-10,pressed=false,px=0,py=0,dx=0,dy=0,dead=false,paused=ctx.paused,raf=0,t=paused?3:0,last=0,w=0,h=0,lastDraw=-1
 const zoom=(x,y)=>{dx=x;dy=y}
 const sprites=palette.map((c,i)=>{let z=document.createElement('canvas');z.width=z.height=128;let g=z.getContext('2d'),grad=g.createRadialGradient(64,64,0,64,64,64)
 grad.addColorStop(0,'#fffde9');grad.addColorStop(.042,c+'ec');grad.addColorStop(.2,c+'73');grad.addColorStop(.6,c+'1f');grad.addColorStop(1,c+'00');g.fillStyle=grad;g.fillRect(0,0,128,128);return z})
 function glow(x,y,a,r,s,i=0){if(a<=.003)return;d.globalAlpha=Math.min(a,1);d.drawImage(sprites[i],x-r,y-s,2*r,2*s)}
 function streak(x,y,u,v,r,c,a){d.globalAlpha=a;d.strokeStyle=c;d.lineWidth=r;d.beginPath();d.moveTo(x,y);d.lineTo(u,v);d.stroke()}
 function beacon(x,y,s=1,color=0){
  glow(x,y,.75,28*s,9*s,color);glow(x,y,.67,77*s,2*s,color);glow(x,y,.92,3*s,7*s,2)
 }
 const animLine=(a,b,c,e,f,g,u,col=0,strong=false)=>{
   const pos=p=>[curve(a,c,f,p),curve(b,e,g,p)]
   const [x,y]=pos(u)
   d.strokeStyle=palette[col];d.globalAlpha=strong?.72:.26;d.lineWidth=strong?1.18:.56;d.beginPath();d.moveTo(a,b);d.quadraticCurveTo(c,e,f,g);d.stroke()
   for(let j=0;j<9;j++){const p=u-j*.014;if(p<=0)break;let [x1,y1]=pos(p),[x2,y2]=pos(Math.max(0,p-.015));streak(x1,y1,x2,y2,strong?1.8:1.1,palette[col],(1-j/9)*.94)}
   glow(x,y,.92,strong?18:9,strong?8:4,col)
 }
 function cosmos(t){
  const enter=1-Math.exp(-5*t)*(1+5*t)
  glow(500,148,.66,205,4,0);glow(500,148,.8,65+8*Math.sin(t*2),21,0);glow(500,148,.5+Math.sin(t*1.3)*.25,180,60,0)
  for(let i=0;i<28;i++){
   let phi=(i-14)*.09+Math.cos(t*.23+i*19)*.02
   let r=32+rand(i)*99
   streak(500,148,500+Math.sin(phi)*r,148-Math.cos(phi)*r*.38,.53,i<14?amber:cobalt,.16*(.5+.5*Math.sin(t*.42+i*50)))
  }
  if(id==='dayOne')return
  for(let j=0;j<2;j++){
   const left=j===0
   for(let i=0;i<4;i++){
    let str=i*5.5+Math.sin(t*.44+i)*2
    let sx=left?0:1000
    animLine(sx,215+str,left?191:809,46+str+py*9,500,148,frac(t*(.098+i*.012)+i*.24+.5*j),j,false)
   }
  }
  points.forEach(([x,y],i)=>{
    const a=i<(points===allNodes?6:split())?0:1,on=i===selected,xx=500+(x-500)*enter
    animLine(500,148,(500+xx)*.5+px*6,111+Math.abs(x-500)*.096+py*9,xx,148+(y-148)*enter,frac(t*(.185+(i%4)*.02)+.138*i),a,on)
    glow(x,y,on?1:.55+.18*Math.sin(t*1.7+i*.7),on?49:24,on?16:7,a)
    if(on){beacon(x,y,.92,a);glow(x,y,.53,92,44,a)}
  })
  for(let i=0;i<165;i++){
    let x=rand(i*12+3)*1000,y=163+rand(i+108)*111+.00034*(x-500)**2
    let lum=rand(i)*.9*(.55+.45*Math.sin(t*1.4+i*39))
    glow(x,y,lum,2+lum*3,1.8+lum*1.3,x<500?0:1)
  }
 }
 function lamps(t){
  let amp=1+Math.sin(t*1.47)*.28,active=pressed?1:.63
  let x=cx+px*13,y=cy+py*6
  const val=t-burst
  if(fx==='task'){
   if(id==='agent'&&!pressed){
    glow(553,141,.25,235,106,1);let f=(Math.sin(t*.84)+1)/2;beacon(420+f*263,166+Math.sin(t*2)*23,.34,1)
   }else{
    for(let k=0;k<3;k++)animLine(231,175+k*9,477,48+k*19,826,139+k*12,frac(t*.36+k*.22),k%2,true)
    glow(554,140,.41,310,108,0)
   }
  }else if(fx==='spark'||fx==='rift'){
   if(fx==='rift'){
    animLine(434,330,646,178,394,40,frac(t*.35),0,true);x=504+Math.sin(t*1.7)*64;y=172+Math.cos(t*1.7)*109
   }
   const strength=.69+.21*Math.sin(t*5.12)+.1*Math.sin(t*3.9)
   glow(x,y,strength,108,46);beacon(x,y,strength)
   for(let i=0;i<86;i++){const age=frac(t*(.48+rand(i))+.31*i),ax=rand(i*2)-.5,ay=rand(i*3)*-120,xx=x+ax*age*490,yy=y+ay*age+age*age*175
    streak(xx,yy,xx-ax*9,yy-(ay+350*age)*.011,.45+rand(i),i%5?amber:white,Math.pow(1-age,1.7)*.92)}
  }else if(fx==='scan'||fx==='sweep'){
   const phase=.5-.5*Math.cos(t*(pressed?1.18:.81)+key*.12),a=Math.sin(phase*pi)*active
   if(fx==='scan'){let sy=28+phase*261;glow(x,sy,.5*a,425,5,1);glow(x,sy,.29*a,370,57,1);streak(180,sy,829,sy,.61,cobalt,.52*a)}
   else{glow(84+phase*832,y,.32*a,105,222,0);glow(202+phase*626,y-25,.58*a,112,2,0)}
  }else if(fx==='lens'||fx==='whirl'){
   let spiral=fx==='whirl'
   for(let i=0;i<88;i++){let z=frac(i/88+t*.098),theta=i*2.4+t*1.04,r=spiral?z*305:116+23*Math.cos(i*25)
    let u=Math.cos(theta)*r,v=Math.sin(theta)*r
    let a=spiral?x+u:x+u*1.33,b=spiral?y-z*225+v*.27:y+v*.69
    glow(a,b,Math.min(1,Math.abs(Math.cos(i+.9*t))*.85),4.3,2.7,i%3)}
    beacon(x+126*Math.cos(t*.66),y+76*Math.sin(t*.66),.74)
  }else if(fx==='tracks'||fx==='ports'){
   for(let k=0;k<11;k++){
    let u=(k+.5)*91
    if(fx==='tracks')animLine(u,329,322+(u-325)*.91,227,cx,cy,frac(t*.23+k*.31),k<6?0:1)
    else animLine(549,179,(u+550)/2,17+rand(k)*192,u,212+rand(k+5)*85,frac(t*.22+k*.23),k%2)
   }
  }else if(fx==='speed'){
   for(let k=0;k<21;k++){
    let age=frac(t*(.31+rand(k)*.44)+.133*k),sx=age*1300,sy=224+rand(k+22)*110
    glow(sx,sy,.45,121,1.64,k%3);streak(sx,sy,sx-165,sy,.4,palette[k%3],.22)
   }
  }else if(fx==='rise'){
    for(let j=0;j<41;j++){let v=frac(rand(j)+t*(.06+rand(2*j)*.15)),u=156+rand(j+871)*684
    glow(u,336-v*329,Math.sin(v*pi)*.52,3,16,j%2)}
  }else{glow(x+136*Math.sin(t*.52),y,.24*amp,232,98,0);glow(821-x*.22,y-17,.29*amp,158,80,1)}
  if(pressed){glow(cx,cy,.26,364,153,1)}
  if(val>=0&&val<1.36){
   let tx=170+val*580
   glow(tx,cy,.9*(1-val/1.36),132,266,1);beacon(tx,cy,.77,0)
  }
 }
 function display(){
  if(!w||!h)return;d.setTransform(w/1000,0,0,h/333,0,0);d.clearRect(0,0,1000,333);d.globalCompositeOperation='lighter';d.lineCap='round'
  px+=(dx-px)*.062;py+=(dy-py)*.062
  if(globe)cosmos(t);else if(!back)lamps(t)
  for(let i=0;i<(globe?260:back?42:86);i++){
    let z=rand(i+272),v=frac(rand(i*7)+t*(.005+.023*z)),x=frac(rand(i+8)+t*.002*z)*998+px*23*z,y=(1-v)*(globe?245:358)+py*z*8
    if(!globe&&!back)y+=Math.sin(t*.3+i)*13
    let a=(.31+.48*z)*Math.sin(v*pi)*(.6+.4*Math.cos(i*82+t*1.33))
    if(back)a*=.39
    if(i%4===0){glow(x,y,a,2+z*3,.95+z*2,i%3)}
    else{d.globalAlpha=a;d.fillStyle=palette[(i+key)%3];d.fillRect(x,y,.44+.89*z,.3+.75*z)}
  }
  if(back){
   const u=key%2?84:928
   glow(u,141,.17+.055*Math.sin(t*.9),238,248,key%2)
   for(let i=0;i<6;i++)glow(13+974*frac(t*.056+i*.17),328-i*.53,.46,72,1.4,i%2)
  }
 }
 function resize(){
  const r=canvas.getBoundingClientRect(),k=Math.min(1.6,window.devicePixelRatio||1)
  if(r.width===0||!r.height)return
  let a=Math.round(Math.min(2048,r.width*k)),b=Math.round(Math.min(1030,r.height*k))
  if(a!==w||b!==h){canvas.width=w=a;canvas.height=h=b;display()}
 }
 function run(ms){raf=0;if(dead||paused||document.hidden)return
   if(last)t+=Math.min(.07,(ms-last)/1000);last=ms
   if(t-lastDraw>=(back?.05:.029)){display();lastDraw=t}
   raf=requestAnimationFrame(run)
 }
 function sync(){cancelAnimationFrame(raf);if(dead)return;last=0;if(!paused&&!document.hidden)raf=requestAnimationFrame(run)}
 const observer=new ResizeObserver(resize);observer.observe(box);resize();sync();document.addEventListener('visibilitychange',sync)
 function dispose(){dead=true;cancelAnimationFrame(raf);observer.disconnect();document.removeEventListener('visibilitychange',sync)}
 dispose.pause=v=>{paused=v;sync()};ctx.clean.push(dispose)
 return {zoom,light(i){selected=i;if(paused)display()},activate(v){pressed=v;burst=t;if(paused){burst=-10;display()}}}
}

cues.meter=[500,164,'rise']

const v9plates={"agent":["handoff",0,1],"agentOn":["handoff",1,1],"deal":["enterprise",1,3],"talks":["change9",1,3],"ledger":["change9",5,3],"build":["make9",1,3],"subscribe":["sales",2,3],"desktop":["sales",3,3],"small":["product9",2,3],"rival":["change9",4,3],"speed":["numbers",3,3],"ada":["numbers",1,3]},fxPlate=code=>{
 const [sheet,j,n]=v9plates[code]
 return `<span class="plate" style="--n:${n};--x:${j%n};--y:${Math.floor(j/n)}"><img draggable="false" src="${art('fx-'+sheet)}" alt=""></span>`
}

function liveGraph(host,glow,on){
 const values=options.values,max=Math.max(...values)
 let selected=-1,vertical=true
 host.insertAdjacentHTML('beforeend',`<div class="meterTint"></div><div class="liveColumns paceChart"></div>
 <button type="button" class="meterMode" aria-label="切换为横条图"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 4h10 M3 10h15 M3 16h7" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/></svg><span>横条</span></button>`)
 const holder=host.querySelector('.liveColumns'),toggle=host.querySelector('.meterMode'),mode=toggle.querySelector('span')
 function build(){
  const chart=values.map((n,i)=>{
   const label='ABCDE'[i]
   const glass=`<span class="paceGlass"><b>${n}</b>
    <svg class="paceRay" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path d="M0 100V2Q0 0 3 0H100" pathLength="100" fill="none" vector-effect="non-scaling-stroke" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"/></svg>
    <i aria-hidden="true"></i><em aria-hidden="true"></em></span><small>${label}</small>`
   return `<button type="button" class="${vertical?'paceColumn':'barRow'}" data-bar="${i}" aria-label="${label} ${n}" style="--k:${i};--bar:${n/max*80}%;--pc:${100*n/max}%;--dt:${i*.09}s">${vertical?glass:`<small>${label}</small><span><i></i></span><strong>${n}</strong>`}</button>`
  }).join('')
  holder.innerHTML=`<div class="${vertical?'pacePlot':'horizontalBars'}">${chart}</div>`
  mode.textContent=vertical?'横条':'竖柱'
  toggle.setAttribute('aria-label','切换为'+mode.textContent+'图')
  toggle.querySelector('svg').style.transform=vertical?'':'rotate(-90deg)'
  host.dataset.layout=vertical?'columns':'rows'
  update()
 }
 function update(){
  holder.querySelectorAll('[data-bar]').forEach((b,j)=>{
   const hit=selected===j||selected===6&&(j===0||j===4)
   b.classList.toggle('muted',selected!==-1&&!hit)
   b.setAttribute('aria-pressed',String(hit))
  })
  glow.activate(selected!==-1)
 }
 on(host,'click',e=>{
  if(e.target.closest('.meterMode')){vertical=!vertical;build();return}
  const bar=e.target.closest('[data-bar]')
  const bt=vertical&&e.detail&&!e.target.closest('.paceGlass,small')?null:bar
  const i=bt?+bt.dataset.bar:6
  selected=selected===i?-1:i;update()
 })
 build()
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
  put(night?fxPlate('speed'):'<div class="graphPaper"></div>')
  liveGraph(host,light(host,'meter','photo'),on)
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

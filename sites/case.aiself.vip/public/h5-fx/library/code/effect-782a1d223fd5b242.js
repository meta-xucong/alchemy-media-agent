// 流动鎏金 · 暗色 · AISELF
// 仅依赖本目录中的脚本与素材。页面卸载时调用 destroy()。
;(()=>{
'use strict'
const f={"id":"foil","title":"流动鎏金","kind":"foil","origin":"campus","hint":"点画面切换纯背景，再点重播金句。鎏金光带每 24 秒循环一次。"}, options=window.FX_SETTINGS, theme=options.theme
const art=k=>options.media[k], siteView=false, solo=true, showroom=false, autoplay=false
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;'), pad=i=>String(i).padStart(2,'0'), many=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const icons={"logo":"M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5","campus":"m2 9 10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7","star":"M11 3c.6 5.6 2.4 8 8 9-5.6.8-7.5 3.1-8 9-.8-5.9-2.5-8.2-8-9 5.5-1 7.2-3.4 8-9Z M19 2v5m-2.5-2.5h5","port":"M2 19q2 2 5 0 2 2 5 0 2 2 5 0 2 2 5 0M5 16 2 11l10-3 10 3-3 5M6 9V5h12v4M12 8v8M10 5V2h4v3","sun":"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19","moon":"M21 14A9 9 0 0 1 10 3 9.1 9.1 0 1 0 21 14Z","pause":"M8 5v14m8-14v14","play":"M6 4l13 8-13 8z","full":"M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6","exit":"M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6","edit":"M14 5l5 5m-16 11 1-6L16 3q1.5-1.5 3 0l2 2q1.5 1.5 0 3L9 20z","prev":"M21 12H3m7-7-7 7 7 7","next":"M3 12h18M14 5l7 7-7 7","menu":"M8 6h13M8 12h13M8 18h13M3 6h.3M3 12h.3M3 18h.3","close":"m5 5 14 14M5 19 19 5","add":"M5 12h14M12 5v14","minus":"M5 12h14","home":"M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16","save":"M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5","load":"M12 15V3m-5 5 5-5 5 5M3 15v5h18v-5","copy":"M8 8h13v13H8zM16 5V3H3v13h2","check":"m4 12 6 6L21 6","zoom":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6m-11-14v6m-3-3h6","reset":"M4 10a8 8 0 1 1 2 8M4 4v6h6","eye":"M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0","down":"m5 9 7 7 7-7","magic":"m4 20 12-12 2 2L6 22ZM12 4V1M3 12h3M5 4l2 2m11 10 2 2M20 1v5m-2.5-2.5h5","pointer":"m4 3 6 18 3-8 8-3Z M14 14l6 6","book":"M12 6Q8 3 2 5V19Q8 17 12 20Q16 17 22 19V5Q16 3 12 6V20","codeBox":"M7 6 1 12l6 6m10-12 6 6-6 6M14 3l-4 18"}, icon=(key,cls='')=>`<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${key==='pause'?3:1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key]}"/></svg>`
document.documentElement.dataset.theme=theme

const cfg={foilOnly:options.backgroundOnly},content={鎏金:options.quote}
const foilDefault=["演讲设计","现场验证","同一场演讲，两次检验","试讲时，看自己","能不能讲清楚","散场后，看听众","能不能讲给别人听"],foilMax=[8,8,20,10,10,10,10]

// 大学生版第 14 页 · 由「鎏金取材.cjs」提取。两块画布由宿主统一计时。
const foilPainter=(()=>{
function rimPoint(t,d,w,h){
 const k=1-t,wide=w>=h
 const x=-.085*k*k*k+3*k*k*t*(.042+d*.067)+3*k*t*t*(.182+d*.22)+t*t*t*.82
 const y=(.94+d*.1)*k*k*k+3*k*k*t*(.06+d*.052)+3*k*t*t*(.25+d*.09)-t*t*t*.157
 return [x*w,y*h*(wide?.83:.66)]
}

const clamp=t=>Math.max(0,Math.min(1,t))
const smooth=t=>{t=clamp(t);return t*t*(3-2*t)}
const lerp=(a,b,t)=>a+(b-a)*t
const tau=2*Math.PI

// Sample the strokes of each line in the actual display font. The HTML remains
// stationary and legible as sparks leave its gold strokes and form the teal ones.
function glyphPoints(el,random,count,localBox){
 const box=localBox(el),style=getComputedStyle(el)
 const stamp=document.createElement('canvas'),n=el.children.length
 stamp.width=64*n;stamp.height=76
 const ink=stamp.getContext('2d',{willReadFrequently:true})
 ink.font=style.fontWeight+' 61px '+style.fontFamily
 ink.textAlign='center';ink.textBaseline='middle'
 for(let i=0;i<n;i++)ink.fillText(el.children[i].textContent,i*64+32,38)
 const mask=ink.getImageData(0,0,stamp.width,stamp.height).data,points=[]
 for(let i=0;i<count*20&&points.length<count;i++){
  const x=random(),y=random()
  if(mask[(Math.floor(y*stamp.height)*stamp.width+Math.floor(x*stamp.width))*4+3]>120)
   points.push([box.left+x*box.width,box.top+y*box.height,x])
 }
 return {box,points}
}

function playTurn(node,dark){
 const ctx=node.getContext('2d')
 if(!ctx)return
 const scope=node.parentElement
 const gold=dark?'#ffb944':'#cd5300',ice=dark?'#60ffeb':'#008c9f',white=dark?'#fffcdf':'#ffffff'
 let w,h,u
 let points=[],job,pay,brush,lead,stars=[],trace=[]
 const seed=()=>{
  let s=22553
  return ()=>((s=(Math.imul(1664525,s)+1013904223)>>>0)/4294967296)
 }
 function setup(){
  w=node.clientWidth;h=node.clientHeight
  if(!w||!h)return
  const ratio=Math.min(devicePixelRatio||1,1.65,2650/Math.max(w,h))
  node.width=Math.round(w*ratio);node.height=Math.round(h*ratio)
  ctx.setTransform(ratio,0,0,ratio,0,0)
  u=Math.max(.48,Math.min(w/1280,h/710))
  const random=seed(),n=w<710?490:1050
  const rect=node.getBoundingClientRect()
  if(!(rect.width&&rect.height))return
  const localBox=el=>{
   const b=el.getBoundingClientRect(),sx=w/rect.width,sy=h/rect.height
   return {left:(b.left-rect.left)*sx,top:(b.top-rect.top)*sy,bottom:(b.bottom-rect.top)*sy,width:b.width*sx,height:b.height*sy}
  }
  const sample=q=>glyphPoints(scope.querySelector(q),random,n,localBox)
  const a=sample('.jcJob strong'),b=sample('.jcPay strong')
  job=a.box;pay=b.box
  lead=localBox(scope.querySelector('.jcOpening'))
  brush=localBox(scope.querySelector('.jcPay svg'))
  // A little tangential motion turns a straight crossfade into a flowing arc.
  const order=b.points.sort((x,y)=>x[2]-y[2])
  points=a.points.sort((x,y)=>x[2]-y[2]).slice(0,order.length).map(([ax,ay,x],i)=>{
   const [bx,by]=order[i],j=random(),side=random()-.5
   return {ax,ay,bx,by,start:1.18+.38*x+j*.26,
    dx:side*pay.width*.46+(w>h?(1-x)*w*.035:0),
    dy:(random()-.46)*pay.height*1.05,
    bend:random()*.85+.15,life:.83+random()*.24,sz:u*(.6+random()*1.5)}
  })
  stars=Array.from({length:w<710?38:96},(_,i)=>[random(),random(),random(),i%2])
  trace=Array.from({length:w<710?48:92},()=>[random(),random(),random(),random()])
 }
 function flare(x,y,r,col,a=1,scale=1){
  if(a<=0||r<=0)return
  ctx.save();ctx.translate(x,y)
  ctx.globalAlpha=clamp(a)
  const g=ctx.createRadialGradient(0,0,0,0,0,r)
  g.addColorStop(0,white);g.addColorStop(.04,col);g.addColorStop(.25,col+'53');g.addColorStop(1,col+'00')
  ctx.fillStyle=g;ctx.fillRect(-r,-r,2*r,2*r)
  ctx.scale(scale,1)
  ctx.fillStyle=dark?'#fffcee':col
  ctx.beginPath()
  for(let i=0;i<8;i++){
   const d=r*(i%2?.018:i%4?.41:1.3)
   ctx.lineTo(d*Math.cos(i*tau/8),d*Math.sin(i*tau/8))
  }
  ctx.fill();ctx.restore()
 }
 function comet(t,side,d,delay,duration){
  const p=clamp((t-delay)/duration)
  if(!p||p===1)return
  const opacity=Math.sin(p*Math.PI)**.6
  const pos=v=>rimPoint(.85-.71*v,d,w,h)
  const color=side?ice:gold
  ctx.save()
  if(side){ctx.translate(w,h);ctx.rotate(Math.PI)}
  for(let i=0;i<26;i++){
   const a=pos(p-.010*i),b=pos(p-.010*(i+1))
   ctx.globalAlpha=(1-i/26)**2*opacity*.95
   ctx.lineWidth=(d===.06?2.7:1.4)*u;ctx.lineCap='round';ctx.strokeStyle=color
   ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.stroke()
  }
  flare(...pos(p),(d===.06?32:16)*u,color,opacity,.8)
  ctx.restore()
 }
 function sparks(t){
  for(let i=0;i<points.length;i++){
   const v=points[i],p=(t-v.start)/v.life
   if(p<0||p>=1)continue
   const f=smooth(p),k=Math.sin(Math.PI*p)
   const x=lerp(v.ax,v.bx,f)+v.dx*k*(1-.23*Math.sin(tau*p+v.bend*8))
   const y=lerp(v.ay,v.by,f)+v.dy*k*Math.cos(Math.PI*p)
   const c=p<.41?gold:p<.59?white:ice,a=(dark?.97:.78)*Math.min(1,p*8,(1-p)*9)
   const r=v.sz*(.72+k*.55)
   if(i%23===0)flare(x,y,r*4.4,c,a*.94,.45)
   else{
    ctx.globalAlpha=a;ctx.fillStyle=c
    ctx.fillRect(x,y,r,Math.max(1,r*1.55))
   }
  }
 }
 function underline(t){
  const p=clamp((t-2.81)/.58),fall=clamp((t-3.39)/.82)
  if(!p||fall===1)return
  const x=brush.left+brush.width*(.009+.977*p),y=brush.top+brush.height*(.7-1.35*p+1.02*p*p)
  if(p<1)flare(x,y,39*u,gold,Math.min(1,p*8),1.8)
  else flare(x,y,59*u,ice,(1-fall)**2,1.7)
  for(const [v,a,k,s] of trace){
   const age=(t-2.81-.58*v)/(.32+s*.65)
   if(age<=0||age>1)continue
   const xn=brush.left+brush.width*(.01+.975*v)+age*(a-.4)*u*98
   const yn=brush.top+brush.height*(.7-1.35*v+1.02*v*v)+age*((k-.21)*64+26*age)*u
   ctx.globalAlpha=(1-age)*(1-fall)
   ctx.fillStyle=k>.35?gold:ice
   ctx.fillRect(xn,yn,1.9*u,1.9*u)
  }
 }
 function render(t){
  ctx.clearRect(0,0,w,h)
  ctx.globalCompositeOperation=dark?'lighter':'source-over'
  for(const [x,y,z,side] of stars){
   if(x>.12&&x<.88&&y>.17&&y<.8)continue
   const a=Math.max(0,Math.sin(t*2.4+19*z))**5
   flare(w*x,h*y-(side?1:-1)*u*t*(3+z*5),u*(7+z*12),side?ice:gold,a*.69,.65)
  }
  for(let j=0;j<2;j++){
   comet(t,j,.06,j*1.25,1.9)
   comet(t,j,-.27,j*1.25+.17,1.67)
   comet(t,j,.48,j*1.25+.27,1.88)
  }
  const arc=(box,at,duration,color,diameter)=>{
   const p=(t-at)/duration
   if(p>0&&p<1)flare(box.left+p*box.width,box.bottom-.06*box.height,diameter*u,color,Math.sin(p*Math.PI)**.6,1.55)
  }
  arc(lead,.19,.69,ice,24)
  arc(job,.91,.83,gold,37)
  if(t>1.15&&t<2.92)sparks(t)
  arc(pay,2.22,.63,ice,42)
  underline(t)
 }

 return {resize:setup,draw:render}
}
const turn=Math.PI*2
const wrap=v=>v-Math.floor(v)
const count=84
const amber=['#a0511b','#ef891e','#ffd26e','#fff1bf','#fffde3']
const jade=['#0c567d','#08bbc7','#3de5de','#b0fff2','#f3fffa']
const copper=['#fee39c','#c58535','#a24b0b','#e39124','#fff9eb']
const lagoon=['#afdada','#258695','#007583','#12aba7','#ffffff']

// Two rotating bands of parallel threads share the original corner path.
// The normal and signed width define a fold, so opposite edges really cross.
function guide(w,h,side){
 return Array.from({length:count+1},(_,i)=>{
  const t=.055+.945*i/count
  const [x,y]=rimPoint(t,0,w,h)
  const [a,b]=rimPoint(t+.001,0,w,h)
  const length=Math.hypot(a-x,b-y)
  // Keep the lower fold below the baseline of the long second line.
  const corner=Math.exp(-(((t-.33)/.19)**2))
  const lower=side&&w>h
  const tuck=(lower?.071:.011)*h*corner
  return {t,x:x-(lower?.019*w*corner:0),y:y-tuck,nx:(y-b)/length,ny:(a-x)/length}
 })
}

function fold(points,phase,u,lane){
 const p=phase*(lane?2:3)+lane*2.9
 return points.map(({t,x,y,nx,ny})=>{
  const bend=9.2*t+p
  const mid=u*((lane?-11:4)+Math.sin(bend)*(lane?22:14)+5*Math.sin(19*t+phase*4))
  const twist=10.3*t+phase*(lane?3:2)+lane*1.1
  const depth=u*((lane?11:20)*Math.cos(twist)+3*Math.sin(bend))
  const bow=u*(lane?4:8)*Math.sin(twist)
  return [x+nx*mid,y+ny*mid,nx*depth,ny*depth,nx*bow,ny*bow]
 })
}

function along(line,t,d){
 const i=t*count,j=Math.floor(i),a=line[j],b=line[Math.min(count,j+1)],f=i-j,m=1-d*d
 return [0,1].map(k=>a[k]*(1-f)+b[k]*f+(a[k+2]*(1-f)+b[k+2]*f)*d+(a[k+4]*(1-f)+b[k+4]*f)*m)
}

function stroke(ctx,line,d,width,paint,alpha,first=0,last=count){
 const m=1-d*d
 ctx.lineWidth=width;ctx.strokeStyle=paint;ctx.globalAlpha=alpha
 ctx.beginPath()
 for(let i=first;i<=last;i++){
  const v=line[i]
  ctx.lineTo(v[0]+v[2]*d+v[4]*m,v[1]+v[3]*d+v[5]*m)
 }
 ctx.stroke()
}

// A reflection sweeps along the silk; edge threads catch a sharper highlight.
const rgbTable=new Map([amber,jade,copper,lagoon].map(ramp=>[ramp,
 ramp.map(hex=>[1,3,5].map(j=>parseInt(hex.slice(j,j+2),16)))]))
function metal(ctx,w,h,phase,colors,edge){
 const ramp=rgbTable.get(colors)
 const g=ctx.createLinearGradient(-.06*w,.44*h,.57*w,-.05*h)
 for(let i=0;i<=24;i++){
  const x=i/24
  const light=.5+.5*Math.cos(x*turn*1.88+phase*4)
  const shine=Math.pow(light,4)
  const k=edge?1+light+shine*2:.12+1.5*light+1.55*shine
  const a=Math.min(3,Math.floor(k)),m=k-a
  const rgb=ramp[a].map((base,j)=>Math.round(base+(ramp[a+1][j]-base)*m))
  g.addColorStop(x,'rgb('+rgb.join(',')+')')
 }
 return g
}

function flare(ctx,x,y,r,tint,strength){
 if(strength<.025)return
 const g=ctx.createRadialGradient(x,y,0,x,y,r)
 g.addColorStop(0,'#ffffed');g.addColorStop(.09,tint);g.addColorStop(.32,tint+'57');g.addColorStop(1,tint+'00')
 ctx.fillStyle=g;ctx.globalAlpha=strength;ctx.fillRect(x-r,y-r,2*r,2*r)
 ctx.fillStyle='#fffce8';ctx.beginPath()
 for(let j=0;j<8;j++){
  const theta=j*turn/8,size=r*(j%2?.04:j%4?.73:1.2)
  ctx.lineTo(x+size*Math.cos(theta),y+size*Math.sin(theta))
 }
 ctx.fill()
}

function strand(ctx,w,h,u,rail,phase,lane,colors,dark,dust){
 const line=fold(rail,phase,u,lane),power=lane?.69:1
 const field=metal(ctx,w,h,phase+lane*.31,colors,false)
 const hem=metal(ctx,w,h,phase+lane*.31,colors,true)
 ctx.globalCompositeOperation=dark?'lighter':'source-over'
 for(const width of [54,28,13])stroke(ctx,line,0,width*u,field,.042*power)
 const n=lane?15:25
 for(let j=0;j<=n;j++){
  const d=Math.sin((j/n-.5)*Math.PI*.85),edge=!j||j===n
  const intensity=edge?.82:(.19+.17*Math.cos(j*3.68)**2)
  stroke(ctx,line,d,edge?1.26*u:Math.max(.53,.76*u),edge?hem:field,intensity*power)
 }
 for(const d of [-1.55,1.49])stroke(ctx,line,d,Math.max(.56,u*.68),hem,.41*power)
 // A bright crest rolls over the hem, followed by thinner, scattered gold.
 for(const [k,d] of [[0,-.97],[1,.97]]){
  const at=wrap(.66+k*.48+lane*.24-phase/turn*(k?3:4))
  const lo=Math.max(0,at-.115),hi=Math.min(1,at+.13)
  const [x,y]=along(line,at,d),a=along(line,lo,d),b=along(line,hi,d)
  const g=ctx.createLinearGradient(...a,...b)
  g.addColorStop(0,colors[2]+'00');g.addColorStop(.47,colors[4]);g.addColorStop(1,colors[2]+'00')
  for(const width of [14,5,1.6])stroke(ctx,line,d,width*u,g,power*(width>5?.08:width>2?.24:.92),Math.floor(lo*count),Math.ceil(hi*count))
  flare(ctx,x,y,(k?11:17)*u,colors[2],power*(.7+.28*Math.sin(phase*9+k)))
 }
 for(const [offset,speed,d,gap,size,delay] of dust){
  const t=wrap(offset-phase/turn*speed),pulse=.5+.5*Math.sin(phase*speed*3+delay)
  const [x,y]=along(line,t,d),yy=y+gap*u*(.93+.18*Math.cos(phase*3+delay))
  if(x<-20||yy<-20||x>w||yy>h)continue
  const r=u*(.42+size*1.34)
  ctx.fillStyle=colors[size>.8?4:2];ctx.globalAlpha=(.16+.79*pulse)*power*Math.min(1,12*t,12*(1-t))
  ctx.beginPath();ctx.arc(x,yy,r,0,turn);ctx.fill()
  if(size>.93)flare(ctx,x,yy,u*(3.8+5*pulse),colors[2],pulse**3*.88*Math.min(1,12*t,12*(1-t)))
 }
}

// The entry sequence ends after 4.65 seconds. The border has its own
// seamless 24 second clock and releases all work on pause or navigation.
function paintRims(canvas,dark){
 const ctx=canvas.getContext('2d')
 if(!ctx)return
 let w,h,u,rails
 let state=83912
 const rand=()=>((state=(Math.imul(1664525,state)+1013904223)>>>0)/4294967296)
 const dust=Array.from({length:4},(_,i)=>Array.from({length:i%2?72:136},()=>
  [rand(),1+Math.floor(rand()*4),rand()*2-1,(rand()-.5)*(10+rand()**2*79),rand()**4,rand()*turn]))
 const stars=Array.from({length:155},()=>[rand(),rand(),rand(),rand()*turn])
 function draw(seconds){
  if(!w||!h)return
  const phase=(seconds%24)/24*turn
  ctx.clearRect(0,0,w,h)
  ctx.lineJoin='round';ctx.lineCap='round'
  for(const [x,y,size,k] of stars){
   if(Math.abs(x-.5)<.365&&Math.abs(y-.5)<.33)continue
   const hue=(x+y<.9?(dark?amber:copper):(dark?jade:lagoon))[2]
   const a=.31+.25*Math.cos(k+phase*3)
   ctx.fillStyle=hue;ctx.globalAlpha=a
   ctx.beginPath();ctx.arc(w*x,h*y,(.45+size)*u,0,turn);ctx.fill()
   if(size>.93)flare(ctx,w*x,h*y,u*12,hue,a*a*1.7)
  }
  for(let side=0;side<2;side++){
   ctx.save()
   if(side){ctx.translate(w,h);ctx.rotate(Math.PI)}
   const main=side?(dark?jade:lagoon):(dark?amber:copper)
   const p=phase+side*1.29
   strand(ctx,w,h,u,rails[side],p,1,dark?amber:copper,dark,dust[side*2+1])
   strand(ctx,w,h,u,rails[side],p,0,main,dark,dust[side*2])
   ctx.restore()
  }
 }
 function resize(){
  w=canvas.clientWidth;h=canvas.clientHeight
  if(!w||!h)return
  const ratio=Math.min(window.devicePixelRatio||1,2,2560/Math.max(w,h))
  canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio)
  ctx.setTransform(ratio,0,0,ratio,0,0)
  u=Math.max(.42,w>h?Math.min(w/1250,h/720):Math.min(w/800,h/1080))
  rails=[guide(w,h,0),guide(w,h,1)]

 }

 return {resize,draw}
}
return {paintRims,playTurn}
})()

function validFoil(v){
  return Array.isArray(v)&&v.length===7&&v.every((s,i)=>typeof s==='string'&&s.trim()&&s.length<=foilMax[i])
 }

function foilCopy(){return validFoil(content.鎏金)?content.鎏金:foilDefault}

function foilMarkup(tone){
  const [series,chapter,lead,top,a,lower,b]=foilCopy()
  const line=(label,focus,mode)=>{
   const cut=label.search(/[，、：,。]/)+1||label.length
   const brush=mode==='jcPay'?`<svg viewBox="0 0 810 37" preserveAspectRatio="none" aria-hidden="true"><path d="M7 26 Q348 -1 798 14" pathLength="1"/><path d="M797 14 Q492 6 94 29" pathLength="1"/></svg>`:''
   return `<span class="jcLine ${mode}"><span class="jcClause"><span>${esc(label.slice(0,cut))}</span></span><span class="jcResult"><span class="jcOwner">${esc(label.slice(cut))}</span><strong class="jcKey">${Array.from(focus,(c,i)=>`<span style="--slot:${i}">${esc(c)}</span>`).join('')}</strong>${brush}</span></span>`
  }
  return `<div class="foilViewport" data-tone="${tone}"><div class="chapterFilm jobCoda">
   <canvas class="jcRims fxScreen" aria-hidden="true"></canvas>
   <div class="chapterWords jcWords">
    <div class="chapterByline"><i></i><span>${esc(series)}</span><span>${esc(chapter)}</span><i></i></div>
    <h2><span class="jcOpening">${esc(lead)}</span>${line(top,a,'jcJob')}${line(lower,b,'jcPay')}</h2>
   </div><canvas class="jcFX" aria-hidden="true"></canvas>
  </div></div>`
 }

function mountFoil({host,on,put,q,attach,tone,paused}){
  put(foilMarkup(tone))
  const panel=q('.jobCoda'),words=q('.jcWords'),fx=q('.jcFX')
  const rims=foilPainter.paintRims(q('.jcRims'),tone==='dark')
  const letters=foilPainter.playTurn(fx,tone==='dark')
  const backgroundOnly=solo&&cfg.foilOnly
  let plain=!!backgroundOnly||host.dataset.foilView==='plain'||(siteView&&cfg.foilOnly===true),clock=paused()?4650:0,entry=0,prev=null,raf=0,dead=false,ready=false
  let animations=[],ring=null
  function setTime(force){
   const elapsed=clock-entry
   if(force||!ring||ring.playState==='idle'){
    animations=panel.getAnimations({subtree:true}).filter(a=>a.animationName?.startsWith('jc'))
    for(const a of animations)a.pause()
    ring=animations.find(a=>a.animationName==='jcFoil')
    force=true
   }
   if(ring)ring.currentTime=clock
   if(force||elapsed<4750){
    for(const a of animations)if(a!==ring)a.currentTime=a.animationName==='jcIlluminate'?clock:elapsed
   }
  }
  function draw(force=false){
   if(!ready||dead||!host.isConnected)return
   setTime(force)
   rims.draw(clock/1000)
   if(backgroundOnly)return
   if(!plain&&clock-entry<4650)letters.draw((clock-entry)/1000)
   else if(force||clock-entry<4750)fx.getContext('2d').clearRect(0,0,fx.width,fx.height)
  }
  function fit(){
   if(dead||!host.isConnected||!panel.clientWidth||!panel.clientHeight)return
   ready=true
   setTime(true)
   // 横屏、竖屏都以组件的可用空间为准。长句整组缩小，保留两句的字号比例。
   words.style.removeProperty('font-size')
   const size=parseFloat(getComputedStyle(words).fontSize)
   const max=Math.max(...Array.from(words.querySelectorAll('.jcLine,.jcOpening'),s=>s.offsetWidth))
   const scale=Math.min(1,panel.clientWidth*.918/Math.max(max,1),panel.clientHeight*.79/Math.max(words.offsetHeight,1))
   if(scale<1)words.style.fontSize=scale*size+'px'
   rims.resize();if(!backgroundOnly)letters.resize();draw(true)
   host.dataset.ready='true'
  }
  function tick(now){
   if(dead||paused()||document.hidden)return
   if(prev==null||now-prev>=29){
    if(prev!=null)clock+=now-prev
    prev=now;draw()
   }
   raf=requestAnimationFrame(tick)
  }
  function sync(){
   cancelAnimationFrame(raf);prev=null
   if(dead||document.hidden)return
   if(!paused())raf=requestAnimationFrame(tick)
   draw(true)
  }
  function display(){
   if(siteView)cfg.foilOnly=false
   host.dataset.foilView=plain?'plain':'quote'
   words.setAttribute('aria-hidden',String(plain))
   host.setAttribute('aria-pressed',String(plain))
  }
  function toggle(){
   plain=!plain
   if(!plain)entry=clock-(paused()?4650:0)
   display();draw(true)
  }
  if(backgroundOnly){
   words.remove();fx.remove()
   host.setAttribute('aria-hidden','true')
  }else{
   host.setAttribute('role','button');host.tabIndex=0
   on(host,'click',toggle)
   on(host,'keydown',e=>{
    if(e.key==='Enter'||e.key===' '){e.stopPropagation();e.preventDefault();toggle()}
   })
  }
  on(document,'visibilitychange',sync)
  const ro=new ResizeObserver(fit)
  ro.observe(panel);display();fit();sync()
  document.fonts.ready.then(fit)
  attach(()=>{dead=true;cancelAnimationFrame(raf);ro.disconnect()},sync)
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
 const tone=theme,night=tone==='dark'
 host.dataset.type=f.kind==='day'?'campus':f.kind
 host.dataset.tone=tone
 {
  mountFoil({host,on,put,q,attach,tone,paused:()=>held})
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

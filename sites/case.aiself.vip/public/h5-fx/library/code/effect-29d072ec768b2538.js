// 操作者切换 · 亮色 · AISELF
// 仅依赖本目录中的脚本与素材。页面卸载时调用 destroy()。
;(()=>{
'use strict'
const f={"id":"press-01.3","title":"操作者切换","kind":"cinema","origin":"port","hint":"按住光核左右拖动，把控制权交给人或智能体。点一下也能交接。","index":0,"key":"cinema-0"}, options=window.FX_SETTINGS, theme=options.theme
const art=k=>options.media[k], siteView=false, solo=true, showroom=false, autoplay=false
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;'), pad=i=>String(i).padStart(2,'0'), many=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const icons={"logo":"M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5","campus":"m2 9 10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7","star":"M11 3c.6 5.6 2.4 8 8 9-5.6.8-7.5 3.1-8 9-.8-5.9-2.5-8.2-8-9 5.5-1 7.2-3.4 8-9Z M19 2v5m-2.5-2.5h5","port":"M2 19q2 2 5 0 2 2 5 0 2 2 5 0 2 2 5 0M5 16 2 11l10-3 10 3-3 5M6 9V5h12v4M12 8v8M10 5V2h4v3","sun":"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19","moon":"M21 14A9 9 0 0 1 10 3 9.1 9.1 0 1 0 21 14Z","pause":"M8 5v14m8-14v14","play":"M6 4l13 8-13 8z","full":"M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6","exit":"M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6","edit":"M14 5l5 5m-16 11 1-6L16 3q1.5-1.5 3 0l2 2q1.5 1.5 0 3L9 20z","prev":"M21 12H3m7-7-7 7 7 7","next":"M3 12h18M14 5l7 7-7 7","menu":"M8 6h13M8 12h13M8 18h13M3 6h.3M3 12h.3M3 18h.3","close":"m5 5 14 14M5 19 19 5","add":"M5 12h14M12 5v14","minus":"M5 12h14","home":"M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16","save":"M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5","load":"M12 15V3m-5 5 5-5 5 5M3 15v5h18v-5","copy":"M8 8h13v13H8zM16 5V3H3v13h2","check":"m4 12 6 6L21 6","zoom":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6m-11-14v6m-3-3h6","reset":"M4 10a8 8 0 1 1 2 8M4 4v6h6","eye":"M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0","down":"m5 9 7 7 7-7","magic":"m4 20 12-12 2 2L6 22ZM12 4V1M3 12h3M5 4l2 2m11 10 2 2M20 1v5m-2.5-2.5h5","pointer":"m4 3 6 18 3-8 8-3Z M14 14l6 6","book":"M12 6Q8 3 2 5V19Q8 17 12 20Q16 17 22 19V5Q16 3 12 6V20","codeBox":"M7 6 1 12l6 6m10-12 6 6-6 6M14 3l-4 18"}, icon=(key,cls='')=>`<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${key==='pause'?3:1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key]}"/></svg>`
document.documentElement.dataset.theme=theme

function mountCinema({host,f,canvas,image,on,loop,attach,paused,touring}){
 const n=f.index,W=836,H=470,g=canvas.getContext('2d'),TAU=Math.PI*2,{cos,sin,abs,min,max,pow,floor,sqrt}=Math
 const ice='#62deff',gold='#ffbf58',mint='#56ffc8',lav='#bca0ff',pink='#ff8066',white='#fff5d9',navy='#03091a'
 const clamp=(x,l=0,r=1)=>min(r,max(l,x)),lerp=(a,b,v)=>a+(b-a)*v,frac=x=>x-floor(x),rand=j=>frac(sin(j*98.371+17.2)*7341.313)
 const ease=x=>1-pow(1-clamp(x),3),wrap=(i,l)=>((i%l)+l)%l
 const norm=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1])
 const screen=fn=>{g.save();g.globalCompositeOperation='lighter';fn();g.restore()}
 const island=fn=>{g.save();fn();g.restore()}
 const alpha=(c,a)=>c+Math.round(255*clamp(a)).toString(16).padStart(2,'0')
 const ink=(c,a=1)=>{g.globalAlpha=clamp(a);g.fillStyle=c;g.strokeStyle=c}
 let t=0,prev=0,dt=0,stamp=-10,chosen=0,dirty=false,alive=true,active=-1,turn=0,yaw=0,sweep=0,travel=.08
 let hold=null,animating=true,focus=0,open=false,flash=[],pointer=[-500,-500],selection=[false,false,false,false],starts=[-10,-10,-10,-10]
 const inkCache=new Map()
 const extra=[6,11].includes(n)?new Image():null
 if(extra)extra.src=art('cinema-10')
 function renderSprite(color){
  if(inkCache.has(color))return inkCache.get(color)
  const p=document.createElement('canvas');p.width=p.height=112
  const c=p.getContext('2d'),a=c.createRadialGradient(56,56,0,56,56,56)
  for(const [q,v] of [[0,'#ffffff'],[.047,color],[.21,color+'90'],[.52,color+'29'],[1,color+'00']])a.addColorStop(q,v)
  c.fillStyle=a;c.fillRect(0,0,112,112);inkCache.set(color,p);return p
 }
 function glow(x,y,r,c=gold,v=1,h=r){
  if(v<=0||r<=0||h<=0)return
  g.globalAlpha=clamp(v);g.drawImage(renderSprite(c),x-r,y-h,r*2,h*2)
 }
 function star(x,y,r,c=gold,v=1){
  glow(x,y,r*2.1,c,v*.52);glow(x,y,r*2.6,c,v,r*.135);glow(x,y,r*.12,c,v,r);glow(x,y,r*.39,white,v)
 }
 function path(nodes,col,w=1,a=1,fill=false){
  if(nodes.length<2||a<=0)return
  ink(col,a);g.lineWidth=w;g.beginPath();g.moveTo(...nodes[0])
  for(let j=1;j<nodes.length;j++)g.lineTo(...nodes[j])
  if(fill){g.closePath();g.fill()}else g.stroke()
 }
 const seg=(x,y,X,Y,c,w,a)=>path([[x,y],[X,Y]],c,w,a)
 function arc(x,y,r,h,c,w=1,a=1,start=0,end=TAU,rot=0,fill=false){
  if(a<=0||r<=0||h<=0)return
  ink(c,a);g.lineWidth=w;g.beginPath();g.ellipse(x,y,r,h,rot,start,end);if(fill)g.fill();else g.stroke()
 }
 const dot=(x,y,r,c,a=1)=>arc(x,y,r,r,c,1,a,0,TAU,0,true)
 function trace(fn,from,to,c,w=1,a=1,count=42){
  if(a<=0||to<=from)return
  ink(c,a);g.lineWidth=w;g.beginPath()
  for(let i=0;i<=count;i++)g.lineTo(...fn(lerp(from,to,i/count)))
  g.stroke()
 }
 function comet(fn,u,c,w=2,l=.15,v=1){
  if(u<=0||u>1)return
  for(let j=0;j<8;j++)trace(fn,max(0,u-(j+1)*l/8),u-j*l/8,c,w*(1-.07*j),v*(1-j/8),4)
  const p=fn(u);glow(...p,w*6,c,v);dot(...p,w*.82,'#fffef3',v)
 }
 function label(str,x,y,sz=20,c=white,weight=640,align='center',a=1,shadow=true){
  g.save();ink(c,a);g.font=`${weight} ${sz}px "Microsoft YaHei","PingFang SC",sans-serif`;g.textAlign=align;g.textBaseline='middle'
  if(shadow){g.shadowBlur=6;g.shadowColor='#000d';g.shadowOffsetY=2}
  g.fillText(str,x,y);g.restore()
 }
 function rect(x,y,w,h,r,c,a=1,edge=false){
  ink(c,a);g.beginPath();g.roundRect(x,y,w,h,r);if(edge){g.lineWidth=edge;g.stroke()}else g.fill()
 }
 function plaque(x,y,title,c=gold,on=false,size=21,width=0){
  const w=width||size*(title.length+1.65),h=size*1.82,r=h*.22
  rect(x-w/2,y-h/2,w,h,r,on?'#101a2a':'#030817',.86)
  rect(x-w/2,y-h/2,w,h,r,c,on?.95:.42,on?1.8:1)
  label(title,x,y+1,size,on?white:c,650)
  if(on)screen(()=>glow(x,y+h*.5,w*.54,c,.77,4))
 }
 function ray(x,y,rx,ry,ww,c,a){
  island(()=>{
   const grad=g.createLinearGradient(x,y,rx,ry)
   grad.addColorStop(0,alpha(c,.92));grad.addColorStop(.45,alpha(c,.2));grad.addColorStop(1,alpha(c,0))
   const l=Math.atan2(ry-y,rx-x)+Math.PI/2
   path([[x,y],[rx+ww*cos(l),ry+ww*sin(l)],[rx-ww*cos(l),ry-ww*sin(l)]],grad,1,a,true)
  })
 }
 function arcLink(p,q,bow=90){
  return u=>[lerp(p[0],q[0],u),lerp(p[1],q[1],u)-4*u*(1-u)*bow]
 }
 function burst(x,y,c=gold,count=42,force=1){
  for(let j=0;j<count;j++){
   const a=TAU*rand(j+stamp*3),v=(34+178*rand(j*29+8))*force
   flash.push({x,y,vx:v*cos(a),vy:v*sin(a),life:.41+rand(j+7)*.76,b:t,c:j%5?c:white})
  }
  flash=flash.slice(-220)
 }
 function sparkField(color,count=45,top=0,bottom=470){
  screen(()=>{
   for(let j=0;j<count;j++){
    const v=frac(rand(j*3)+t*(.018+rand(j+21)*.058)),x=rand(j+8)*W+sin(j+t)*7,y=lerp(bottom,top,v),z=sin(v*Math.PI)*(.52+.47*cos(t*2+j))
    const c=j%4?color:white
    if(j%6===0)star(x,y,3.1,c,z*.88)
    else {glow(x,y,3+j%5,c,z*.67);dot(x,y,.65+j%2*.5,c,z)}
   }
  })
 }
 function flashFrame(){
  flash=flash.filter(p=>t-p.b<p.life)
  screen(()=>{for(const p of flash){
   const q=(t-p.b)/p.life,d=q*(1.57-.57*q)*p.life
   const x=p.x+p.vx*d,y=p.y+p.vy*d+62*q*q
   seg(x,y,x-p.vx*.023,y-p.vy*.023-3*q,p.c,1.5,1-q)
   glow(x,y,5,p.c,1-q)
  }})
 }
 function disk(x,y,r,color,speed=1){
  screen(()=>{
   for(let j=0;j<3;j++){
    const v=t*(.3+j*.125)*(j%2?-1:1)*speed
    arc(x,y,r+5*j,r+5*j,color,1,.32)
    for(let k=0;k<3;k++)arc(x,y,r+5*j,r+5*j,color,1.85,.9,k*TAU/3+v,k*TAU/3+v+.36+j*.23)
    star(x+cos(v)*(r+j*5),y+sin(v)*(r+j*5),6,color)
   }
   for(let j=0;j<60;j++){
    const a=j*TAU/60-t*.08*speed
    seg(x+cos(a)*(r+1),y+sin(a)*(r+1),x+cos(a)*(r+(j%5?4:9)),y+sin(a)*(r+(j%5?4:9)),color,1,.63)
   }
  })
 }
 function paneBackdrop(){
  const l=g.createLinearGradient(0,250,0,470)
  l.addColorStop(0,'#01051800');l.addColorStop(1,'#010411d9')
  ink(l);g.fillRect(0,250,W,220)
 }
 const section=(count,x,lo=0,hi=W)=>clamp(floor((x-lo)*count/(hi-lo)),0,count-1)
 function moveTo(i){chosen=i;stamp=t}
 function mark(){
  host.dataset.state=JSON.stringify([chosen,selection.map(Number).join(''),open,Math.round(travel*100),Math.round(turn*100),animating])
 }
 // Scene functions


 function slider(y,u,c,a,b){
  const x=lerp(a,b,u)
  seg(a,y,b,y,'#e7eeff',2,.44)
  seg(a,y,x,y,c,3,.96)
  for(let j=0;j<=20;j++){const k=lerp(a,b,j/20);seg(k,y-3,k,y+(j%5?3:8),white,1,.5)}
  screen(()=>{glow(x,y,54,c,.88,19);star(x,y,12,c)})
  dot(x,y,10,'#0a1422');arc(x,y,11,11,white,2);dot(x,y,6,c)
 }
 function hands(){
  const k=clamp(focus),x=389+k*48, y=205, c=k>.5?ice:gold
  paneBackdrop();sparkField(c,93)
  screen(()=>{
   for(let side=0;side<2;side++){
    const col=side?ice:gold,a=side?437:389,s=side?1:-1,L=side?k:1-k
    glow(a,y,118,col,.43+.47*L);star(a,y,14,col)
    for(let j=0;j<15;j++){
     const ph=j*.46+t*1.7
     const f=u=>[a+s*u*421, y+u*(60*sin(ph-u*5)+112*cos(ph*.7-u*3.3)-26)+sin(u*9)*10*u]
     trace(f,0,1,col,j%4?.85:1.9,(.08+.21*L)*(.71+.26*sin(ph)),56)
     comet(f,frac(j*.21+t*.27),col,j%4?1:2,.092,.43+.28*L)
    }
   }
   for(let j=0;j<6;j++){
    const fn=u=>[389+48*u,y+sin(u*3.14)*(7*sin(11*u+j+t*11)+4*sin(39*u-t*32+j))]
    trace(fn,0,1,j%2?ice:gold,1.1,.78,32)
   }
   for(let i=0;i<7;i++){
    const an=i*.92+t*.24,r=56+9*i+6*sin(t*2),h=13+3*sin(i+t),col=i%2?ice:gold
    const f=u=>[x+cos(u*TAU)*r*cos(an)-h*sin(u*TAU)*sin(an),y+cos(u*TAU)*r*sin(an)+h*sin(u*TAU)*cos(an)]
    trace(f,0,1,col,1,.23,85);comet(f,frac(i*.22+t*(.23+i*.017)),col,1.7,.24,.97)
   }
   for(let i=0;i<148;i++){
    const q=frac(t*(rand(i)*.27+.24)+rand(i*5)),r=12+q*q*(68+rand(i+1)*102),a=i*2.4+t*.45
    const xx=x+r*cos(a),yy=y+r*sin(a)*.78
    seg(xx,yy,xx-q*6*cos(a),yy-q*6*sin(a),i%2?ice:gold,1.4,1-q)
   }
   const v=sin(t*4)*.15+.85
   glow(x,y,94,c,v);star(x,y,39,c,v);star(x,y,18,white)
   const q=ease((t-stamp)*1.28)
   if(q<1){arc(x,y,q*258,180*q,c,3,1-q);glow(x,y,232,c,.82*(1-q))}
  })
  const a=243,b=593
  label('人工操作',171,395,24,k<.5?white:'#b0c6db',650)
  label('智能体接管',690,395,24,k>.5?white:'#b0c6db',650)
  slider(395,k,c,a,b)
  screen(()=>glow(k<.5?171:690,416,81,c,.84,6))
 }
 // 用连续三次曲线确定路面切线、车头朝向和拖动位置。
 const route=[[147,498],[174,453],[219,416],[278,388],[387,351],[505,310],[579,274],[609,237],[588,199],[526,169],[480,146],[479,124],[530,104],[626,90],[722,77],[749,63],[710,49]]
 const road=u=>{
  const d=clamp(u)*(route.length-1),j=min(floor(d),route.length-2),q=d-j
  return [0,1].map(i=>{
   const [a,b,c,d]=[-1,0,1,2].map(k=>route[clamp(j+k,0,route.length-1)][i])
   return b+.5*q*(c-a+q*(2*a-5*b+4*c-d+q*(3*(b-c)+d-a)))
  })
 }
 function drive(){
  if(animating&&!hold)travel=.018+frac((travel-.018)/.975+dt*(touring()?.108:.092))*.975
  const u=travel,[x,y]=road(u),[X,Y]=road(u+.002),ang=Math.atan2(Y-y,X-x),scale=1.44-u*1.24
  screen(()=>{
   trace(road,0,u,ice,6,.22,120);trace(road,0,u,white,1.25,.95,120)
   for(let a=u+.023;a<1;a+=.022)trace(road,a,min(1,a+.009),ice,1.8,.84,6)
   for(let i=0;i<4;i++)comet(road,u+(1-u)*frac(t*.38+i*.25),ice,1.45,.057,.9)
   for(const s of [-1,1])for(const w of [2,9]){
    const line=v=>{
     const [p,q]=road(v),[a,b]=road(v+.002),d=Math.atan2(b-q,a-p),r=s*10*(1.44-1.24*v)
     return [p-r*sin(d),q+r*cos(d)]
    }
    trace(line,max(0,u-.147),u,'#ff4633',w,w===2?.97:.18)
   }
   for(let j=0;j<176;j++){
    const p=rand(j)*W,q=frac(rand(8*j)+t*(.86+rand(j+6)))*H
    seg(p,q,p-2,q+9,ice,.85,.05+.31*rand(j+6))
   }
   glow(x,y,78*scale,ice,.62)
  })
  island(()=>{
   g.translate(x,y);g.rotate(ang);g.scale(scale,scale)
   screen(()=>{for(const s of [-1,1]){ray(22,10*s,112,16*s,19,ice,.88);glow(45,s*9,56,ice,.5,14)}})
   const paint=g.createLinearGradient(0,-14,0,14)
   ;['#001635','#6592ad','#f8feff','#8db4db','#07182a'].forEach((c,i)=>paint.addColorStop(i/4,c))
   rect(-28,-14,57,28,10,'#010c1b')
   rect(-27,-13,55,26,9,paint)
   path([[-16,-10],[9,-11],[17,-7],[17,7],[9,11],[-16,10],[-20,4],[-20,-4]],'#0a2136',1,1,true)
   rect(-11,-8,18,16,5,paint)
   for(const s of [-1,1]){
    seg(25,s*6,22,s*11,'#eeeeff',3);seg(-25,s*3,-24,s*10,'#ff3f2b',3)
    screen(()=>{star(26,s*8,6,ice);glow(-26,s*8,14,'#ff3b2c')})
   }
  })
  if(hold||!animating)disk(x,y,42,ice,1.1)
  rect(30,26,182,74,12,'#03111e',.78)
  label(Math.round(u*100)+'%',51,64,34,white,750,'left')
  label(hold?'定位':animating?'行驶中':'已暂停',193,65,18,ice,540,'right')
 }
 function jewel(x,y,r,c,v=1){
  const a=g.createRadialGradient(x-.38*r,y-.46*r,0,x,y,r)
  ;['#ffffff',c,'#091327',c].forEach((col,i)=>a.addColorStop([0,.26,.76,1][i],col))
  dot(x,y,r,a,v);arc(x,y,r,r,white,1.3,v)
  screen(()=>{star(x-r*.4,y-r*.5,r*.45,c,v);glow(x,y+r*.9,r*1.65,c,v*.6,r*.42)})
 }
 function orrery(){
  const k=focus
  sparkField(gold,80);paneBackdrop()
  screen(()=>{
   glow(418,134,138,gold,.58+.26*sin(t*2))
   for(let j=0;j<3;j++){
    const f=u=>[418+129*cos(u*TAU)*cos(j*1.1)-58*sin(u*TAU)*sin(j*1.1),134+129*cos(u*TAU)*sin(j*1.1)+58*sin(u*TAU)*cos(j*1.1)]
    trace(f,0,1,gold,1,.52,80);comet(f,frac(j*.247+t*.18),white,2.4,.16)
   }
  })
  const center=[418,140],mid=[418,248-108*k]
  const thread=(a,b,c,bend,d=0)=>{
   const f=arcLink(a,b,bend)
   screen(()=>{trace(f,0,1,c,7,.13);trace(f,0,1,c,1.55,.89);comet(f,frac(t*.74-d),c,3.4,.25)})
  }
  if(k<.98)thread(center,mid,gold,0)
  for(let j=0;j<4;j++){
   const q=j-1.5,x=418+q*(154+k*34),y=365-abs(q)*(4+43*k),c=[gold,ice,mint,lav][j]
   thread(mid,[x,y],c,44+abs(q)*16,j*.08)
   screen(()=>{arc(x,y+21,57,12,c,1.8);glow(x,y+28,99,c,.72,34)})
   jewel(x,y,21+sin(t*2+j)*2,c)
   label(['调研','设计','制作','测试'][j],x,y+58,23,white)
  }
  if(k<.84){jewel(...mid,18,gold);label('协调人',418,mid[1]-39,18)}
  plaque(130,56,chosen?'直接协作 · 1 层':'逐级传递 · 2 层',gold,true,20,196)
 }

 const scores=[62,88,76,94,81]
 const threshold=()=>60+Math.round(35*travel)
 function diamond(x,y,c,r,j,lit){
  island(()=>{
   g.translate(x,y);g.scale(r,r)
   const ring=(z,R,b)=>Array.from({length:10},(_,i)=>[R*cos(i*TAU/10+b),z+R*.245*sin(i*TAU/10+b)])
   const an=t*(.24+j*.035)+j,top=ring(-.5,.57,an),rim=ring(-.06,1,an+.27)
   const paint=(p,v)=>{
    path(p,'#09152b',1,1,true);path(p,c,1,v,true)
    path([...p,p[0]],white,.021,lit?.64:.26)
   }
   paint(top,.84)
   for(const k of [false,true])for(let i=0;i<10;i++){
    const l=(i+1)%10,b=cos(an+(i+1)*TAU/10),u=.25+.68*pow(sin(b*3+t*.77+j),4)
    if((rim[i][1]+rim[l][1]>-.12)!==k)continue
    paint([rim[i],rim[l],[0,.92]],u)
    paint([rim[i],top[l],rim[l]],1-u*.63)
    paint([rim[i],top[i],top[l]],u*.77)
   }
  })
 }
 function gems(){
  const s=threshold(),pass=scores.filter(x=>x>=s).length
  paneBackdrop();sparkField(mint,42,110,318)
  screen(()=>{
   glow(414,132,108,mint,.88,47)
   const p=u=>[409+133*cos(TAU*u),110+37*sin(TAU*u)]
   comet(p,frac(t*.28),mint,2,.22)
  })
  scores.forEach((score,i)=>{
   const x=118+150*i,lit=score>=s,c=lit?[gold,mint,ice,lav,pink][i]:'#70859a',y=lit?254+sin(i+t*2)*7:276
   screen(()=>{
    if(lit){
     ray(410,138,x,346,72,c,.8)
     for(let j=0;j<12;j++){
      const q=frac(t*.48+rand(i*24+j)),X=lerp(410,x+(rand(j)-.5)*72,q)
      glow(X,138+(y-138)*q,5,c,sin(q*3.14))
     }
    }
    glow(x,303,81,c,lit?.97:.24,14);arc(x,303,51,8,c,1.3,lit?.98:.3)
   })
   diamond(x,y,c,lit?49:27,i,lit)
   if(lit)screen(()=>star(x-21,y-21,15,c,.75+.25*sin(t*4+i)))
   label(String(score),x,342,30,lit?white:'#b6bdc7')
  })
  label('入围线  '+s,119,413,23,mint)
  slider(412,travel,mint,215,618)
  label(pass+' / 5  入围',719,414,23)
 }
 function review(){
  const ok=selection.slice(0,3).filter(Boolean).length,seal=ok===3
  sparkField(gold,36)
  for(const i of [0,1]){
   const x=i?575:260
   const print=(m,X,y,size=21,c='#402719',align='left')=>label(m,X,y,size,c,670,align,1,false)
   print(i?'待审报价':'原始报价',x,102,27,'#482514','center')
   seg(x-95,128,x+95,128,'#936636',1.4)
   for(let j=0;j<3;j++){
    const y=172+j*61,hit=selection[j],warn=i&&!hit
    if(i){
     rect(x-103,y-24,206,48,5,hit?'#09673d':'#9d2519',hit?.1:.1+.05*sin(t*3-j))
     rect(x-103,y-24,206,48,5,hit?'#09673d':'#b45929',.46,1.2)
    }
    print(['数量','单价','合计'][j],x-89,y,20)
    print((warn?['100 件','¥ 85','¥ 8,500']:['120 件','¥ 80','¥ 9,600'])[j],x+74,y,22,warn?'#a42b1d':i?'#075435':'#402719','right')
    if(i&&hit)path([[x+79,y],[x+84,y+6],[x+96,y-9]],'#076540',2.4)
    if(!i)seg(x-95,y+27,x+95,y+27,'#86552e',1,.5)
   }
   if(i&&!seal){
    const y=145+176*frac(t*.34)
    screen(()=>{glow(x,y,119,gold,.71,13);seg(x-101,y,x+101,y,white,1.7,.96);star(x+85,y,9,gold)})
   }
  }
  if(seal){
   island(()=>{
    g.translate(654,357);g.rotate(-.23)
    const k=1+(1-ease((t-stamp)*5))*.74;g.scale(k,k)
    arc(0,0,42,42,'#b1221f',3,.93);arc(0,0,37,37,'#b1221f',1.2,.93)
    label('通过',0,1,23,'#a12317',800,'center',1,false)
   })
   screen(()=>star(621,382,20,gold))
  }
  plaque(418,435,seal?'复核完成 · 再审一次':`已核对  ${ok} / 3`,gold,true,20)
 }

 function metal(){
  const g1=g.createLinearGradient(-90,-76,95,85)
  ;['#562f15','#f7ba52','#fff8ca','#865221','#ffcc7c','#704523','#fbce8a','#fffbee','#b17223'].forEach((c,i)=>g1.addColorStop(i/8,c))
  return g1
 }
 function cog(x,y,r,ang,c){
  island(()=>{
   g.translate(x,y);g.rotate(ang)
   dot(0,0,r,'#09101d')
   arc(0,0,r*.86,r*.86,c,r*.15)
   for(let j=0;j<18;j++){
    g.rotate(TAU/18);rect(-r*.07,-r*1.06,r*.14,r*.23,.5,c)
    if(j%3===0)seg(0,0,0,r*.82,c,r*.12)
   }
   dot(0,0,r*.32,c);dot(0,0,r*.18,'#092134')
   dot(0,0,r*.1,'#fff6b4')
  })
 }
 // 三组零件分别在表轴上投影，旋转到背面时反转绘制顺序。
 function watch(x,y,r,a,split=0,c=ice){
  island(()=>{
   g.translate(x,y);g.scale(r/100,r/100)
   const sy=sin(a),cx=cos(a),sg=cx>=0?1:-1
   const m=metal(),face=g.createRadialGradient(-29,-46,1,0,0,94)
   face.addColorStop(0,'#275978');face.addColorStop(.45,'#092039');face.addColorStop(1,'#010718')
   const layers=[[-14,28,-1],[3,7,0],[11,5,1]]
   if(sg<0)layers.reverse()
   for(const [z,th,j] of layers){
    const X=z*sy+j*split*234,R=j===-1?101:j?90:93
    island(()=>{
     g.translate(X,0)
     if(j<0){
      for(const s of [-1,1]){
       for(const side of [-1,1])rect(-9+cx*side*48,s*101-16,18,32,5,m)
       rect(-abs(cx)*48-7,s*112-4,96*abs(cx)+14,8,3,m)
      }
      rect(103*cx-12,-15,23,30,5,m)
     }
     for(let v=th;v>0;v-=2){
      const px=-v*sy*sg
      arc(px,0,max(1,abs(cx)*R),R,j===1?c:v%10<4?'#79502e':m,1,j===1?.034+.064*split:.99,0,TAU,0,true)
     }
     g.scale(sg*max(.014,abs(cx)),1)
     if(j===-1){
      dot(0,0,101,m);dot(0,0,94,face);arc(0,0,88,88,m,4)
      for(const [xx,yy,rr,dir] of [[-42,-2,33,1],[19,25,32,-1],[19,-31,22,1],[-18,47,14,1],[51,-3,10,-1]])cog(xx,yy,rr,dir*t,m)
      for(let b=0;b<8;b++){const u=TAU*b/8;dot(78*cos(u),78*sin(u),3,white)}
     }else if(!j){
      dot(0,0,94,m);dot(0,0,89,face);arc(0,0,84,84,gold,1.6)
      for(let b=0;b<60;b++){
       const u=TAU*b/60
       seg(81*cos(u),81*sin(u),(b%5?76:66)*cos(u),(b%5?76:66)*sin(u),b%5?white:m,b%5?1.2:4,.92)
      }
      path([[-9,-45],[0,-55],[9,-45],[0,-48]],m,1,1,true)
      for(const b of [-1,1]){arc(29*b,14,16,16,m,1.5);cog(29*b,14,12,b*t*.9,m)}
      arc(0,44,16,16,gold,1);arc(0,44,12,12,c,3,.91,-1,3+t%2);dot(0,44,2,white)
      seg(5,5,-42,-25,m,7);seg(-6,6,51,-39,m,5)
      seg(0,0,-36,-21,white,2);seg(0,0,48,-37,white,1.8)
      const an=t*.92+.3
      seg(-15*cos(an),-15*sin(an),73*cos(an),73*sin(an),c,1.8)
      dot(0,0,7,m);dot(0,0,3,white)
     }else{
      const gloss=g.createLinearGradient(-58,-67,58,67)
      ;[.46,.01,.13,.01,.01,.25].forEach((v,i)=>gloss.addColorStop(i/5,alpha(c,v)))
      dot(0,0,90,gloss);arc(0,0,89,89,c,2,.77)
      arc(0,0,85,85,white,2.4,.92,t*.7,t*.7+1)
      arc(0,0,86,86,white,1.4,.92,t*.7+2,t*.7+3)
      screen(()=>star(89*cos(t*.7),89*sin(t*.7),12,white))
     }
    })
   }
  })
 }
 function holo(){
  const k=focus,X=418,Y=156+5*sin(t*1.8),r=101-k*17
  if(!hold&&!open)turn+=dt*.31
  const a=lerp(turn,TAU*Math.round((turn-.46)/TAU)+.46,k)
  sparkField(ice,85,0,319)
  screen(()=>{
   glow(418,317,223,ice,.83,39)
   for(let j=0;j<16;j++){
    const b=TAU*j/16+t*.42,x=418+154*cos(b),y=317+17*sin(b)
    ray(x,y,418+(122+k*270)*cos(b),26,39,j%2?ice:lav,.29)
    const f=u=>[418+(154+30*u)*cos(b+u),317-222*u+17*sin(b)]
    comet(f,frac(t*.45+j*.17),ice,1.1,.19,.63)
   }
   for(let j=0;j<4;j++){
    const f=u=>[418+(141+j*14)*cos(u*TAU),310-j*7+(14+2*j)*sin(u*TAU)]
    trace(f,0,1,ice,1,.58,90);comet(f,frac(t*.49+.24*j),j%2?lav:ice,2,.21)
   }
   glow(X,Y,235,ice,.7)
   if(k>.02){g.setLineDash([9,6]);seg(91,Y,745,Y,ice,2,k)}
  })
  watch(X,Y,r,a,k)
  if(k>.5){
   for(const [j,m]of ['机芯','表盘','表镜'].entries()){
    const x=418+(j-1)*205
    screen(()=>seg(x,265,x,353,ice,1.6,k))
    plaque(x,380,m,ice,true)
   }
  }else plaque(418,397,'点按拆解',ice,true)
 }
 function scenic(i,x,y,w,h){
  if(!extra?.complete||!extra.naturalWidth)return
  const ix=extra.naturalWidth/W,iy=extra.naturalHeight/H
  const sh=min(183,124*h/w),sw=sh*w/h
  g.globalAlpha=1
  g.drawImage(extra,([126,323,518,714][i]-sw/2)*ix,(222-sh/2)*iy,sw*ix,sh*iy,x,y,w,h)
 }
 const moods=[ice,mint,lav,gold]
 const slogans=['潜入深蓝','向林而生','越过星巅','追逐落日']
 function poster(i,x,y,w,h,angle,mode=3){
  island(()=>{
   g.translate(x,y);g.scale(w/228,h/306)
   const c=moods[i]
   rect(-114,-153,228,306,1,'#061325')
   if(mode>0)scenic(i,-114,-153,228,306)
   const grad=g.createLinearGradient(0,-153,0,153)
   ;['#020519d4','#01071c33','#04123a11','#000315f2'].forEach((k,j)=>grad.addColorStop(j/3,k))
   rect(-114,-153,228,306,0,grad)
   screen(()=>glow(0,4,149,c,.91))
   if(mode>1){
    screen(()=>{
     for(let j=0;j<3;j++){
      const f=u=>[96*cos(u*TAU),10+79*sin(u*TAU)+31*cos(u*TAU)]
      comet(f,frac(t*.33+j/3),c,1.75,.21)
     }
    })
   }
   watch(0,mode===3?11:0,mode===3?69:84,angle,0,c)
   if(mode===3){
    label(slogans[i],0,-105,29,white,700)
    label(['深海潜水表','山野运动表','星空腕表','沙漠探险表'][i],0,117,16,c,550)
   }
   rect(-114,-153,228,306,1,'#efcc92',1,2.4);rect(-108,-147,216,294,0,white,.62,.86)
   screen(()=>star(-109+218*frac(t*.23+i*.23),-151,11,c))
  })
 }
 function film(){
  sparkField(gold,86)
  paneBackdrop()
  screen(()=>{
   ray(777,136,328,277,174,gold,.51);ray(190,230,527,192,180,ice,.47)
   glow(411,182,268,gold,.53)
  })
  const titles=['选品','拍摄','剪辑','上架']
  for(let j=0;j<2;j++){
   const x=j?551:259
   rect(x-15,53,30,294,4,'#100a0c',.94)
   for(let v=0;v<14;v++)rect(x-8,57+21*v+6*sin(t*1.3),16,9,2,'#f5cc86',.73)
  }
  poster(0,418,199,226,299,chosen===0?t*.71:.22+.16*cos(t),chosen)
  if(chosen===1){
   for(const j of [-1,1])for(const k of [-1,1])path([[418+j*97,199+k*93],[418+j*97,199+k*123],[418+j*65,199+k*123]],white,3)
   screen(()=>glow(418,174,302,white,pow(max(0,sin(t*3)),18)))
  }
  if(chosen===2){
   const x=418+108*sin(t*1.6)
   screen(()=>{seg(x,58,x,337,white,2);glow(x,200,12,ice,1,165)})
  }
  for(let b=0;b<4;b++){
   const X=154+176*b
   if(b<3)seg(X+61,406,X+115,406,gold,1.3,.69)
   plaque(X,406,`0${b+1}  ${titles[b]}`,b===chosen?gold:'#f4dec0',b===chosen,21,129)
  }
  screen(()=>{glow(154+176*focus,406,98,gold,.62,36);star(154+176*focus,382,13,gold)})
 }

 const ports=[[146,110],[690,110],[146,313],[690,313]]
 function portsView(){
  const s=['日历','文档','邮箱','表格'],r=['已找到周五 14 点的空档','已生成会议议程','已发出 6 封邀请','已更新参会名单']
  sparkField(ice,44)
  screen(()=>glow(417,205,140,ice,.64+.23*sin(t*3)))
  disk(418,205,62,ice)
  for(const [j,[x,y]]of ports.entries()){
   const d=j%2?1:-1,e=j>1?1:-1,c=moods[j],hit=selection[j],age=t-starts[j],p=clamp(age*.76)
   const route=[[418+d*41,205+e*12],[418+d*138,205+e*12],[418+d*192,y],[x,y]]
   const f=u=>{
    const z=clamp(u)*3,i=min(2,floor(z))
    return [0,1].map(k=>lerp(route[i][k],route[i+1][k],z-i))
   }
   screen(()=>{
    path(route,c,9,hit?.31:.1);path(route,c,2,hit?.94:.5)
    if(hit&&p<1)comet(u=>p<.5?f(u):f(1-u),frac(p*2),white,4,.35)
    else comet(f,frac(t*.44+j*.23),c,hit?2.8:1.55,.23,hit?.98:.58)
    glow(x,y,99,c,hit?.94:.53)
   })
   dot(x,y,47,'#01091b',.91);disk(x,y,45,c,hit?1.64:.6)
   label(s[j],x,y+1,24,hit?c:white)
   if(hit){dot(x+35,y+35,14,c);label(p<1?'…':'✓',x+35,y+35,19,'#091425',800,'center',1,false)}
  }
  const m=selection.filter((q,i)=>q&&t-starts[i]>=1/.76).length
  plaque(418,403,(active===-1?'点亮接口':(t-starts[active]<1/.76?'正在访问'+s[active]+'…':r[active]))+'    '+m+' / 4',ice,true,21)
 }
 function voyage(){
  const m=selection.filter(Boolean).length,X=154,Y=256
  sparkField(gold,85)
  screen(()=>{
   glow(322,27,87,gold,.63+.14*cos(t*6))
   glow(X,Y,161,gold,.28+m*.15)
   for(let i=0;i<3;i++){
    const f=u=>[X+(117+i*10)*cos(u*TAU),Y+(110+i*12)*sin(u*TAU)]
    comet(f,frac(t*(.085+m*.045)+i/3),gold,2.5,.16)
   }
  })
  island(()=>{
   g.translate(X,Y);g.rotate(sweep+sin(t*1.7)*.035)
   for(const d of [1,-1]){
    path([[0,d*96],[-11,0],[0,0]],d<0?white:'#966837',1,1,true)
    path([[0,d*96],[11,0],[0,0]],d<0?gold:'#f2c883',1,1,true)
   }
   screen(()=>star(0,-96,17,white))
  })
  jewel(X,Y,13,gold)
  label(m===3?'准备启航':'出航计划',399,89,34,white,700,'left')
  label(m+' / 3',754,91,25,gold,600,'right')
  for(let j=0;j<3;j++){
   const y=173+89*j,c=selection[j]?gold:'#a9c3e2'
   seg(394,y+43,753,y+43,c,1,.44)
   const hit=selection[j]
   arc(416,y,19,19,c,2.1)
   if(hit){
    screen(()=>glow(416,y,52,gold,.84))
    path([[405,y],[414,y+8],[430,y-10]],white,3)
   }
   label(['确认潮汐窗口','核对航线坐标','完成物资补给'][j],458,y,25,hit?white:'#e1eeff',590,'left')
   label(['06:00','06:30','07:00'][j],752,y,21,c,570,'right')
  }
  screen(()=>{
   const f=arcLink([176,144],[700,36],65)
   trace(f,0,1,gold,1,.48)
   for(let k=0;k<3;k++)star(...f(.31+k*.28),selection[k]?18:7,gold)
   if(m===3){comet(f,frac(t*.41),gold,3,.36);star(X,Y,42,gold)}
  })
 }
 const planets=[[111,245,42],[544,76,34],[675,252,52]]
 const bodies=new Map()
 function planet(j,x,y,r,c){
  if(!bodies.has(j)){
   const cv=document.createElement('canvas');cv.width=cv.height=190
   const ctx=cv.getContext('2d'),a=ctx.createImageData(190,190),o=a.data
   const rgb=[1,3,5].map(i=>parseInt(c.slice(i,i+2),16))
   const dir=Math.atan2(177-y,347-x)
   for(let k=0;k<190*190;k++){
    const u=(k%190-95)/94,v=(floor(k/190)-95)/94,h=1-u*u-v*v
    if(h<0)continue
    const z=sqrt(h),k1=u*cos(dir)+v*sin(dir)
    const b=v+.12*u+.047*sin(u*5+v*6+z*3)+.018*sin(v*33+u*12)+.015*rand(k)
    const clouds=.54+.19*sin(b*23)+.09*sin(b*85)+.14*cos(b*51+z)
    const light=.102+1.16*max(0,.42*z+.92*k1),rim=pow(1-z,2.9)
    for(let ch=0;ch<3;ch++)o[k*4+ch]=rgb[ch]*(light*clouds+rim*.72)+[240,141,72][ch]*pow(max(0,k1),4)*.82
    o[k*4+3]=255
   }
   ctx.putImageData(a,0,0);bodies.set(j,cv)
  }
  island(()=>{
   g.translate(x,y);g.rotate(-.41)
   arc(0,0,r*1.51,r*.35,c,2,.68,Math.PI,TAU)
   g.globalAlpha=1;g.drawImage(bodies.get(j),-r,-r,2*r,2*r)
   arc(0,0,r*1.51,r*.35,c,2,.95,0,Math.PI)
   arc(0,0,r*1.66,r*.41,c,1,.57,0,Math.PI)
   screen(()=>comet(u=>[r*1.51*cos(u*Math.PI),r*.35*sin(u*Math.PI)],frac(j*.23+t*.36),c,1.75,.23))
  })
 }
 function eclipse(){
  const X=347,Y=177
  let count=0
  sparkField(ice,88,0,355)
  for(let j=0;j<3;j++){
   const [x,y,r]=planets[j],hit=selection[j],p=clamp((t-starts[j])*.74),c=moods[j],done=hit&&p>=1
   if(done)count++
   const a=Math.atan2(y-Y,x-X)
   const f=arcLink([X+64*cos(a),Y+64*sin(a)],[x,y],j===1?-42:81)
   screen(()=>{
    trace(f,0,1,c,1.3,hit?.94:.39)
    if(hit&&p<1)comet(p<.5?f:u=>f(1-u),frac(p*2),c,4.1,.41)
    else comet(f,frac(t*.37+j*.24),c,1.8,.21)
    glow(x,y,r*2.22,c,hit?.85:.5)
    if(done)star(...f(0),21,c)
   })
   planet(j,x,y,r,c)
   label(['查资料','算成本','写方案'][j]+(done?'  ✓':hit?'  …':''),x,y+r+25,22,hit?c:white)
  }
  screen(()=>{
   for(let j=0;j<9+count*6;j++){
    const a=j*2.4+t*.77,h=60+rand(j+5)*(24+count*21)
    const f=u=>[X+(64+(h-64)*u)*cos(a+u*.85),Y+(64+(h-64)*u)*sin(a+u*.85)]
    trace(f,0,1,j%3?gold:pink,1.4,.28);comet(f,frac(t*.48+j*.25),j%3?gold:white,1.4,.33)
   }
   for(let j=0;j<6;j++)star(X+64*cos(j+t),Y+64*sin(j+t),9+count*3,gold)
   if(count===3){glow(X,Y,181,gold,.74);star(X,Y,47,white)}
  })
  if(count===3&&dirty){burst(X,Y,gold,120,1.45);dirty=false}
  plaque(418,413,(count===3?'任务汇总完成':'已收到反馈')+'    '+count+' / 3',gold,true)
 }

 const doors=[126,323,518,714]
 function gate(){
  const qa=[['谁在用','每周长跑的户外爱好者'],['要什么','跑步途中一眼读清配速'],['卡在哪','阳光下读数小，反光又强'],['下一步','带两款样表到户外，计时测试读数']]
  paneBackdrop()
  for(const [i,x]of doors.entries()){
   const c=moods[i],hit=chosen===i
   island(()=>{
    g.beginPath();g.moveTo(x-69,322);g.lineTo(x-69,125);g.arc(x,125,69,Math.PI,TAU);g.lineTo(x+69,322);g.closePath();g.clip()
    if(!hit)rect(x-75,40,150,310,0,navy,.28)
    screen(()=>{
     for(let j=0;j<39;j++){
      const v=frac(t*(.08+rand(j)*.18)+rand(j+23*i)),a=x-66+133*rand(j*3)+9*sin(t+j),b=i===2?rand(j+55)*208+81:52+v*265
      if(i===1)arc(a,b,4,1.45,'#e4ffa8',1,.85,0,TAU,t+j,true)
      else if(i===2)star(a,b,5,lav,.5+.5*cos(t*3+j))
      else if(i===3)seg(a,b,a-8,b+2,gold,1.35,.73)
      else dot(a,b,1+rand(j)*1.3,white,.8)
     }
     glow(x,316,131,c,hit?.94:.45,52)
    })
   })
   screen(()=>{
    const f=u=>u<.32?[x-71,322-197*u/.32]:u>.68?[x+71,125+197*(u-.68)/.32]:[x-71*cos(Math.PI*(u-.32)/.36),125-71*sin(Math.PI*(u-.32)/.36)]
    trace(f,0,1,c,hit?4:1.6,hit?1:.61,90)
    comet(f,frac(t*.34+i/4),c,hit?3:1.6,.25)
    if(hit){star(x,54,26,c);glow(x,325,151,c,.91,42);ray(x,282,x,425,127,c,.36)}
   })
   plaque(x,293,qa[i][0],hit?white:c,hit,21)
   if(selection[i]&&!hit)screen(()=>star(x,52,12,c))
  }
  label('0'+(chosen+1)+'   '+qa[chosen][0],418,373,21,moods[chosen])
  label(qa[chosen][1],418,417,28,white)
 }
 function galleryWall(){
  const k=sweep
  sparkField(gold,46)
  let panels=[0,1,2].map(i=>{
   const d=wrap(i-focus+1.5,3)-1.5,v=abs(d)
   return {i,d,v}
  }).sort((a,b)=>b.v-a.v)
  for(const {i,d,v}of panels){
   const a=clamp(v),x=418+261*d*(1+k*1.24),y=212+18*a-3*k
   const w=237-55*a+69*k,h=316-54*a+62*k
   const fade=clamp((1.5-v)*2)
   if(!fade)continue
   screen(()=>{
    glow(x,y,198,moods[i],.47*fade,232);glow(x,y+h/2+8,w*.84,moods[i],fade*.75,19)
    ray(x,58,x,y+h/2,w*.9,gold,.2*fade)
   })
   island(()=>{
    g.translate(x,y);g.transform(1,-.058*d,0,1,0,0)
    poster(i,0,0,w,h,.15+.36*cos(t*.79+i))
    rect(-w/2,-h/2,w,h,0,'#050820',a*.23+1-fade)
    screen(()=>{
     for(let j=0;j<22;j++){
      const p=rand(j)*w-w*.5
      glow(p,h/2+22+rand(i+j)*28,3+rand(j)*13,moods[i],.06+rand(j)*.17,58)
     }
    })
   })
  }
  if(open)plaque(418,434,'定稿   ·   '+slogans[chosen],gold,true,20)
  else{
   for(let i=0;i<3;i++){
    const x=380+38*i
    dot(x,420,i===chosen?6:4,i===chosen?white:'#b89d7d')
    if(i===chosen)screen(()=>star(x,420,9,gold))
   }
   for(const s of [-1,1])path([[418+s*95,410],[418+s*105,420],[418+s*95,430]],white,2.5)
  }
 }
 const scenes=[hands,drive,orrery,gems,review,holo,film,portsView,voyage,eclipse,gate,galleryWall]
 if(n===3)travel=16/35
 if(n===1)travel=.17
 if(n===5)turn=.2
 if(n===10)selection[0]=true
 let target=0,step=0
 // 仅展厅的自动巡演按场景时间示范。手动浏览、课件、单件导出共用同一操作逻辑，默认交给观众。
 const program=[
  [[1.4,420,205],[4.7,390,205]],
  [],
  [[1.65,418,132],[5.1,418,132]],
  [],
  [[1.3,617,172],[2.85,617,233],[4.4,617,294]],
  [[1.5,418,140],[5.4,418,140]],
  [[1.45,330,406],[3.1,506,406],[4.9,682,406]],
  [[.83,146,110],[2.21,690,110],[3.6,146,313],[5.01,690,313]],
  [[1.17,416,173],[2.77,416,262],[4.45,416,351]],
  [[.87,111,245],[2.35,544,76],[3.96,675,252]],
  [[1.76,323,178],[3.51,518,178],[5.19,714,178]],
  [[1.43,690,204],[3.22,690,204],[5.05,418,206]]
 ][n]
 function showcase(){
  if(n===3){
   const u=clamp((t-.84)/5.2)
   travel=clamp(16/35+.405*sin(TAU*u))
   return
  }
  while(step<program.length&&t>=program[step][0]){
   const [,x,y]=program[step++]
   tap(x,y,false);mark()
  }
 }
 function draw(now=t){
  if(!alive)return
  t=now;dt=clamp(t-prev,0,.09);prev=t
  if(touring()&&!paused()&&!hold)showcase()
  const k=paused()?1:1-Math.exp(-dt*8)
  if(!hold||!hold.drag){
   const goal=n===11?target:n===5?Number(open):chosen
   focus=lerp(focus,goal,k)
   if(abs(focus-goal)<.0008)focus=goal
  }
  if(n===8)sweep=lerp(sweep,selection.reduce((v,b,j)=>v+(b?(j+1)*1.04:0),.35),k)
  if(n===11)sweep=lerp(sweep,Number(open),k)
  g.setTransform(canvas.width/W,0,0,canvas.height/H,0,0)
  g.clearRect(0,0,W,H);g.save();g.lineJoin='round';g.lineCap='round'
  scenes[n]();flashFrame()
  if(pointer[0]>0&&!paused())screen(()=>glow(...pointer,26,n===0&&pointer[0]>418?ice:gold,.43))
  g.restore()
 }
 function resetAll(){
  selection.fill(false);starts.fill(-10);active=-1;dirty=false
 }
 function activate(i,x,y,c){
  const hit=selection[i]=n===8?!selection[i]:true
  active=i;starts[i]=paused()?t-2:t;stamp=t
  if(hit)burst(x,y,c)
 }
 const nearest=(array,x,y)=>array.map(p=>norm(p,[x,y])).reduce((b,d,j,a)=>d<a[b]?j:b,0)
 function drag(x,y){
  if(n===0)focus=clamp(hold.y>330?(x-243)/350:chosen+(x-hold.x)/88)
  if(n===1){
   let best=Infinity
   for(let j=1;j<=329;j++){
    const u=j/333,d=norm(road(u),[x,y])
    if(d<best){travel=u;best=d}
   }
  }
  if(n===3)travel=clamp((x-215)/403)
  if(n===5){open=false;focus=0;turn=hold.a+(x-hold.x)*.012}
  if(n===11&&!open)focus=hold.b+clamp((hold.x-x)/259,-1,1)
 }
 function tap(x,y,moved,key=false){
  stamp=t
  if(n===0){
   moveTo(moved?Number(focus>.5):1-chosen);burst(389+48*chosen,205,chosen?ice:gold,93)
  }
  if(n===1){
   if(!moved)animating=!animating
   else animating=false
   burst(...road(travel),ice,19,.37)
  }
  if(n===2){moveTo(1-chosen);burst(418,140,gold,75)}
  if(n===3){
   if(key)travel=frac(travel+.14)
   else if(!moved)travel=clamp((x-215)/403)
   burst(215+travel*403,412,mint,29,.38)
  }
  if(n===4){
   if(selection.slice(0,3).every(Boolean)){resetAll();return}
   const j=key?selection.indexOf(false):Math.round((y-172)/61)
   if(!key&&(x<449||x>701||j<0||j>2||abs(y-(172+j*61))>31))return
   if(!selection[j])activate(j,633,172+j*61,gold)
   if(selection.slice(0,3).every(Boolean))burst(654,357,gold,72)
  }
  if(n===5&&!moved){open=!open;burst(418,162,ice,59)}
  if(n===6){moveTo(key||y<350?(chosen+1)%4:section(4,x,66,770));burst(418,200,gold,52)}
  if(n===7||n===9){
   const a=n===7?ports:planets
   if(selection.slice(0,a.length).every(Boolean)&&t-max(...starts)>1.38)resetAll()
   let i=key?selection.slice(0,a.length).indexOf(false):nearest(a,x,y)
   if(i<0)i=0
   activate(i,a[i][0],a[i][1],moods[i]);dirty=n===9
  }
  if(n===8){
   const i=key?(active+1)%3:clamp(Math.round((y-173)/89),0,2)
   activate(i,416,173+89*i,gold)
   if(selection.slice(0,3).every(Boolean))burst(154,256,gold,86)
  }
  if(n===10){
   moveTo(key?(chosen+1)%4:section(4,x,28,812))
   selection[chosen]=true;burst(doors[chosen],235,moods[chosen],55)
  }
  if(n===11){
   if(open)open=false
   else if(!moved&&y>382&&abs(x-418)<63){
    const index=section(3,x,361,475)
    target+=wrap(index-chosen+1,3)-1;moveTo(index)
   }else if(moved||x<296||x>540||y>382||key){
    const d=moved?(abs(hold.x-x)>22?Math.sign(hold.x-x):0):x<418?-1:1
    target+=d;moveTo(wrap(target,3))
   }else{open=true;burst(418,199,gold,94,1.48)}
  }
 }
 const xy=e=>{const r=canvas.getBoundingClientRect();return [(e.clientX-r.left)*W/r.width,(e.clientY-r.top)*H/r.height]}
 on(host,'pointerdown',e=>{
  if(e.button!==0||hold)return
  const [x,y]=xy(e)
  hold={x,y,a:open?.46:turn,b:target,id:e.pointerId,drag:false};host.setPointerCapture(e.pointerId)
 })
 on(host,'pointermove',e=>{
  pointer=xy(e)
  if(!hold||e.pointerId!==hold.id)return
  if(norm(pointer,[hold.x,hold.y])>7)hold.drag=true
  if(hold.drag){drag(...pointer);mark();if(paused())draw()}
 })
 on(host,'pointerup',e=>{
  if(!hold||e.pointerId!==hold.id)return
  const [x,y]=xy(e)
  if(hold.drag)drag(x,y)
  tap(x,y,hold.drag);hold=null;pointer=[-500,-500];mark();draw()
 })
 on(host,'lostpointercapture',()=>{hold=null;pointer=[-500,-500]})
 on(host,'pointerleave',()=>{pointer=[-500,-500]})
 on(host,'pointercancel',()=>{hold=null;pointer=[-500,-500]})
 host.tabIndex=0;host.setAttribute('aria-label',f.title+'。'+f.hint)
 on(host,'keydown',e=>{
  if(e.key!=='Enter')return
  e.stopPropagation();e.preventDefault();tap(418,202,false,true);mark();draw()
 })
 function fit(){
  if(!alive||!host.clientWidth)return
  const s=min(2.25,max(1,host.clientWidth*min(2,window.devicePixelRatio||1)/W))
  canvas.width=Math.round(W*s);canvas.height=Math.round(H*s)
  draw()
 }
 const ro=new ResizeObserver(fit);ro.observe(host)
 if(extra)on(extra,'load',()=>draw())
 fit();mark();loop(draw);host.dataset.ready='true'
 attach(()=>{alive=false;ro.disconnect();inkCache.clear();bodies.clear()})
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
  put(bg(f.key)+canvas)
  mountCinema({host,f,canvas:q('.fxScreen'),image:q('.fxPhoto'),on,loop,attach,paused:()=>held,touring:()=>autoplay&&showroom&&!!host.closest('.screenArea')})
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

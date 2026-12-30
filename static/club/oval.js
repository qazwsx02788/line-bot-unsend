"use strict";
// The game uses one clockwise ring. Rotate the view, never the turn order.
const Oval = (() => {
 const clamp=(a,x,b)=>Math.max(a,Math.min(x,b));
 const gold=["#fff4b9","#d19338","#ffdf83","#7e451a"];
 const velvet=["#a92d40","#155789","#087969","#693c99","#b04c18","#26507a"];
 const money=x=>"$"+Math.abs(x).toLocaleString("zh-TW");
 const signed=x=>(x>0?"+":x<0?"−":"")+money(x);
 // The server has settled before the first flip. Keep the prior total visible
 // until everyone's cards are face up, including after a reconnect.
 function runningTotal(p,revealing){
  return (p.net??0)-(revealing?(p.delta??0):0)
 }
 const family='"Microsoft JhengHei","PingFang TC",sans-serif';
 function clock(s,now){
  const t=s.reveal, count=s.hands.length;
  const progress=!t?count:(now-t.start)/t.step;
  const dealing=s.deal?(now-s.deal.start)/s.deal.duration:1;
  const remaining=s.deadline?Math.max(0,Math.ceil((s.deadline-now)/1000)):null;
  return {progress,turn:Math.floor(progress),playing:s.finished&&progress<count,dealing,remaining}
 }
 function layout(w,h,players){
  const n=players.length, at=Math.max(0,players.findIndex(p=>p.me));
  const spots=[],dense=n>10,portrait=w<h;
  const top=n===1?0:n===2?1:n===3?2:n<9?(n%2?2:1):(n%2?2:3);
  const bottom=dense&&n>=15?3:1;
  const sides=(n-top-bottom)/2;
  const band=h*(dense?.17:n>=8?.20:n>=6?.235:.295);
  const foot=h*(dense?.17:n>=8?.235:n>=6?.26:.315);
  const step=(h-band-foot)/Math.max(sides,1);
  const sideWidth=Math.min(w*(portrait?.322:.275),dense?215:246);
  const margin=Math.min(w*.038,14);
  const edge=sideWidth/2+margin*.55;
  function spot(x,y,width,height,base=false){
   const player=players[(spots.length+at)%n];
   spots.push({player,x,y,width,height,base})
  }
  const bottomSpot=i=>spot(w*(.5+i*.33),h-foot/2,w*(bottom===3?.31:.73),foot,true);
  bottomSpot(0);
  if(bottom===3)bottomSpot(-1);
  for(let i=sides-1;i>=0;i--)spot(edge,band+step*(i+.5),sideWidth,step);
  for(let i=0;i<top;i++)spot(w*(.5+(i-(top-1)/2)*(top===3?.32:portrait?.45:.36)),band/2,w*(top===3?.307:portrait?.4:.33),band);
  for(let i=0;i<sides;i++)spot(w-edge,band+step*(i+.5),sideWidth,step);
  if(bottom===3)bottomSpot(1);
  return {spots,midY:(band+h-foot)/2,midW:w-2*sideWidth-margin*1.5,midH:h-band-foot}
 }
 function grad(c,y,h,colors){
  const g=c.createLinearGradient(0,y,0,y+h);
  colors.forEach((v,i)=>g.addColorStop(i/(colors.length-1),v));return g
 }
 function box(c,x,y,w,h,r,fill,border,line=1){
  const a=Math.min(w/2,h/2,r);
  c.beginPath();c.moveTo(x+a,y);c.arcTo(x+w,y,x+w,y+h,a);c.arcTo(x+w,y+h,x,y+h,a);
  c.arcTo(x,y+h,x,y,a);c.arcTo(x,y,x+w,y,a);c.closePath();
  if(fill){c.fillStyle=fill;c.fill()}
  if(border){c.strokeStyle=border;c.lineWidth=line;c.stroke()}
 }
 function disc(c,x,y,r,color,stroke,line=1){
  c.beginPath();c.arc(x,y,r,0,2*Math.PI);c.fillStyle=color;c.fill();
  if(stroke){c.strokeStyle=stroke;c.lineWidth=line;c.stroke()}
 }
 function label(c,text,x,y,size,color,width,weight=700){
  c.fillStyle=color;c.font=weight+' '+size+'px '+family;
  c.textAlign="center";c.textBaseline="middle";c.fillText(text,x,y,width)
 }
 function trim(c,text,size,width){
  c.font="700 "+size+"px "+family;
  const chars=Array.from(text);
  if(c.measureText(text).width<=width)return text;
  while(chars.length>1&&c.measureText(chars.join("")+"…").width>width)chars.pop();
  return chars.join("")+"…"
 }
 // Wood, recessed leather and brass rail. Redraw this layer only after resize.
 function surface(c,w,h){
  const d=Math.min(w,h), r=d*.35, b=d*.064, x=w*.065, y=h*.115, W=w-2*x,H=h-2*y;
  c.save();
  let seed=47;
  function random(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
  function layer(inset,colors,offset=0){
   box(c,x+inset,y+inset+offset,W-2*inset,H-2*inset,r-inset,grad(c,y+inset,H-inset*2,colors))
  }
  c.shadowColor="#08020a";c.shadowBlur=d*.04;c.shadowOffsetY=d*.036;
  layer(0,["#21131a","#411410","#23090d"],b*.38);
  c.shadowBlur=c.shadowOffsetY=0;
  layer(0,gold,b*.18);
  layer(0,["#fff5c7","#b26021","#632a1f","#e7a550","#53210d"]);
  layer(2,["#cb5731","#6c101b","#360913","#771725","#c84d24","#511012"]);
  layer(b*.79,["#552309","#f9c671","#753009","#ffd987","#a04714"]);
  layer(b*.93,["#572715","#f4b45e","#683114"]);
  layer(b,["#be6a20","#f7c467","#eeb159","#dc8e36","#bc651d"]);
  c.save();c.clip();
  const light=c.createRadialGradient(w*.5,y+H*.33,0,w*.5,y+H*.33,W*.57);
  light.addColorStop(0,"#fff1a055");light.addColorStop(1,"#98430844");
  c.fillStyle=light;c.fillRect(x,y,W,H);
  for(let i=0;i<d*2;i++){
   const a=random()*w,t=random()*h;
   c.beginPath();c.moveTo(a,t);c.bezierCurveTo(a+w*.06,t+random()*4,a+w*.18,t-4,a+w*.39,t);
   c.lineWidth=random()*1.1;c.strokeStyle=i%2?"#89400b11":"#fffad514";c.stroke()
  }
  c.shadowColor="#5b2100";c.shadowBlur=b*.6;
  box(c,x+b-3,y+b-3,W-2*b+6,H-2*b+6,r-b,null,"#66340c",6);
  c.restore();
  for(const inset of [b*1.48,b*1.59,b*.38]){
   c.setLineDash(inset<b?[3,4]:[]);
   box(c,x+inset,y+inset,W-2*inset,H-2*inset,r-inset,null,inset<b?"#ffc77888":"#90522469",1);
  }
  c.setLineDash([]);
  for(const u of [.36,.64]){
   for(const v of [y+b*.4,y+H-b*.4]){
    box(c,x+W*u-b*.16,v-b*.42,b*.32,b*.84,2,grad(c,v-b*.4,b*.8,gold),"#622908");
    disc(c,x+W*u,v,b*.06,"#8c4a14","#ffe385")
   }
  }
  c.restore()
 }
 // Carved ivory body, green bamboo base and inset, concentric circle suit.
 function mahjong(c,w,h,face){
  const x=-w/2,y=-h*.49,H=h*.86,r=w*.105;
  box(c,x,y+h*.13,w,H,r,grad(c,y,h,["#82dfb7","#0d966f","#055942"]),"#094b38",.8);
  c.shadowBlur=c.shadowOffsetY=0;
  box(c,x,y+h*.068,w,H,r,grad(c,y,h,["#fffbde","#e7d7a6","#ad925e"]),"#a28657",.7);
  box(c,x,y,w,H,r,grad(c,y,H,face?["#fffef1","#f7efd9","#fff9e7"]:["#63d5a0","#158569","#0a644c"]),face?"#d6c8a2":"#d7ffe1",1);
  box(c,x+2,y+2,w-4,H-4,r*.9,null,face?"#fffffc":"#ffffff45",.85);
  if(!face)return;
  const n=Number(face[1]),mid=y+H/2;
  const blue="#173e80",red="#bf1d2b",green="#087050";
  if(!n){
   for(const a of [.14,.20]){
    box(c,x+w*a,y+w*a,w*(1-2*a),H-w*2*a,w*.033,null,blue,w*(a===.14?.048:.02))
   }
   return
  }
  const dots=[
   [],[[0,0,green]], [[0,-1,green],[0,1,blue]],
   [[-1,-1,blue],[0,0,red],[1,1,green]],
   [[-1,-1,blue],[1,-1,green],[-1,1,green],[1,1,blue]]
  ];
  dots[5]=[...dots[4],[0,0,red]];
  dots[6]=[-1,0,1].flatMap(j=>[-1,1].map(i=>[i,j,j===-1?green:red]));
  dots[7]=[[-1,-1,green],[0,-.65,green],[1,-.3,green],[-1,.36,red],[1,.36,red],[-1,1,red],[1,1,red]];
  dots[8]=[-1,-.33,.33,1].flatMap(j=>[-1,1].map(i=>[i,j,blue]));
  dots[9]=[-1,0,1].flatMap(j=>[-1,0,1].map(i=>[i,j,[blue,red,green][j+1]]));
  for(const [col,row,color] of dots[n]){
   const X=col*w*(n===9?.287:n===3?.205:.218);
   const Y=mid+row*H*(n===2?.217:n>=7?.337:.294);
   const R=w*[0,.36,.206,.154,.183,.165,.152,.124,.122,.121][n];
   disc(c,X,Y+R*.11,R,"#fff","#fff9e4",.7);
   disc(c,X,Y,R,color);
   disc(c,X,Y,R*.65,"#fff9e5");
   disc(c,X,Y,R*.47,n===1?red:color);
   if(n===1){
    disc(c,X,Y,R*.27,"#ffefd8");disc(c,X,Y,R*.17,red);
    for(let i=0;i<12;i++)disc(c,X+R*.83*Math.cos(i*Math.PI/6),Y+R*.83*Math.sin(i*Math.PI/6),R*.065,"#fff2b6")
   }else disc(c,X,Y,R*.14,"#fff7ce")
  }
 }
 function flight(c,frame,p,i,cx,cy,angle,w,h,reduced){
  const j=i*frame.count+p.turn;
  const collecting=frame.collect!=null;
  let t=collecting?frame.collect:frame.dealing;
  const last=frame.count*frame.cardsPerSeat-1;
  const order=collecting?last-j:j;
  t=clamp(0,(t-.78*order/Math.max(1,last))/.22,1);
  if(collecting)t=1-t;
  if(t<=0)return false;
  if(reduced)t=1;
  const u=1-(1-t)**2;
  const lift=Math.sin(Math.PI*t);
  c.translate(frame.x+(cx-frame.x)*u,frame.y+(cy-frame.y)*u-lift*h*.47);
  c.rotate(angle*u+(1-u)*.55+lift*.23);
  const size=.5+.5*u;
  c.scale(size,size);
  return true
 }
 function showSeat(c,s,spot,frame,image,reduced){
  const {player:p,x,y,width:w,height:h,base}=spot;
  const tile=s.mode==="tile", hand=s.hands[p.turn], on=p.turn===frame.turn&&!!hand;
  const elapsed=hand?frame.progress-p.turn:-1;
  const half=s.mode==="half",acting=s.half&&frame.dealing>=1&&s.half.active===p.turn;
  const active=acting||on&&frame.playing,shown=elapsed>=.78&&frame.collect==null;
  const flat=h<76&&tile&&w>164;
  const wide=base&&w>390&&h>66;
  const badge=Math.min(56,w*.38,Math.max(33,h*(flat?.68:.36)));
  const plateW=Math.min(w*(flat?.59:.96),badge*3.65,wide?w*.32:205);
  const gap=Math.min(6,h*.042);
  const area=flat?w-plateW-6:wide?w-plateW*2-8:w*.95;
  const ch=Math.min((flat?h*.8:wide?h*.79:(h-badge-3*gap)*.88),area/(tile?1.56:base?2.59:2.02),base?144:95);
  const cw=ch*(tile?.74:.675);
  const px=wide?x-w*.5+plateW*.5:flat?x-w*.5+plateW*.5:x;
  const py=wide||flat?y:y+(base?1:-1)*(ch*.54+gap*.7);
  const cx=flat?x+w*.5-area*.5:x,cy=wide||flat?y:y+(base?-1:1)*(badge*.5+gap*.6);
  const a=badge*.47,left=px-plateW/2,ax=left+a;
  frame.anchors.push({speaker:p.speaker,me:p.me,x:ax,y:py,r:a,
   edge:wide?left+plateW:x+w/2,side:!base&&y>h/2});
  const total=runningTotal(p,frame.playing);
  const triple=!!s.banker;
  const nameSize=clamp(9,badge*(triple?.29:.34),17);
  const ty=py-badge*(triple?.29:.18),subY=triple?py:py+badge*.2;
  const tx=left+badge+(plateW-badge)*.5;
  const txW=plateW-badge-12;
  const settled=s.finished&&!frame.playing&&p.delta!=null;
  const waiting=s.deal&&frame.dealing>=1;
  const action=half?(acting?"要牌中":p.ready?"已停牌":"等待中"):(p.ready?"已組好":"組牌中");
  const sub=settled?(triple?"本局 ":"")+signed(p.delta):waiting?action:p.bet?money(p.bet[1]):p.host?"坐莊":s.banker?"待下注":"已入座";
  c.save();
  c.shadowBlur=active?15:4;c.shadowColor=active?"#fffe92":"#220617bb";c.shadowOffsetY=active?0:2;
  box(c,left,py-a,plateW,a*2,a,grad(c,py-a,a*2,active?["#9c4110","#51120e"]:["#412026","#180e19"]),active?"#fff6a5":"#d69b4c",active?2:1);
  c.shadowBlur=c.shadowOffsetY=0;
  const color=velvet[(Array.from(p.name)[0]?.codePointAt(0)||0)%velvet.length];
  disc(c,ax,py,a,grad(c,py-a,a*2,[color,"#140f24"]),grad(c,py-a,2*a,gold),2);
  const portrait=p.photo&&image(p.photo);
  if(portrait){
   c.save();c.clip();
   const side=Math.min(portrait.width,portrait.height);
   c.drawImage(portrait,(portrait.width-side)/2,(portrait.height-side)/2,side,side,ax-a,py-a,2*a,2*a);c.restore()
  }else{
   disc(c,ax,py,a*.83,"#ffffff08","#ffda8650");
   label(c,p.me?"你":Array.from(p.name)[0]||"客",ax,py,a*1.02,"#fff2c9",a*1.45)
  }
  label(c,trim(c,p.name,nameSize,txW),tx,ty,nameSize,"#fff6e5",txW);
  const subColor=settled?(p.delta<0?"#ff908b":p.delta>0?"#6cffd1":"#fff3c5"):waiting&&p.ready?"#6cffd1":"#ffda82";
  const subSize=clamp(9,badge*(triple?.272:.32),16);
  c.font="700 "+subSize+"px "+family;
  const subWidth=c.measureText(sub).width;
  const chip=!waiting&&p.bet&&(!s.finished||frame.playing)&&subWidth+subSize*1.5<txW;
  if(chip){
   const rx=tx-subWidth/2-2,ry=subY;
   disc(c,rx,ry,subSize*.48,"#dc8421","#ffdf91");
   disc(c,rx,ry,subSize*.31,"#ffc958","#ad6113");
  }
  label(c,sub,tx+(chip?subSize*.63:0),subY,subSize,subColor,txW);
  if(triple){
   label(c,"總計 "+signed(total),tx,py+badge*.287,subSize,total>0?"#6cffd1":total<0?"#ff9898":"#ffe1ac",txW)
  }
  if(p.host){
   const radius=Math.max(9,a*.48),bx=ax+a*.8,by=py-a*.63;
   disc(c,bx,by,radius,"#c11921","#ffdf70",1.8);
   label(c,"莊",bx,by,radius*1.4,"#fff2a5",radius*1.6,900)
  }
  const count=tile?2:half?(hand?.cards.length??(frame.dealing<1?1:1+p.up.length)):5;
  const spacing=tile?1.12:base?.68:.477;
  if(!tile&&!s.deal&&!s.finished){c.restore();return}
  if(!tile&&!half&&s.deal&&frame.dealing>=1&&p.me&&s.private.length){
   frame.rack={x:cx,y:cy,height:Math.min(ch*1.08,(wide?area:w)/3.68)};
   c.restore();return
  }
  for(let i=0;i<count;i++){
   const pos=i-(count-1)/2;
   const t=clamp(0,(elapsed-.38*i/Math.max(1,count-1))/.38,1);
   const face=reduced?shown:t>=.5;
   const flip=reduced?1:Math.cos(Math.PI*t);
   const exposed=half&&frame.dealing>=1&&(!hand||i>0||p.me);
   const key=exposed?(hand?hand.cards[i]:p.me?s.private[i]:p.up[i-1]||"back"):face?hand.cards[i]:tile?"jade":"back";
   const art=tile?null:image(key);
   c.save();
   const targetX=cx+pos*cw*spacing,targetY=cy+Math.abs(pos)*ch*.026;
   const angle=pos*(tile?.015:base?.091:.059);
   if(!tile&&(frame.dealing<1||frame.collect!=null)){
    if(!flight(c,frame,p,i,targetX,targetY,angle,cw,ch,reduced)){c.restore();continue}
   }else if(!reduced&&frame.hit&&frame.hit.turn===p.turn&&i===count-1){
    const t=frame.hit.progress,u=1-(1-t)**3;
    c.translate(frame.x+(targetX-frame.x)*u,frame.y+(targetY-frame.y)*u-ch*.32*Math.sin(t*Math.PI));
    c.rotate(angle*u-.28*(1-u));c.scale(.62+.38*u,.62+.38*u)
   }else{
    c.translate(targetX,targetY-(reduced||exposed?0:ch*.11*Math.sin(t*Math.PI)));
    c.rotate(angle)
   }
   c.scale(exposed?1:Math.max(.025,Math.abs(flip)),1);
   c.shadowColor="#29091696";c.shadowOffsetY=ch*.04;c.shadowBlur=ch*.06;
   if(tile)mahjong(c,cw,ch,face?key:null);
   else if(art)c.drawImage(art,-cw/2,-ch/2,cw,ch);
   else{
    box(c,-cw/2,-ch/2,cw,ch,cw*.1,face?"#fff9de":"#801124","#ffe394");
    c.shadowBlur=c.shadowOffsetY=0;
    const visible=key!=="back";
    label(c,visible?faceName(key):"♦",visible?-cw*.26:0,visible?-ch*.32:0,cw*.34,visible?"#6b1123":"#fbcb76",cw*.8)
   }
   c.restore()
  }
  if(shown||half&&p.me&&frame.dealing>=1&&frame.collect==null&&(s.half||hand)){
   const score=hand?hand.score:s.half.score;
   const sy=cy+ch*(tile?.46:.36),fs=clamp(10,ch*.24,19);
   const sw=Math.min(area*.94,Math.max(3,score.length+1)*fs);
   box(c,cx-sw*.5,sy-fs*.69,sw,fs*1.4,fs*.36,grad(c,sy-fs,fs*2,["#772216","#330a16"]),"#ffc454",1.2);
   label(c,score,cx,sy,fs,"#ffec9c",sw-4,900)
  }
  c.restore()
 }
 function status(s,frame){
  if(!s.banker)return "等待坐莊";
  if(frame.collect!=null)return "收牌中";
  if(s.deal){
   if(frame.dealing<1)return "發牌中";
   if(s.half)return s.half.myTurn?"輪到你":s.seats.find(p=>p.turn===s.half.active).name+" 操作";
   const ready=s.seats.filter(p=>p.seated&&p.ready).length;
   return "組牌 "+ready+" / "+(s.bets+1)
  }
  if(frame.playing)return frame.turn<0?"準備開牌":s.hands[frame.turn].title+" 開牌";
  if(s.finished)return s.delta==null?"本局結算":s.delta===0?"本局平手":signed(s.delta);
  if(s.locked)return "已封盤";
  return s.mine?"已押 "+money(s.mine[1]):s.host?s.bets+" 人下注":"等待下注"
 }
 function paint(c,w,h,s,mode,frame,image,reduced){
  const ring=s.seats.filter(p=>p.seated);
  const {spots,midY:y,midW,midH}=layout(w,h,ring);
  const x=w/2, fs=Math.min(midW*.176,midH*.23,38);
  const ribbon=Math.min(w*.36,midW,295);
  const stack=mode!=="tile"&&(frame.dealing<1||frame.collect!=null||!s.deal&&!s.finished);
  if(!stack){
  c.save();
  c.translate(x,y-fs*1.26);
  c.scale(fs/28,fs/28);
  c.fillStyle="#8c460fc4";c.beginPath();
  c.moveTo(-17,-10);c.lineTo(-7,-3);c.lineTo(0,-15);c.lineTo(7,-3);c.lineTo(17,-10);
  c.lineTo(12,4);c.lineTo(-12,4);c.closePath();c.fill();
  c.fillRect(-12,6,24,2);c.restore();
  label(c,mode==="tile"?"推 筒 子":mode==="half"?"十 點 半":"妞 妞",x,y-fs*.32,fs,"#753509ca",midW*.86,900);
  }
  const message=status(s,frame);
  const size=clamp(11,ribbon*.092,21);
  const Y=y+fs*(stack?1.16:.85);
  const g=c.createLinearGradient(x-ribbon/2,0,x+ribbon/2,0);
  ["#47121a00","#581c12f0","#340d16","#581c12f0","#47121a00"].forEach((v,i)=>g.addColorStop(i/4,v));
  box(c,x-ribbon*.5,Y-size*.96,ribbon,size*1.92,1,g,"#ffdf9766");
  label(c,trim(c,message,size,ribbon*.87),x,Y,size,"#fff0b2",ribbon*.87);
  if(frame.playing&&frame.turn>=0&&midH>size*6){
   const count=s.hands.length;
   label(c,(frame.turn+1)+"  /  "+count,x,Y+size*1.65,size*.85,"#622513",ribbon)
  }
  frame.x=x;frame.y=y-fs*.65;frame.count=ring.length;frame.rack=null;
  frame.cardsPerSeat=mode==="half"&&frame.collect==null?1:5;
  if(stack){
   const back=image("back");
   if(back){
    const ch=Math.min(74,midH*.47,midW*.63);
    c.save();c.translate(frame.x,frame.y-ch*.16);c.rotate(-.12);
    c.shadowColor="#39162180";c.shadowBlur=4;
    for(let i=4;i>=0;i--)c.drawImage(back,-ch*.34+i*1.3,-ch*.5+i,ch*.68,ch);
    c.restore()
   }
  }
  frame.anchors=[];
  for(const spot of spots)showSeat(c,s,spot,frame,image,reduced)
 }
 let seatListener;
 function onSeats(fn){seatListener=fn}
 let layer,ratio,model,game,frame,request=0;
 const images=new Map();
 function getImage(key){
  if(!images.has(key)){
   const img=new Image();img.referrerPolicy="no-referrer";
   img.onload=()=>{if(!request)request=requestAnimationFrame(draw)};
   img.src=key.startsWith("https://")?key:"/club/art/"+key+".png";
   images.set(key,img)
  }
  const img=images.get(key);
  return img.naturalWidth?img:null
 }
 function draw(){
  request=0;
  if(!model)return;
  const el=document.getElementById("oval"), w=el.clientWidth,h=el.clientHeight;
  if(!w||!h)return;
  const dpr=Math.min(2,window.devicePixelRatio||1);
  if(!layer||ratio!==dpr||el.width!==Math.round(w*dpr)||el.height!==Math.round(h*dpr)){
   ratio=dpr;layer=document.createElement("canvas");
   el.width=layer.width=Math.round(w*dpr);el.height=layer.height=Math.round(h*dpr);
   const b=layer.getContext("2d");b.scale(ratio,ratio);surface(b,w,h)
  }
  const c=el.getContext("2d");
  c.setTransform(1,0,0,1,0,0);c.clearRect(0,0,el.width,el.height);c.drawImage(layer,0,0);
  c.scale(ratio,ratio);paint(c,w,h,model,game,frame,getImage,window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  seatListener?.(frame.anchors,w,h);
  if(frame.rack){
   const el=document.getElementById("rack");
   el.style.left=frame.rack.x+"px";el.style.top=frame.rack.y+"px";
   el.style.height=frame.rack.height+"px"
  }
 }
 function update(s,mode,current){
  if(model!==s){
   for(const k of images.keys())if(k.startsWith("https://")&&!s?.seats.some(p=>p.photo===k))images.delete(k);
   if(s?.mode==="niu"||s?.mode==="half"){
    for(const h of s.hands)h.cards.forEach(getImage);
    for(const p of s.seats)p.up.forEach(getImage);
    s.private.forEach(getImage)
   }
  }
  model=s;game=mode;frame=current;
  if(!model)seatListener?.([],0,0);
  if(!request)draw()
 }
 if(typeof window!=="undefined"&&window.addEventListener){
  window.addEventListener("resize",draw);
  if(window.ResizeObserver)new ResizeObserver(draw).observe(document.getElementById("oval"))
 }
 return {update,clock,status,layout,surface,paint,runningTotal,onSeats}
})();

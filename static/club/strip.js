// Original night skyline, built from projected hotel facades and animated searchlights.
function skyline(){
 const cv=document.getElementById("city"),w=cv.clientWidth,h=cv.clientHeight,d=Math.min(devicePixelRatio||1,2),ctx=cv.getContext("2d");
 cv.width=w*d;cv.height=h*d;ctx.scale(d,d);
 let seed=4913;function rand(){seed=(seed*16807)%2147483647;return seed/2147483647}
 function rect(x,y,width,height,color){ctx.fillStyle=color;ctx.fillRect(x,y,width,height)}
 function line(x,y,u,v,col,t=1){ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(u,v);ctx.strokeStyle=col;ctx.lineWidth=t;ctx.stroke()}
 function light(x,y,r,col){
 const g=ctx.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,col);g.addColorStop(1,"transparent");rect(x-r,y-r,2*r,2*r,g)
 }
 const sky=ctx.createLinearGradient(0,0,0,h);
 ["#09091d","#291247","#832164","#fe6057","#620c46","#1e1039","#090815"].forEach((c,i)=>sky.addColorStop(i/6,c));
 rect(0,0,w,h,sky);
 const small=w<760,base=small?300:h*.58,scale=small?.55:Math.min(1.12,h/770);
 for(let i=0;i<240;i++){
  const x=rand()*w,y=rand()*base,r=rand()*1.55;
  rect(x,y,r,r,"#fff4bb9a");if(i%15===0)light(x,y,7,"#ffc480ad");
 }
 ctx.globalCompositeOperation="screen";
 for(let i=0;i<9;i++){
 const x=rand()*w,u=x+(rand()-.5)*w*.7;
 const l=ctx.createLinearGradient(x,base,0,28);l.addColorStop(0,"#facbee66");l.addColorStop(1,"transparent");
 ctx.beginPath();ctx.moveTo(x,base);ctx.lineTo(u-30,32);ctx.lineTo(u+30,32);ctx.fillStyle=l;ctx.fill();
 }
 ctx.globalCompositeOperation="source-over";
 for(let i=0;i<3;i++){
  const x=i===0?w*.13:i===1?w*.83:w*.31,y=base*(.33+i*.08);
  ctx.save();ctx.translate(x,y);ctx.scale(scale,scale);
  const color=["#ffad55","#fc5cad","#8becff"][i];
  light(0,0,76,color+"50");
  for(let j=0;j<58;j++){
   const a=j*.109,len=30+rand()*41;
   for(let k=1;k<=6;k++){
    const r=k*len/6;ctx.globalAlpha=.25+rand()*.66;
    line(Math.sin(a)*r,Math.cos(a)*r+.003*r*r,Math.sin(a)*(r+3),Math.cos(a)*(r+3)+.003*r*r,color,rand()*1.8);
   }
  }
  ctx.restore()
 }
 ctx.save();ctx.translate(0,base);ctx.scale(scale,scale);
 const W=w/scale;
 function hotel(x,y,width,color,tilt){
  ctx.save();ctx.translate(x,0);ctx.transform(1,tilt,0,1,0,0);
  rect(0,-y,width,y+30,"#1e1233");
  for(let a=4;a<width-2;a+=6)for(let b=6;b<y;b+=8){
   let c=rand();rect(a,-y+b,3.5,4,c<.14?"#ffd793":c<.55?color+"a6":c<.8?"#41244e":"#ffe49c55")
  }
  ctx.shadowColor=color;ctx.shadowBlur=7;rect(0,-y,width,3,color);
  rect(0,-y+6,width,1,"#ffdb9f");rect(0,-y,2,y,color);rect(width-2,-y,2,y,color);ctx.restore()
 }
 for(let x=-20;x<W;x+=28+rand()*30)hotel(x,70+rand()*165,48,["#ee4477","#ffad55","#795df4"][Math.floor(rand()*3)],0);
 for(let i=0;i<2;i++){
 ctx.save();if(i){ctx.translate(W,0);ctx.scale(-1,1)}
 const start=small?10:22;
 hotel(start,253,48,i?"#f1a048":"#8a76ff",-.25);hotel(start+48,265,79,i?"#ff5871":"#b156f1",.12);
 hotel(0,193,76,"#fd495c",.16);
 const x=small?166:206;
 if(i){
  ctx.save();ctx.translate(x,-172);
  for(let r=90;r<98;r+=6){ctx.beginPath();ctx.arc(0,0,r,0,Math.PI*2);ctx.strokeStyle="#f8a4ee";ctx.lineWidth=2;ctx.stroke()}
  for(let j=0;j<42;j++){ctx.rotate(Math.PI/21);line(0,0,0,90,"#ffbee743");rect(-2,-98,5,6,j%2?"#ffeebc":"#ff78c2")}
  line(0,0,-48,190,"#eb78b3",6);line(0,0,48,190,"#eb78b3",6);light(0,0,23,"#fffad8");ctx.restore()
 }else{
  const y=small?298:319;ctx.save();ctx.translate(x,0);
  for(const k of [-1,1]){
   for(let j=1;j<y;j+=7){
    const f=j/y,xx=k*(4+58*f**4);line(xx,j-y,-xx,j-y,"#ffd881",1.3);
    line(xx,j-y,k*(8+58*((j+15)/y)**4),j-y+13,"#ff8b4e",2)
   }
  }
  rect(-28,-y*.43,56,8,"#f9a24f");rect(-13,-y+58,26,8,"#ffdf89");
  line(0,-y,0,-y-19,"#ffe7a1",2);light(0,-y-20,18,"#ffbd50");ctx.restore();
 }
 for(let j=0;j<8;j++)hotel(rand()*340,25+rand()*90,32+rand()*58,rand()>.5?"#ff9944":"#e458b5",-.12);
 ctx.restore();
 }
 rect(0,0,W,560,"#141026");
 for(let i=0;i<W;i+=2){
 let c=["#ff9b3d","#d431bf","#2f79ed","#ac4fef"][Math.floor(rand()*4)];
 for(let y=0;y<rand()*100+48;y+=3){ctx.globalAlpha=(1-y/166)*rand();rect(i+rand()*6,y,rand()*9,2,c)}
 }
 ctx.globalAlpha=1;
 for(let i=0;i<2;i++){
 ctx.save();if(i){ctx.translate(W,0);ctx.scale(-1,1)}ctx.translate(40,-137);
 for(let j=0;j<16;j++){
  ctx.rotate(.41);const len=70+rand()*76;
  for(let t=0;t<len;t+=2){
   const k=t/len,y=t*t*.003;
   line(t,y,t+7,y+Math.sin(k*Math.PI)*(13+rand()*18),"#100923",2.4);
   line(t,y,t+6,y-Math.sin(k*Math.PI)*8,"#190d2b",2)
  }
 }
 ctx.restore();
 line(i?W-40:40,-139,i?W+14:-14,116,"#130b24",13)
 }
 ctx.restore();
}
skyline();
let skyResize;
window.addEventListener("resize",()=>{clearTimeout(skyResize);skyResize=setTimeout(skyline,180)});

"use strict";
const PokerTable=(()=>{
 const help="首手隨機抽莊位，之後輪替。伺服器每手用安全亂數洗 52 張牌，發牌後不換牌序。電腦只看自己的手牌與公開資訊。每人兩張底牌，桌面依序翻出三張、一張、一張公共牌，從七張選最強五張。D 是輪流移動的莊位，桌主負責開桌與發牌。兩人時 D 下小盲，翻牌前先行動。\n\n輪到你時可過牌、跟注、加注、全押或棄牌。加注輸入本輪累計要押到的總額。全押只比自己有份的底池，平手均分，零頭從莊位左側起分。\n\n牌型由大到小：同花順、四條、葫蘆、同花、順子、三條、兩對、一對、高牌。A 可接 2、3、4、5。\n\n群組每手按淨輸贏記帳，沒有抽水。帶入只設定可用籌碼，輸光可重新帶入。入座即準備，下一手請再按準備。每次 30 秒，逾時能過就過，否則棄牌。試玩不限時、不入帳。";
 let last=null,timers=[],anchors=[];
 function clear(){
  for(const id of timers)clearTimeout(id);
  timers=[];anchors=[];last=null;
  $("hall").classList.toggle("holdem",false);
  $("pokerTable").hidden=$("pokerActions").hidden=true;
  $("pokerSeats").replaceChildren();$("pokerBoard").replaceChildren();$("pokerActions").replaceChildren()
 }
 function position(){
  if(!anchors.length)return;
  const b=$("pokerTable").getBoundingClientRect();
  if(!b.width)return;
  const points=anchors.map(({avatar,p,side})=>{
   const a=avatar.getBoundingClientRect(),x=a.left+a.width/2-b.left;
   return {x,y:a.top+a.height/2-b.top,r:a.width/2,side,me:p.me,speaker:p.speaker,edge:Math.min(b.width,x+b.width*.30)}
  });
  tableChat.position(points,b.width,b.height)
 }
 if(window.ResizeObserver)new ResizeObserver(position).observe(document.getElementById("pokerTable"));
 else window.addEventListener?.("resize",position);
 function card(face,delay,kind=""){
  const el=node("span","pCard "+kind);
  if(face&&face!=="back"){
   el.classList.toggle("pRed","hd".includes(face[0]));
   el.append(node("b","",face[1]==="T"?"10":face[1]),node("i","",faceName(face)[0]));
   el.setAttribute("aria-label",faceName(face))
  }else el.classList.toggle(face?"pBack":"pBlank",true);
  if(delay!=null){el.style.animationDelay=delay+"ms";el.classList.toggle("pFly",true)}
  return el
 }
 function seat(p,i,n,fresh,flip,delay,gather){
  const top=n===1?0:n%2?2:1,sideCount=(n-top-1)/2;
  const base=i===0,upper=!base&&i>sideCount&&i<=sideCount+top;
  const right=i>sideCount+top,side=!base&&!upper;
  const index=right?i-sideCount-top-1:sideCount-i;
  const y=base?87:upper?11:sideCount===1?48:sideCount===2?30+index*36:24+index*24;
  const x=base?50:upper?50+(i-sideCount-(top+1)/2)*35:right?87:13;
  const el=node("div","pSeat"+(base?" pBase":"")+(p.me?" pSelf":"")+(p.acting?" pActive":"")+(p.folded?" pFolded":"")+(p.delta>0?" pWin":""));
  el.style.left=x+"%";el.style.top=y+"%";
  el.style.setProperty("--dx",(50-x)+"cqw");
  el.style.setProperty("--dy",(50-y)+"cqh");
  const badge=node("div","pBadge"),avatar=node("span","pAvatar",Array.from(p.name)[0]);
  if(p.photo){
   const img=node("img");img.referrerPolicy="no-referrer";img.alt="";img.src=p.photo;
   img.onerror=()=>img.remove();avatar.append(img)
  }
  anchors.push({avatar,p,side});
  const name=node("div","pName");
  name.append(node("b","",p.name),node("strong","",cash(p.stack)));
  badge.append(avatar,name);
  const pair=node("div","pPair");
  if(p.inHand&&!p.folded){
   for(let j=0;j<2;j++){
    const reveal=flip&&p.cards.length&&!p.me;
    const ms=reveal?delay+i*120:fresh?gather+60*(i+j*n):null;
    pair.append(card(p.cards[j]||"back",ms,reveal?"pFlip":""))
   }
  }else pair.append(node("small","",p.folded?"已棄牌":p.stack===0?"等帶入":p.ready?"已準備":"等待準備"));
  const status=p.delta!=null?(p.score?p.score+" ":"")+signed(p.delta):p.acting?"思考中":p.allIn?"全押":p.action;
  const amount=p.delta==null&&p.streetBet?" "+cash(p.streetBet):"";
  el.append(pair,badge,node("div","pStatus "+amountColor(p.delta),status+amount));
  if(p.role)el.append(node("em",right?"pRole pInside":"pRole",p.role.replace(" · ","\n")));
  return el
 }
 function collectCards(table){
  if(!table.querySelectorAll||window.matchMedia("(prefers-reduced-motion: reduce)").matches)return 0;
  const area=table.getBoundingClientRect();
  for(const old of table.querySelectorAll(".pCard:not(.pBlank)")){
   const box=old.getBoundingClientRect(),el=card("back",null);
   const x=box.left-area.left,y=box.top-area.top;
   Object.assign(el.style,{position:"absolute",left:x+"px",top:y+"px",width:box.width+"px",zIndex:2});
   table.append(el);
   const anim=el.animate([{transform:"none"},{transform:"translate("+(area.width/2-x)+"px,"+(area.height/2-y)+"px) rotate(55deg) scale(.45)",opacity:0}],{duration:340,easing:"ease-in"});
   anim.onfinish=()=>el.remove()
  }
  return 350
 }
 function control(text,fn,cls="",disabled=false){
  const b=node("button",cls,text);b.type="button";b.disabled=disabled;b.onclick=fn;return b
 }
 function actions(s,me,players){
  const area=$("pokerActions"),p=s.poker,opt=p.options;
  area.replaceChildren();area.hidden=false;
  const row=node("div","pRow");
  if(!s.locked){
   const count=players.filter(x=>x.ready&&(x.stack||s.practice&&!x.me)).length;
   if(!me)row.append(control(players.length>=9?"座位已滿":"帶入 "+cash(p.buy)+" 入座",()=>move("join"),"gold",players.length>=9));
   else{
    if(!s.host)row.append(control("起身",()=>move("leave")));
    if(!me.stack)row.append(control("重新帶入 "+cash(p.buy),()=>move("rebuy"),"gold"));
    else if(s.host)row.append(control(count<2?"等待玩家準備":s.finished?"發下一手":"開始發牌",()=>move("start"),"gold",count<2));
    else row.append(control(me.ready?"已準備，等發牌":"準備下一手",()=>move("ready"),"gold",me.ready))
   }
   $("count").textContent=players.length+" / 9 人入座　·　"+count+" 人準備";
  }else if(opt){
   const send=(op,amount)=>{if(s===state)return move(op,{seq:p.seq,amount})};
   const all=()=>modal("確定全押？","將剩下的 "+cash(me.stack)+" 全部投入本手。","全押",()=>send("allin"));
   row.append(control("棄牌",()=>send("fold"),"pDanger"),
    control(opt.call?opt.call===me.stack?"跟注全押 "+cash(opt.call):"跟注 "+cash(opt.call):"過牌",
     opt.call===me.stack?all:()=>send(opt.call?"call":"check"),"gold"));
   if(opt.canRaise){
    row.append(control("全押",all,"pAll"));
    if(opt.maximum>opt.minimum){
     const raise=node("div","pRaise"),range=node("input"),input=node("input");
     range.type="range";range.min=opt.minimum;range.max=opt.maximum;range.value=opt.minimum;
     range.setAttribute("aria-label","加注總額滑桿");input.inputMode="numeric";input.value=opt.minimum;
     input.setAttribute("aria-label","本輪下注總額");
     range.oninput=()=>input.value=range.value;input.oninput=()=>range.value=input.value;
     const submit=()=>{
      const amount=Number(input.value);
      if(!Number.isSafeInteger(amount)||amount<opt.minimum||amount>opt.maximum)return toast("請輸入 "+cash(opt.minimum)+" 到 "+cash(opt.maximum));
      return amount===opt.maximum?all():send("raise",amount)
     };
     raise.append(node("span","",p.high?"加至":"下注"),range,input,control("確認",submit,"pConfirm"));
     area.append(raise)
    }
   }
  }
  if(row.children.length)area.append(row);
  area.hidden=!area.children.length
 }
 function render(s){
  const p=s.poker,table=$("pokerTable");
  const gather=p&&last?.done&&last.key!==s.id+"/"+s.number&&s.locked?collectCards(table):0;
  for(const id of timers)clearTimeout(id);
  timers=[];
  $("hall").classList.toggle("pOpening",false);
  $("hall").classList.toggle("seated",true);$("hall").classList.toggle("holdem",true);
  table.hidden=false;
  for(const k of ["primary","secondary","stakes","odds"])$(k).hidden=true;
  $("count").hidden=false;$("count").textContent="";
  $("pokerSetup").hidden=!!p;$("pokerCenter").hidden=!p;
  $("pokerSeats").replaceChildren();$("pokerBoard").replaceChildren();
  $("more").replaceChildren();$("pokerActions").hidden=true;
  $("people").hidden=!p;$("exit").disabled=s.locked&&!s.practice;
  $("house").textContent=p?"盲注 "+cash(p.small)+" / "+cash(p.big):"無限注 · 德州撲克";
  $("counter").textContent=p?"第 "+s.number+" 手 · 餘 "+s.left+" 張":"每手重洗 52 張";
  $("note").textContent=s.practice?"四位電腦陪玩 · 試玩不記帳":"每手按淨輸贏記入群組公帳 · 逾時過牌或棄牌";
  totals(s,false);
  anchors=[];
  if(!p){
   last=null;
   $("pOpen").textContent=s.practice?"和電腦試玩":"開桌並入座";
   $("pokerSetup").onsubmit=e=>{
    e.preventDefault();
    const [buy,small,big]=["pBuy","pSmall","pBig"].map(k=>Number($(k).value));
    if(![buy,small,big].every(Number.isSafeInteger)||small<1||small>=big||big>buy||buy>999999)return toast("請確認小盲 < 大盲 ≤ 帶入金額，最高 999999 元");
    return move("open",{mode:"poker",buy,small,big})
   };
   $("verdict").textContent="每人 2 張底牌 · 共用 5 張公共牌";
   return
  }
  const players=s.seats.filter(x=>x.seated),me=players.find(x=>x.me);
  const at=Math.max(0,players.indexOf(me)),ordered=players.slice(at).concat(players.slice(0,at));
  const key=s.id+"/"+(s.locked||s.finished?s.number:0),fresh=!!last&&last.key!==key&&s.number>0;
  const prev=last?.key===key?last.cards:0,changed=last?.key===key&&last.seq!==p.seq;
  const flip=s.finished&&!!last&&(fresh||!last.done);
  const boardDelay=fresh?gather+players.length*120+120:0;
  const delay=boardDelay+Math.max(0,p.board.length-prev)*225;
  const sound=(k,ms)=>timers.push(setTimeout(()=>{if(state===s)play(k,k==="deal")},ms));
  if(fresh)sound("deal",gather);
  else if(changed&&s.stake>last.stake)sound("chips",0);
  if((changed||fresh)&&p.board.length>prev)sound("deal",boardDelay+280);
  if(flip){
   const show=delay+(p.board.length===5?players.length*120:0)+250;
   $("hall").style.setProperty("--show",show+"ms");
   $("hall").classList.toggle("pOpening",true);
   sound("pot",show)
  }
  last={key,cards:p.board.length,seq:p.seq,done:s.finished,stake:s.stake};
  table.classList.toggle("pFull",players.length>5);
  $("pokerPot").replaceChildren(node("i","pChip"),node("strong","",(s.finished?"結算 ":"底池 ")+cash(s.stake)));
  $("pokerStreet").textContent=s.finished?"本手結束":s.locked?p.street:"等待發牌";
  for(let i=0;i<5;i++){
   const ms=(fresh||changed)&&i>=prev&&p.board[i]?boardDelay+(i-prev)*225:null;
   $("pokerBoard").append(card(p.board[i],ms,"pFlip"))
  }
  ordered.forEach((x,i)=>$("pokerSeats").append(seat(x,i,players.length,fresh,flip,delay,gather)));
  position();
  const winners=s.seats.filter(x=>x.delta>0);
  const result=winners.map(x=>x.name+" "+signed(x.delta)).join("　")||"平分底池";
  $("verdict").textContent=s.finished?result:s.locked?p.options?"輪到你 · "+(p.options.call?"跟注 "+cash(p.options.call):"可以過牌"):"輪到 "+p.actor:
    "每人帶入 "+cash(p.buy)+"　·　"+(s.practice?"點下方開始發牌":"入座即準備");
  actions(s,me,players);
  if(s.locked){
   function tick(){
    const seconds=s.deadline?Math.max(0,Math.ceil((s.deadline-clockNow())/1000)):null;
    $("count").textContent=(p.options?"你有 "+cash(me.stack):me?.inHand?"本輪最高 "+cash(p.high):"本手旁觀")+(seconds===null?"":"　·　剩 "+seconds+" 秒");
   }
   tick();if(s.deadline)countdown=setInterval(tick,500)
  }
  $("sum").textContent="本手投入 "+cash(s.stake);
  p.pots.forEach((pot,i)=>$("more").append(node("span","",(pot.refund?"退回未跟注":i?"邊池 "+i:"主池")+" "+cash(pot.amount)+"　"+pot.winners.join("、"))));
  for(const [street,who,what,v] of p.events.slice(-5).reverse()){
   $("more").append(node("span","",street+" · "+who+" "+what+(/跟注|加注|下注|全押/.test(what)?" 至 "+cash(v):"")))
  }
 }
 return {clear,render,help}
})();

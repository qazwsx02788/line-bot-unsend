"use strict";
const $ = id => document.getElementById(id);
const games = {niu:["妞妞","NIU NIU"],tile:["推筒子","TILES"],half:["十點半","TEN AND A HALF"],dice:["骰子","DICE"]};
const fmt = x => Number(x).toLocaleString("zh-TW",{maximumFractionDigits:2});
const cash=x=>"$"+fmt(Math.abs(x));
const signed=x=>(x>0?"+":x<0?"−":"")+cash(x);
let token="", state=null, mode="niu", busy=false, poll=false, revision=0, lastRoll="", started=false, muted=false, toastTime, timer, audioCtx;
const sounds={};
const liveLink=location.hash.includes("ticket=")||location.search.includes("room=")||location.search.includes("liff.");
const halfEntry=new URLSearchParams(location.search).get("game")==="half";
const practiceKey=halfEntry?"royale.demo.half":"royale.demo", liveKey="royale.visit";
function node(tag,cls,value){
 const el=document.createElement(tag); if(cls)el.className=cls; if(value!==undefined)el.textContent=value; return el;
}
function save(k,v){try{if(v) sessionStorage.setItem(k,v);else sessionStorage.removeItem(k)}catch{}}
function read(k){try{return sessionStorage.getItem(k)}catch{return null}}
function toast(s){$("toast").textContent=s;$("toast").hidden=false;clearTimeout(toastTime);toastTime=setTimeout(()=>$("toast").hidden=true,3700)}
function modal(title,body,yes="知道了",action=null){
 $("heading").textContent=title;$("body").textContent=body;$("confirm").textContent=yes;
 $("confirm").onclick=()=>{$("modal").close();if(action)action()};$("modal").showModal()
}
$("hide").onclick=()=>$("modal").close();
$("helpBtn").onclick=()=>modal("玩法 · "+games[mode][0],({
 niu:"每人五張，A 算 1，J、Q、K 算 10。點選三張湊 10、20 或 30，剩下兩張相加看個位。再點一次可取消。湊不出來按「我沒有牛」。群組發牌後 30 秒未確認會自動組牌。牛牛 3 倍、牛 8 和牛 9 為 2 倍，其他 1 倍。輸家按贏家牌型支付，同分平手。",
 tile:"每人兩張麻將，一到九筒加白板各四張。白板算半點，總點數取除以十的餘數。對子勝散牌，白板對最大。同分平手，勝方得一倍。",
 half:"52 張，含莊最多 10 人。每人一張暗牌，補牌公開。A 算 1，2 到 10 照牌面，J、Q、K 各半點。閒家依序要牌或停牌，莊家最後。每次有 30 秒，逾時停牌。試玩不限時。\n\n一般比點 1 倍，十點半 2 倍，五張沒爆叫過五關 5 倍，五張正好十點半叫五張半 10 倍。越後面的牌型越大。同牌型比點，同點莊贏。莊閒都按贏家倍率，取一種。閒家爆牌只輸原注，即使莊家也爆。\n\n滿五張或到十點半自動停牌，超過就爆牌。押 $100 過五關勝出贏 $500。",
 dice:"按「擲骰子」全桌同步看結果。擲骰子不記帳。"
})[mode]+(mode==="dice"?"":"\n\n每局重新下注，封盤前能改注。封盤後從莊家下一位順時針開牌，依下注順序逐家翻牌，莊家最後開。群組每局自動記帳，可在 LINE 查帳。桌主 15 分鐘未操作自動散桌，未開的注取消。試玩由四位電腦陪玩，不入帳。"));
function unlock(){
 started=true;
 try{
  audioCtx ||= new (window.AudioContext||window.webkitAudioContext)();
  if(audioCtx.state!=="running")audioCtx.resume().catch(()=>{});
  if(!sounds.loading){
   sounds.loading=true;
   for(const k of ["deal","tile","dice"]){
    fetch("/static/sfx/"+k+".mp3").then(r=>r.arrayBuffer()).then(b=>audioCtx.decodeAudioData(b)).then(b=>sounds[k]=b).catch(()=>{});
   }
  }
 }catch{}
}
function play(k,short=false){
 if(!started||muted||!state.sound||!audioCtx)return;
 if(sounds[k]){const src=audioCtx.createBufferSource();src.buffer=sounds[k];if(short){
  const gain=audioCtx.createGain(),t=audioCtx.currentTime;
  gain.gain.setValueAtTime(.88,t);gain.gain.setValueAtTime(.88,t+.53);gain.gain.linearRampToValueAtTime(0,t+.68);
  src.connect(gain);gain.connect(audioCtx.destination);src.start(t,0,.7)
 }else{src.connect(audioCtx.destination);src.start()}}
 else if(!short){const a=new Audio("/static/sfx/"+k+".mp3");a.play().catch(()=>{})}
}
document.addEventListener("pointerdown",unlock,{passive:true});
document.addEventListener("keydown",unlock);
function audioIcon(){$("audio").firstElementChild.firstElementChild.setAttribute("href",muted||!state?.sound?"#mute":"#sound")}
$("audio").onclick=()=>{
 if(!state?.sound)return toast("聊天室音效由擁有者關閉");
 muted=!muted;audioIcon();toast(muted?"本機靜音":"本機音效已開啟");if(!muted)play("tile");
};
async function api(op,extra={}){
 const controller=new AbortController(), t=setTimeout(()=>controller.abort(),14000);
 try{
 const sent=Date.now();
 const res=await fetch("/club/api",{method:"POST",headers:{"Content-Type":"application/json",...(token?{Authorization:"Bearer "+token}:{})},
 body:JSON.stringify({op,id:state?.id,round:state?.round,...extra}),signal:controller.signal});
 const data=await res.json();
 if(!res.ok)throw Object.assign(new Error(data.error||"連線失敗"),{status:res.status});
 // Keep the offset fixed mid-hand so network jitter cannot replay a turn.
 if(data.serverNow&&(!state?.reveal||data.state.reveal?.start!==state.reveal.start)&&(!state?.deal||data.state.deal?.start!==state.deal.start))
  serverOffset=data.serverNow-Date.now()+Math.min(300,(Date.now()-sent)/2);
 if(data.token){token=data.token;save(data.state.practice?practiceKey:liveKey,token)}
 return data.state
 }finally{clearTimeout(t)}
}
function stop(msg){
 $("tally").hidden=true;
 if($("totals").open)$("totals").close();
 $("netRows").replaceChildren();$("myNet").textContent="";
 clearInterval(timer);clearInterval(countdown);$("rack").hidden=true;$("rack").replaceChildren();clearTimeout(nextTimer);cancelAnimationFrame(animationId);Oval.update(null);
 $("hall").classList.toggle("seated",false);state=null;token="";$("verdict").textContent=msg;$("room").textContent="未連線";
 for(const k of ["people","stakes","exit","logout","secondary","count"])$(k).hidden=true;
 $("stage").replaceChildren();$("note").textContent="多人遊玩請在 LINE 群組輸入「遊戲廳」領取個人入場券。";
 button("primary","單人試玩",()=>location.replace("/club?demo=1"));
}
async function sync(){
 if(busy||poll||!state||state.practice||document.hidden)return;
 poll=true;const current=revision;
 try{
 const s=await api("state");
 if(revision===current&&!busy){
   if(JSON.stringify(s)!==JSON.stringify(state)){state=s;render()}
   $("room").textContent="群組連線"
 }
 }catch(e){if(current!==revision)return;if(e.status===401){save(liveKey,"");stop(e.message)}else $("room").textContent="重新連線中"}
 finally{poll=false}
}
async function move(op,args={}){
 if(busy||!state)return; busy=true;revision++;
 $("primary").disabled=true;$("secondary").disabled=true;
 try{
  state=await api(op,args);
  if(op==="close")mode="niu";
  if(op==="bet"&&!state.practice)toast("下注成功，封盤前可改注");
 }catch(e){
  if(e.status===401){stop(e.message);return}
  toast(e.status?e.message:"連線中斷，正在確認最新結果");
  try{state=await api("state")}catch{}
 }finally{busy=false;if(state)render()}
}
async function init(){
 try{
 const params=new URLSearchParams(location.search);
 if(halfEntry)mode="half";
 const key=new URLSearchParams(location.hash.slice(1)).get("ticket");
 const fromLive=liveLink||params.has("live");
 if(key){
  history.replaceState(null,"","/club?live=1"+(halfEntry?"&game=half":""));
  state=await api("ticket",{key});
 }else if(liveLink){
  const cfg=await (await fetch("/club/config")).json();
  if(!cfg.liff)throw new Error("請從 LINE 領取個人入場券。");
  await new Promise((resolve,reject)=>{const s=node("script");s.onload=resolve;s.onerror=reject;s.src="https://static.line-scdn.net/liff/edge/2/sdk.js";document.head.append(s)});
  await window.liff.init({liffId:cfg.liff});
  if(!window.liff.isLoggedIn()){window.liff.login({redirectUri:location.href});return}
  state=await api("liff",{code:new URL(location.href).searchParams.get("room"),token:window.liff.getIDToken()});
  history.replaceState(null,"","/club?live=1"+(halfEntry?"&game=half":""));
 }else{
  token=read(fromLive?liveKey:practiceKey)||"";
  if(token){try{state=await api("state")}catch{token=""}}
  if(!state&&fromLive)throw new Error("連線已結束，請重新領票。");
  if(!state)state=await api("practice");
 }
 if(state.practice&&halfEntry&&state.mode&&state.mode!=="half")state=await api("practice");
 if(state.practice&&!state.mode)state=await api("open",{mode});
 if(!state.practice){timer=setInterval(sync,1800);document.addEventListener("visibilitychange",sync)}
 render()
 }catch(e){stop(e.message||"請重新整理或從 LINE 進入")}
}
function button(id,title,fn,disabled=false){
 const el=$(id);el.hidden=!title;el.textContent=title||"";el.onclick=fn;el.disabled=disabled
}
function faceName(v){return v[0]==="m"?(v[1]==="0"?"白板":v[1]+"筒"):({h:"♥",c:"♣",d:"♦",s:"♠"})[v[0]]+v[1].replace("T","10")}
let serverOffset=0,animationId=0,lastSound="",nextTimer;
function clockNow(){return Date.now()+serverOffset}
let selection=[],selectionKey="",displayed=null,collect=null,countdown,drawEffect=null;
function point(face){return Math.min(10," A23456789TJQK".indexOf(face[1]))}
function pickCards(s){
 const key=s.id+"-"+s.number;
 if(key!==selectionKey){selectionKey=key;selection=[]}
 const locked=s.pick!==null;
 if(locked)selection=s.pick;
 const rack=$("rack");
 rack.hidden=false;rack.replaceChildren();
 function refresh(){
  const total=selection.reduce((a,i)=>a+point(s.private[i]),0);
  const valid=selection.length===3&&total%10===0;
  const left=s.private.filter((_,i)=>!selection.includes(i)).map(point);
  const value=left.reduce((a,v)=>a+v,0)%10;
  const preview=valid?total+" 成牛　"+left.join(" + ")+" → "+(value?"牛 "+value:"牛牛"):
   selection.length===3?"合計 "+total+"，請換牌湊 10、20 或 30":
   selection.length?"已選 "+selection.length+" 張　合計 "+total:"選三張湊 10、20 或 30";
  $("verdict").textContent=locked?(valid?preview:"無牛")+"　已確認":preview;
  for(let i=0;i<5;i++){
   const b=rack.children[i];
   b.classList.toggle("chosen",selection.includes(i));
   b.setAttribute("aria-pressed",String(selection.includes(i)));
   b.disabled=locked
  }
  if(locked){button("primary","等其他人組牌",null,true);return}
  button("secondary",selection.length?"重選":"",()=>{if(!busy){selection=[];refresh()}});
  button("primary",selection.length?"確認組牌":"我沒有牛",()=>move("confirm",{pick:selection}),!valid&&selection.length!==0)
 }
 s.private.forEach((v,i)=>{
  const b=node("button"),img=node("img");
  img.src="/club/art/"+v+".png";img.alt=faceName(v);b.append(img);
  b.onclick=()=>{
   if(locked||busy)return;
   if(selection.includes(i))selection=selection.filter(j=>j!==i);
   else if(selection.length<3)selection.push(i);
   else return toast("先點已選的牌取消，再換一張");
   refresh()
  };
  rack.append(b)
 });
 refresh()
}
function arranging(s){
 if(s.half){
  const h=s.half,who=s.seats.find(p=>p.turn===h.active);
  const action=op=>move(op,{seq:h.seq});
  $("verdict").textContent=h.score?"你的牌　"+s.private.map(faceName).join(" ")+"　·　"+h.score:"本局旁觀";
  if(h.myTurn){
   button("primary","要牌",()=>action("hit"));
   button("secondary","停牌",()=>action("stand"))
  }else button("primary","等 "+who.name+" 決定",null,true);
  const tick=()=>{
   const seconds=Oval.clock(s,clockNow()).remaining;
   $("count").textContent=(h.myTurn?"輪到你":"輪到 "+who.name)+(seconds==null?"　·　試玩不限時":"　·　"+seconds+" 秒後停牌")
  };
  tick();if(s.deadline)countdown=setInterval(tick,500);
  return
 }
 if(s.private.length)pickCards(s);
 else{$("verdict").textContent="本局旁觀";button("primary","等待組牌",null,true)}
 const remaining=()=>{
  const seconds=Oval.clock(s,clockNow()).remaining;
  $("count").textContent=seconds===null?"試玩不限時　·　A 算 1，J、Q、K 算 10":"剩 "+seconds+" 秒　·　逾時自動組牌"
 };
 remaining();
 if(s.deadline)countdown=setInterval(remaining,500)
}
function stage(s,dice){
 const old=$("stage");
 cancelAnimationFrame(animationId);
 $("hall").classList.toggle("seated",!dice);
 const count=s.seats.filter(p=>p.seated).length;
 $("hall").classList.toggle("packed",count>7);
 $("hall").classList.toggle("crowd",count>10);
 if(dice){
  displayed=null;collect=null;Oval.update(null);
  const key=s.id+s.round;
  if(s.roll&&key!==lastRoll){
   lastRoll=key;const v=node("video");v.muted=true;v.playsInline=true;v.autoplay=true;v.poster="/static/roll/"+s.roll+".jpg";v.src="/static/roll/"+s.roll+"-quiet.mp4";old.replaceChildren(v);v.play().catch(()=>{});play("dice")
  }else if(!s.roll||!old.firstChild){let img=node("img");img.src="/static/roll/"+(s.roll||5)+".jpg";img.alt="骰子";old.replaceChildren(img)}
  return false
 }
 old.replaceChildren();
 if(displayed?.finished&&displayed.mode!=="tile"&&displayed.id===s.id&&!s.finished&&!s.deal){
  collect={old:displayed,start:clockNow()};
  play("deal",true)
 }
 drawEffect=null;
 if(displayed?.half&&s.id===displayed.id&&s.number===displayed.number){
  const turn=displayed.half.active;
  const previous=displayed.seats.find(p=>p.turn===turn);
  const current=s.seats.find(p=>p.turn===turn);
  const count=s.finished?s.hands[turn].cards.length:current.up.length+1;
  if(count>previous.up.length+1){
   drawEffect={turn,start:clockNow()};
   if(!document.hidden)play("deal",true)
  }
 }
 displayed=s;
 if(collect&&(collect.old.id!==s.id||s.deal||s.finished))collect=null;
 const tick=()=>{
  if(state!==s)return false;
  const now=clockNow(),frame=Oval.clock(s,now);
  if(drawEffect&&now-drawEffect.start<350){
   frame.hit={turn:drawEffect.turn,progress:Math.max(0,(now-drawEffect.start)/350)}
  }
  if(collect){
   const progress=(now-collect.start)/950;
   if(progress<1){
    const prior=Oval.clock(collect.old,now);prior.collect=progress;
    Oval.update(collect.old,mode,prior);
    $("verdict").textContent="收牌中…"
   }else collect=null
  }
  if(!collect){
   Oval.update(s,mode,frame);
   if(!frame.playing&&frame.dealing>=1){
    if(frame.hit)animationId=requestAnimationFrame(tick);
    return false
   }
   const dealing=frame.dealing<1;
   const key=s.id+"-"+s.number+"-"+(dealing?"deal":frame.turn);
   if(dealing)$("verdict").textContent=frame.dealing<0?"已封盤，準備發牌":"正在依序發牌…";
   if(lastSound!==key&&(!dealing||frame.dealing>=0)){
    lastSound=key;
    if(!dealing)$("verdict").textContent=frame.turn<0?"準備開牌":(frame.turn+1)+" / "+s.hands.length+"　"+Oval.status(s,frame);
    if((dealing||frame.turn>=0)&&!document.hidden)play(mode==="tile"?"tile":"deal",!dealing)
   }
  }
  animationId=requestAnimationFrame(()=>{if(!tick()&&state===s)render()});
  return true
 };
 return tick()
}
function amountColor(v){return v>0?"up":v<0?"downScore":""}
$("tally").onclick=()=>$("totals").showModal();
function totals(s,playing){
 const available=!!s.banker;
 $("hall").classList.toggle("hasTotals",available);
 $("tally").hidden=!available;
 if(!available&&$("totals").open)$("totals").close();
 const revealing=s.finished&&playing;
 const me=s.seats.find(p=>p.me);
 const net=me?Oval.runningTotal(me,revealing):0;
 $("myNet").textContent=signed(net);
 $("myNet").className=amountColor(net);
 const rounds=s.number-(s.finished&&!revealing?0:1);
 $("through").textContent=(rounds?"已結算 "+rounds+" 局":"尚未結算")+"　·　"+(s.practice?"試玩金額":"單位為元");
 $("netRows").replaceChildren();$("rows").replaceChildren();
 for(const p of s.seats){
  const value=Oval.runningTotal(p,revealing);
  const name=p.name+(p.host?" · 莊":"")+(p.me&&!s.practice?" (你)":"");
  const delta=revealing?null:p.delta;
  const cells=[[name,0],[delta==null?"—":signed(delta),delta],[signed(value),value]];
  for(const id of ["rows","netRows"]){
   const tr=node("tr",p.me?"mine":"");
   cells.forEach(([txt,v],i)=>{
    if(i===1&&id==="rows")tr.append(node("td","",p.bet?cash(p.bet[1]):"—"));
    tr.append(node("td",amountColor(v),txt))
   });
   $(id).append(tr)
  }
 }
}
function render(){
 const s=state;if(!s)return;
 if(s.mode)mode=s.mode;
 const dice=mode==="dice",open=!!s.mode,done=s.finished;
 const canBet=open&&!s.host&&!s.locked&&!done;
 $("hall").classList.toggle("arranging",!!s.deal);
 $("hall").classList.toggle("playHalf",mode==="half");
 $("odds").hidden=mode!=="half";
 $("room").textContent=s.practice?"單人試玩":"群組連線";
 $("gameName").textContent=games[mode][0];$("english").textContent=games[mode][1].split("").join(" ");
 $("house").textContent=dice?"自由擲骰":(s.banker?"坐莊  ·  "+s.banker:"等待坐莊");
 $("counter").textContent=dice?"不記帳":!open?"等待開桌":"第 "+s.number+" 局　·　第 "+s.pack+" 副"+"　剩 "+s.left+" / "+s.size;
 $("count").textContent=!open||dice?"":"已發 "+(s.size-s.left)+" 張　剩 "+s.left+" 張";
 $("identity").textContent=s.practice?"單人練習　·　不寫入群組帳本":s.me+"　·　群組公帳（元）";
 $("logout").hidden=s.practice;$("exit").hidden=!s.host;
 document.querySelectorAll("[data-mode]").forEach(b=>b.classList.toggle("on",b.dataset.mode===mode));
 clearTimeout(nextTimer);clearInterval(countdown);
 $("rack").hidden=true;$("rack").replaceChildren();
 $("stage").className=mode;
 const playing=stage(s,dice);audioIcon();
 const wait=s.waitUntil*1000-clockNow();
 $("exit").disabled=!!s.deal||playing||wait>0;
 if(wait>0&&!playing&&s.host)nextTimer=setTimeout(()=>{if(state===s&&!busy)render()},wait+80);
 const bet=s.mine?cash(s.mine[1]):"";
 if(!playing)$("verdict").textContent=dice?(s.roll?s.roller+" 擲出了 "+s.roll+" 點":"按下方按鈕擲骰子"):
 !open?"第一位坐莊的玩家負責收付":
 done?s.title+(s.delta!=null?"　"+signed(s.delta):""):
 s.host?"已下注 "+s.bets+" 人　·　合計 "+cash(s.stake):
 s.locked?"已封盤　"+(bet||"本局旁觀"):bet?"已押 "+bet+"，封盤前可改注":"選擇金額，與桌主比牌";
 $("stakes").hidden=!canBet||playing;
 button("secondary","");
 if(dice)button("primary","擲骰子",()=>move("roll"));
 else if(!open)button("primary",s.practice?"開始試玩":"我要坐莊",()=>move("open",{mode}));
 else if(playing)button("primary",collect?"收牌中…":s.deal?"發牌中…":"依序開牌中…",null,true);
 else if(s.deal)arranging(s);
 else if(done){
  button("primary",s.practice||s.host?"下一局":"等待桌主開下一局",()=>move("next"),!s.practice&&(!s.host||wait>0))
 }
 else if(s.host){
  button("primary",s.locked?(mode!=="tile"?"發牌":"開牌結算"):"封盤",()=>move(s.locked?"deal":"lock"),!s.bets);
  if(s.locked)button("secondary","重新開放",()=>move("lock"))
 }else if(s.locked)button("primary","等待桌主開牌",null,true);
 else{
  const submit=()=>{
   if(!/^[1-9][0-9]{0,5}$/.test($("amount").value))return toast("請填入 1 到 999999 元");
   move("bet",{amount:Number($("amount").value)})
  };
  button("primary",s.practice?(mode!=="tile"?"下注並發牌":"下注並開牌"):s.mine?"確認改注":"確認下注",submit);
  if(s.mine)button("secondary","退注",()=>move("cancel"))
 }
 $("note").textContent=dice?"自由擲骰，不影響牌桌帳目。":mode==="half"?"J、Q、K 各半點。五張沒爆是過五關，五張剛好 10.5 是五張半。同點莊贏，閒家爆牌只輸原注。":mode==="niu"?"牛牛 3 倍，牛 8、牛 9 為 2 倍，同分平手。":"對子勝散牌，白板對最大。";
 if(!s.practice&&!started&&open&&!s.host&&!done) $("note").textContent+=" 點選籌碼即可啟用音效。";
 if(s.practice&&!dice)$("note").textContent+="　電腦陪玩，試玩不記帳。";
 $("people").hidden=dice||!s.seats.length;
 $("sum").textContent=s.bets+" 人下注　共 "+cash(s.stake);
 totals(s,playing);
 $("more").replaceChildren();
 if(!playing)for(const h of s.hands)$("more").append(node("span","",h.title+"　"+h.cards.map(faceName).join(" ")+"　"+h.score))
}
$("logout").onclick=()=>modal("離開牌桌","離開畫面不會取消已下的注或替你下莊。要重新進入，請再向機器人領票。","離開",()=>{save(liveKey,"");location.replace("/club?demo=1")});
$("exit").onclick=()=>modal("結束牌桌","取消未開的注，已結算的金額會保留在公帳。","確定下莊",()=>move("close"));
document.querySelectorAll("[data-chip]").forEach(b=>b.onclick=()=>{$("amount").value=b.dataset.chip;markChip()});
function markChip(){document.querySelectorAll("[data-chip]").forEach(b=>b.classList.toggle("pick",b.dataset.chip===$("amount").value))}
$("amount").oninput=markChip;
document.querySelectorAll("[data-mode]").forEach(b=>b.onclick=async()=>{
 if(!state||busy||mode===b.dataset.mode)return;
 if(state.mode&&!state.practice)return toast("等桌主結束本桌後即可換遊戲");
 if(state.practice&&state.mode)await move("close");
 if(!state||state.mode)return;
 mode=b.dataset.mode;lastRoll="";
 if(state.practice&&mode!=="dice")await move("open",{mode});else render();
});
init();

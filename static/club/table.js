"use strict";
const $ = id => document.getElementById(id);
const games = {baccarat:["百家樂","BACCARAT"],niu:["妞妞","NIU NIU"],tile:["推筒子","TILES"],dice:["骰子","DICE"]};
const labels = {player:"閒",banker:"莊",tie:"和"};
const fmt = x => Number(x).toLocaleString("zh-TW",{maximumFractionDigits:2});
const signed = x => (x>0?"+":"")+fmt(x);
let token="", state=null, mode="baccarat", side="player", busy=false, poll=false, revision=0, lastDeal="", lastRoll="", started=false, muted=false, toastTime, timer, audioCtx;
const sounds={};
const liveLink=location.hash.includes("ticket=")||location.search.includes("room=")||location.search.includes("liff.");
const practiceKey="royale.demo", liveKey="royale.visit";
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
 baccarat:"桌主坐莊，負責所有玩家的輸贏，自己不下注。押莊贏，桌主留 5% 水錢。押 100 淨贏 95。押閒贏賠 1 倍，押和贏賠 8 倍。和局退回莊閒注。\n\n每靴 8 副共 416 張，無鬼牌。亮第一張，依牌面再燒 1 至 10 張。距尾端 14 張放切牌，見切牌後再發最後一局才換靴。同花色點數每靴最多 8 張。\n\nA 算 1，10 和人頭牌算 0。總和取個位，比較誰接近 9。前兩張有 8 或 9 直接比點，其他依標準補牌規則自動發牌。",
 niu:"每人五張牌，先找三張合計為 10 的倍數，剩下兩張看個位。牛牛 3 倍、牛 8 和牛 9 為 2 倍，其他 1 倍。輸家按贏家牌型支付，同分平手。",
 tile:"每人兩張牌，一到九筒加白板各四張。白板算半點，總點數取除以十的餘數。對子勝散牌，白板對最大。同分平手，勝方得一倍。",
 dice:"按「擲骰子」全桌同步看結果。擲骰子不記帳。"
})[mode]+(mode==="dice"?"":"\n\n每局重新下注，封盤前能改注。桌主封盤後開牌，群組每局自動記帳，可在 LINE 查帳。桌主 15 分鐘未操作自動散桌，未開的注取消。試玩不入帳。"));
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
function play(k){
 if(!started||muted||!state.sound||!audioCtx)return;
 if(sounds[k]){const src=audioCtx.createBufferSource();src.buffer=sounds[k];src.connect(audioCtx.destination);src.start()}
 else{const a=new Audio("/static/sfx/"+k+".mp3");a.play().catch(()=>{})}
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
 const res=await fetch("/club/api",{method:"POST",headers:{"Content-Type":"application/json",...(token?{Authorization:"Bearer "+token}:{})},
 body:JSON.stringify({op,id:state?.id,round:state?.round,...extra}),signal:controller.signal});
 const data=await res.json();
 if(!res.ok)throw Object.assign(new Error(data.error||"連線失敗"),{status:res.status});
 if(data.token){token=data.token;save(data.state.practice?practiceKey:liveKey,token)}
 return data.state
 }finally{clearTimeout(t)}
}
function stop(msg){
 clearInterval(timer);state=null;token="";$("verdict").textContent=msg;$("room").textContent="未連線";
 for(const k of ["people","stakes","choices","exit","logout","secondary","road"])$(k).hidden=true;
 $("stage").replaceChildren();$("note").textContent="多人遊玩請在 LINE 群組輸入「百家樂」領取個人入場券。";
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
  if(op==="close")mode="baccarat";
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
 const key=new URLSearchParams(location.hash.slice(1)).get("ticket");
 const fromLive=liveLink||params.has("live");
 if(key){
  history.replaceState(null,"","/club?live=1");
  state=await api("ticket",{key});
 }else if(liveLink){
  const cfg=await (await fetch("/club/config")).json();
  if(!cfg.liff)throw new Error("請從 LINE 領取個人入場券。");
  await new Promise((resolve,reject)=>{const s=node("script");s.onload=resolve;s.onerror=reject;s.src="https://static.line-scdn.net/liff/edge/2/sdk.js";document.head.append(s)});
  await window.liff.init({liffId:cfg.liff});
  if(!window.liff.isLoggedIn()){window.liff.login({redirectUri:location.href});return}
  state=await api("liff",{code:new URL(location.href).searchParams.get("room"),token:window.liff.getIDToken()});
  history.replaceState(null,"","/club?live=1");
 }else{
  token=read(fromLive?liveKey:practiceKey)||"";
  if(token){try{state=await api("state")}catch{token=""}}
  if(!state&&fromLive)throw new Error("連線已結束，請重新領票。");
  if(!state)state=await api("practice");
 }
 if(state.practice&&!state.mode)state=await api("open",{mode});
 if(!state.practice){timer=setInterval(sync,1800);document.addEventListener("visibilitychange",sync)}
 render()
 }catch(e){stop(e.message||"請重新整理或從 LINE 進入")}
}
function button(id,title,fn,disabled=false){
 const el=$(id);el.hidden=!title;el.textContent=title||"";el.onclick=fn;el.disabled=disabled
}
function drawHand(h,index,shown){
 const tile=mode==="tile",cards=h?.cards||Array(mode==="niu"?5:2).fill(null);
 const box=node("div","hand");const title=node("h3","",h?.title||(index===0?"閒":"莊"));
 if(mode==="baccarat")title.append(node("span","",index===0?"PLAYER":"BANKER"));
 if(h)title.append(node("strong","",h.score+(mode==="baccarat"?" 點":"")));
 box.append(title);const pile=node("div");
 cards.forEach((face,i)=>{
  const c=node("span","card"+(shown?"":" down"));const back=tile?"jade":"back";
  c.style.setProperty("--rot",((i-(cards.length-1)/2)*(shown?2:mode==="niu"?5:13))+"deg");
  c.style.setProperty("--delay",(mode==="baccarat"?(i*2+index)*.21:i*.25)+.1+"s");
  for(const v of (face?[face,back]:[back])){
   const img=node("img");img.src="/club/art/"+v+".png";img.alt=face&&v!==back?faceName(face):"牌背";c.append(img)
  }
  pile.append(c)
 });box.append(pile);return box
}
function faceName(v){return v[0]==="m"?(v[1]==="0"?"白板":v[1]+"筒"):({h:"♥",c:"♣",d:"♦",s:"♠"})[v[0]]+v[1].replace("T","10")}
function stage(s,dice){
 const old=$("stage");
 if(dice){
  const key=s.id+s.round;
  if(s.roll&&key!==lastRoll){
   lastRoll=key;const v=node("video");v.muted=true;v.playsInline=true;v.autoplay=true;v.poster="/static/roll/"+s.roll+".jpg";v.src="/static/roll/"+s.roll+"-quiet.mp4";old.replaceChildren(v);v.play().catch(()=>{});play("dice")
  }else if(!s.roll||!old.firstChild){let img=node("img");img.src="/static/roll/"+(s.roll||5)+".jpg";img.alt="骰子";old.replaceChildren(img)}
  return
 }
 const pair=node("div","stagePair");
 const first=s.hands[0], last=s.hands.at(-1);
 pair.append(drawHand(first,0,s.finished),drawHand(last,1,s.finished));old.replaceChildren(pair);
 const key=s.id+"-"+s.number;
 const animate=s.finished&&lastDeal!==key;
 document.querySelector(".felt").classList.toggle("motion",animate);
 if(animate){lastDeal=key;play(mode==="tile"?"tile":"deal")}
}
function render(){
 const s=state;if(!s)return;
 if(s.mode)mode=s.mode;
 const dice=mode==="dice",bac=mode==="baccarat",open=!!s.mode,done=s.finished;
 const canBet=open&&!s.host&&!s.locked&&!done;
 $("room").textContent=s.practice?"單人試玩":"群組連線";
 $("gameName").textContent=games[mode][0];$("english").textContent=games[mode][1].split("").join(" ");
 $("house").textContent=dice?"自由擲骰":(s.banker?"坐莊  ·  "+s.banker:"等待坐莊");
 $("counter").textContent=dice?"不計點數":!open?"等待開桌":"第 "+s.number+" 局　·　第 "+s.pack+(bac?" 靴":" 副")+"　剩 "+s.left+" / "+s.size;
 $("count").textContent=!open||dice?"":(bac?"8 副　亮 "+faceName(s.first)+"　共燒 "+s.burn+"　":"")+"已發 "+(s.size-s.left-s.burn)+"　剩 "+s.left+(s.ended?"　下局換靴":s.lastHand?"　最後一局":"");
 $("identity").textContent=s.practice?"單人練習　·　不寫入群組帳本":s.me+"　·　限群組點數";
 $("logout").hidden=s.practice;$("exit").hidden=!s.host;
 document.querySelectorAll("[data-mode]").forEach(b=>b.classList.toggle("on",b.dataset.mode===mode));
 $("stage").className=mode;stage(s,dice);audioIcon();
 const bet=s.mine?((bac?labels[s.mine[0]]+" ":"")+fmt(s.mine[1])+" 點"):"";
 $("verdict").textContent=dice?(s.roll?s.roller+" 擲出了 "+s.roll+" 點":"按下方按鈕擲骰子"):
 !open?"第一位坐莊的玩家負責收付":
 done?s.title+(s.delta!=null?"　"+signed(s.delta)+" 點":"")+(s.fee?"　"+(s.host?"收水 ":"已扣水 ")+fmt(s.fee):""):
 s.host?"已下注 "+s.bets+" 人　·　合計 "+fmt(s.stake)+" 點":
 s.locked?"已封盤　"+(bet||"本局旁觀"):bet?"已押 "+bet+"，封盤前可改注":bac?"選擇下注區與點數":"選擇點數，與桌主比牌";
 $("choices").hidden=!bac;
 document.querySelectorAll("[data-side]").forEach(el=>{
  const k=el.dataset.side;
  el.querySelector("em").textContent="× "+s.rates[k]/100;
  el.disabled=!canBet;const on=k===(done?s.winner:canBet?side:s.mine?.[0]);
  el.classList.toggle("selected",on);el.setAttribute("aria-pressed",String(on))
 });
 $("stakes").hidden=!canBet;
 $("road").hidden=!bac;
 $("road").replaceChildren(node("b","","近局"));
 if(!s.history.length)$("road").append("尚無紀錄");
 for(const k of s.history.slice(-(window.innerWidth<550?10:20)))$("road").append(node("i",k,labels[k]));
 button("secondary","");
 if(dice)button("primary","擲骰子",()=>move("roll"));
 else if(!open)button("primary",s.practice?"開始試玩":"我要坐莊",()=>move("open",{mode}));
 else if(done){
  button("primary",s.practice||s.host?(s.ended?"換靴開下一局":"下一局"):"等待桌主開下一局",()=>move("next"),!s.practice&&!s.host);
  if(s.host&&s.waitUntil*1000>Date.now()){
    $("primary").disabled=true;
    setTimeout(()=>{if(state===s&&!busy)$("primary").disabled=false},Math.min(4100,s.waitUntil*1000-Date.now()+100));
  }
 }
 else if(s.host){
  button("primary",s.locked?"開牌結算":"封盤",()=>move(s.locked?"deal":"lock"),!s.bets);
  if(s.locked)button("secondary","重新開放",()=>move("lock"))
 }else if(s.locked)button("primary","等待桌主開牌",null,true);
 else{
  const submit=()=>{
   if(!/^[1-9][0-9]{0,5}$/.test($("amount").value))return toast("請填入 1 到 999999 點");
   move("bet",{side,amount:Number($("amount").value)})
  };
  button("primary",s.practice?"下注並開牌":s.mine?"確認改注":"確認下注",submit);
  if(s.mine)button("secondary","退注",()=>move("cancel"))
 }
 $("note").textContent=dice?"自由擲骰，不影響牌桌帳目。":bac?"押莊贏抽 5% 給桌主，和局退回莊閒注。":mode==="niu"?"牛牛 3 倍，牛 8、牛 9 為 2 倍，同分平手。":"對子勝散牌，白板對最大。";
 if(!s.practice&&!started&&open&&!s.host&&!done) $("note").textContent+=" 點選籌碼即可啟用音效。";
 $("people").hidden=dice||!s.seats.length;
 $("sum").textContent=s.bets+" 人下注　共 "+fmt(s.stake)+" 點";
 $("rows").replaceChildren();$("more").replaceChildren();
 for(const p of s.seats){
  const tr=node("tr");
  for(const [txt,v] of [[p.name+(p.host?" ♛":"")+(p.me&&!s.practice?" (你)":""),0],[p.bet?(bac?labels[p.bet[0]]+" ":"")+fmt(p.bet[1]):"—",0],[p.fee?(p.host?"+":"−")+fmt(p.fee):"—",0],[p.delta==null?"—":signed(p.delta),p.delta],[signed(p.net),p.net]]){
   tr.append(node("td",v>0?"up":v<0?"downScore":"",txt))
  }
  $("rows").append(tr)
 }
 if(s.hands.length>2)for(const h of s.hands)$("more").append(node("span","",h.title+"　"+h.cards.map(faceName).join(" ")+"　"+h.score))
}
$("logout").onclick=()=>modal("離開牌桌","離開畫面不會取消已下的注或替你下莊。要重新進入，請再向機器人領票。","離開",()=>{save(liveKey,"");location.replace("/club?demo=1")});
$("exit").onclick=()=>modal("結束牌桌","取消未開的注，已結算的點數會保留在公帳。","確定下莊",()=>move("close"));
document.querySelectorAll("[data-chip]").forEach(b=>b.onclick=()=>{$("amount").value=b.dataset.chip;markChip()});
function markChip(){document.querySelectorAll("[data-chip]").forEach(b=>b.classList.toggle("pick",b.dataset.chip===$("amount").value))}
$("amount").oninput=markChip;
document.querySelectorAll("[data-side]").forEach(b=>b.onclick=()=>{side=b.dataset.side;render()});
document.querySelectorAll("[data-mode]").forEach(b=>b.onclick=async()=>{
 if(!state||busy||mode===b.dataset.mode)return;
 if(state.mode&&!state.practice)return toast("等桌主結束本桌後即可換遊戲");
 if(state.practice&&state.mode)await move("close");
 if(!state||state.mode)return;
 mode=b.dataset.mode;lastRoll="";side="player";
 if(state.practice&&mode!=="dice")await move("open",{mode});else render();
});
init();

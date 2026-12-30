"use strict";
function createTableChat({bearer}){
 const $=id=>document.getElementById(id);
 const panel=$("chat"),feed=$("feed"),input=$("words"),mic=$("mic"),review=$("review");
 let room=null,demo=false,rows=[],lastStamp=0,unread=0,generation=0;
 let recording,deadline,draft,preview,player,source,playing,sending=false,asking=false,micAttempt=0;
 const info=message=>{$("chatAlert").textContent=message};
 function badge(){
  if(panel.open)unread=0;
  $("unread").hidden=!unread;$("unread").textContent=String(unread)
 }
 function stopPlayer(){
  if(player)player.pause();
  if(source)URL.revokeObjectURL(source);
  if(playing)playing.textContent="▶　播放語音";
  player=source=playing=null
 }
 function controls(){
  const active=!!recording;
  input.hidden=!!draft;
  input.disabled=active||sending||asking;
  mic.hidden=!!draft;
  mic.disabled=sending||asking||(!active&&!!input.value.trim());
  mic.classList.toggle("recording",active);
  if(!active)mic.textContent=asking?"等待授權":"錄音";
  $("draft").hidden=!draft;
  $("discard").disabled=sending;
  $("sendChat").disabled=sending||asking||active||(!draft&&!input.value.trim());
  $("sendChat").textContent=sending?"傳送中":draft?"送出語音":"送出"
 }
 function discard(){
  if(preview){review.pause();review.removeAttribute("src");review.load();URL.revokeObjectURL(preview)}
  draft=preview=null;controls()
 }
 function abortRecording(){
  micAttempt++;asking=false;
  const r=recording;
  clearInterval(deadline);recording=null;
  if(r){
   r.onstop=null;
   if(r.state!=="inactive")r.stop();
   r.stream.getTracks().forEach(t=>t.stop())
  }
  controls()
 }
 function reset(){
  generation++;if(panel.open)panel.close();
  asking=sending=false;stopPlayer();abortRecording();discard();
  input.value="";rows=[];lastStamp=0;unread=0;room=null;
  feed.replaceChildren();info("");badge();controls();$("chatBtn").disabled=true
 }
 async function request(data,voice=false){
  const binary=data instanceof Blob;
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),18000);
  try{
   const res=await fetch("/club/chat",{method:"POST",signal:controller.signal,
    headers:{Authorization:"Bearer "+bearer(),"X-Table":room,"Content-Type":binary?"application/octet-stream":"application/json"},
    body:binary?data:JSON.stringify(data)});
   if(!res.ok){
    const msg=await res.json().catch(()=>({}));
    throw Error(msg.error||"傳送失敗，請確認網路後再試。")
   }
   return voice?res.blob():res.json()
  }finally{clearTimeout(timer)}
 }
 async function listen(row,button){
  if(playing===button){stopPlayer();return}
  stopPlayer();playing=button;button.textContent="載入中…";info("");
  if(preview)review.pause();
  const mine=new Audio();
  player=mine;
  try{
   // First tap loads the protected clip. Keep a native player available
   // for a second tap if a webview disallows delayed playback.
   const clip=row.file||await request({clip:row.id},true);
   if(player!==mine||!panel.open)return;
   source=URL.createObjectURL(clip);mine.src=source;
   button.textContent="■　停止播放";
   mine.onended=()=>{if(player===mine)stopPlayer()};
   await mine.play()
  }catch(e){
   if(player!==mine)return;
   if(source&&e.name==="NotAllowedError"){
    button.textContent="▶　點我播放";button.onclick=()=>{
     if(player!==mine){button.onclick=()=>listen(row,button);listen(row,button);return}
     button.onclick=()=>listen(row,button);button.textContent="■　停止播放";
     mine.play().catch(()=>{stopPlayer();info("手機無法播放這段錄音。")})
    }
   }else{stopPlayer();info(e.message||"語音讀取失敗。")}
  }
 }
 function show(rowsNow){
  const nearEnd=feed.scrollHeight-feed.scrollTop-feed.clientHeight<60;
  const existing=new Map(rows.map(row=>[row.id,row]));
  for(const row of rowsNow){
   const old=existing.get(row.id);
   if(old){row.element=old.element;existing.delete(row.id);continue}
   if(!row.me&&!panel.open)unread++;
   const entry=document.createElement("article");
   if(row.me)entry.className="mine";
   const who=document.createElement("small");
   const time=new Date(row.at*1000).toLocaleTimeString("zh-TW",{hour:"2-digit",minute:"2-digit",hour12:false});
   who.textContent=(row.me?"你":row.name)+(row.host?" · 莊":"")+"　"+time;
   const msg=document.createElement(row.voice?"button":"div");
   if(row.voice){msg.textContent="▶　播放語音";msg.onclick=()=>listen(row,msg)}
   else{msg.className="bubble";msg.textContent=row.text}
   entry.append(who,msg);row.element=entry;
   if(!rows.length&&feed.firstChild?.tagName==="P")feed.replaceChildren();
   feed.append(entry)
  }
  for(const old of existing.values()){
   if(playing&&old.element.contains(playing))stopPlayer();
   old.element.remove()
  }
  rows=rowsNow;
  if(!rows.length){
   const empty=document.createElement("p");
   empty.textContent=demo?"試傳文字或錄一段語音":"和同桌的人打個招呼吧";
   feed.replaceChildren(empty)
  }
  if(nearEnd||rows.at(-1)?.me)feed.scrollTop=feed.scrollHeight;
  badge()
 }
 function accept(batch){
  if(batch&&batch.at>=lastStamp){lastStamp=batch.at;show(batch.items)}
 }
 function receive(s){
  const batch=s.chat;delete s.chat;
  if(room!==s.id){
   reset();room=s.id;demo=s.practice;
   $("chatBtn").disabled=false;
   $("chatScope").textContent=demo?"試玩預覽 · 只有你看得到，重整後清除":"同桌可見 · 最多 30 則、8 段語音，最長 15 分鐘";
   show([])
  }
  accept(batch);
  const turn=s.half?.myTurn?"輪到你要牌或停牌":s.deal&&s.mode==="niu"&&s.pick===null&&s.private.length?"輪到你組牌":"";
  $("turnHint").hidden=!turn;$("turnHint").textContent=turn+"　回牌桌 ›"
 }
 $("chatBtn").onclick=()=>{
  if(!room)return;
  panel.showModal();badge();feed.scrollTop=feed.scrollHeight
 };
 $("turnHint").onclick=$("chatClose").onclick=()=>panel.close();
 panel.addEventListener("close",()=>{
  if(panel.open)return;
  stopPlayer();abortRecording();discard();info("")
 });
 document.addEventListener("visibilitychange",()=>{
  if(document.hidden){stopPlayer();abortRecording();if(preview)review.pause()}
 });
 review.onplay=stopPlayer;
 $("discard").onclick=()=>{discard();info("")};
 input.oninput=controls;
 mic.onclick=async()=>{
  if(recording){if(recording.state!=="inactive")recording.stop();return}
  if(asking||sending||!room)return;
  if(!window.MediaRecorder||!navigator.mediaDevices?.getUserMedia){
   info("此瀏覽器不支援錄音。可改用手機瀏覽器開啟，或直接打字。");return
  }
  const revision=generation,attempt=++micAttempt;
  stopPlayer();asking=true;controls();info("允許麥克風後開始錄音，最多 15 秒。");
  let stream;
  try{
   stream=await navigator.mediaDevices.getUserMedia({audio:true});
   if(generation!==revision||attempt!==micAttempt||!panel.open||document.hidden){stream.getTracks().forEach(t=>t.stop());return}
   const mimeType=["audio/mp4","audio/webm;codecs=opus","audio/ogg;codecs=opus"].find(t=>MediaRecorder.isTypeSupported?.(t));
   const rec=new MediaRecorder(stream,{...(mimeType?{mimeType}:{}),audioBitsPerSecond:48000});
   const parts=[];
   rec.ondataavailable=e=>{if(e.data.size)parts.push(e.data)};
   rec.onerror=()=>{if(recording===rec){abortRecording();info("無法錄音，請再試一次。")}};
   rec.onstop=()=>{
    stream.getTracks().forEach(t=>t.stop());
    if(recording!==rec)return;
    clearInterval(deadline);recording=null;
    const blob=new Blob(parts,{type:rec.mimeType||mimeType||parts[0]?.type});
    if(!blob.size||blob.size>640*1024){info("錄音無法傳送，請重錄一段較短的語音。");controls();return}
    draft=blob;preview=URL.createObjectURL(blob);review.src=preview;
    info("先試聽，按送出才會傳送。");controls()
   };
   rec.start();recording=rec;
   const start=Date.now();
   const tick=()=>{
    const remaining=15-Math.floor((Date.now()-start)/1000);
    if(remaining<=0){if(rec.state!=="inactive")rec.stop();clearInterval(deadline)}
    else mic.textContent="停止 · "+remaining+" 秒"
   };
   tick();deadline=setInterval(tick,200);info("錄音中，點停止後可先試聽。")
  }catch{
   stream?.getTracks().forEach(t=>t.stop());
   if(generation===revision&&attempt===micAttempt)info("無法使用麥克風。請檢查權限，或改用手機瀏覽器。")
  }finally{
   if(generation===revision&&attempt===micAttempt){asking=false;controls()}
  }
 };
 $("composer").onsubmit=async e=>{
  e.preventDefault();
  const text=input.value.trim(),file=draft,revision=generation;
  if(!room||sending||asking||recording||(!text&&!file))return;
  sending=true;controls();info("");
  try{
   if(demo){
    const row={id:String(Date.now()),at:Date.now()/1000,me:true,text,voice:!!file,file};
    show([...rows.slice(-29),row])
   }else{
    const batch=await request(file||{text});
    if(revision!==generation)return;
    accept(batch)
   }
   discard();input.value="";feed.scrollTop=feed.scrollHeight
  }catch(e){
   if(revision===generation)info(e.name==="AbortError"?"連線中斷，請先確認訊息是否送出。":e.message)
  }finally{if(revision===generation){sending=false;controls()}}
 };
 return {receive,reset}
}

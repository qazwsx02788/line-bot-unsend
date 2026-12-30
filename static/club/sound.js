"use strict";
// Keep the same media element across rounds. Some webviews grant permission
// to one element only. A direct tap on 試聽 also provides a media-only path.
function createClubSound({allowed,changed,notice}){
 const url=k=>"/static/sfx/"+k+".mp3";
 const names=["deal","tile","dice"];
 const bytes=new Map(),buffers=new Map(),loading=new Map(),sources=new Set();
 const ios=/iPhone|iPad|iPod/.test(window.navigator?.userAgent||"")||
  (window.navigator?.platform==="MacIntel"&&window.navigator.maxTouchPoints>1);
 let context,player,track,stopTimer,attempt=0,serial=0,muted=false,activated=false;
 let native=ios,mediaReady=false,failed=false,enabled=false;
 const canPlay=()=>enabled&&allowed()&&!muted&&!document.hidden;
 const ready=()=>!failed&&activated&&(native?mediaReady:context?.state==="running");
 function fetchBytes(k){
  if(!bytes.has(k)){
   const task=fetch(url(k)).then(r=>{
    if(!r.ok)throw Error("audio HTTP "+r.status);
    return r.arrayBuffer()
   }).catch(()=>{bytes.delete(k);return null});
   bytes.set(k,task)
  }
  return bytes.get(k)
 }
 function load(k){
  if(!context||buffers.has(k)||loading.has(k))return;
  const task=fetchBytes(k).then(data=>{
   if(!data)throw Error("missing audio");
   return context.decodeAudioData(data.slice(0))
  }).then(b=>buffers.set(k,b)).catch(()=>bytes.delete(k)).finally(()=>loading.delete(k));
  loading.set(k,task)
 }
 function halt(){
  serial++;attempt++;clearTimeout(stopTimer);
  for(const source of sources){try{source.stop()}catch{}}
  sources.clear();
  if(player)player.pause()
 }
 function update(){
  const next=!!allowed();
  if(enabled&&!next)halt();
  if(next&&!enabled)names.forEach(fetchBytes);
  enabled=next;
  changed({enabled,muted,ready:ready(),failed})
 }
 function unlock(){
  if(!canPlay())return;
  activated=true;
  if(native)return;
  try{
   if(!context||context.state==="closed"){
    context=new (window.AudioContext||window.webkitAudioContext)();
    context.onstatechange=update
   }
   if(context.state!=="running"){
    // This must be called directly in a trusted event, before any await.
    context.resume().then(update,update)
   }
   names.forEach(load);
   update()
  }catch{
   native=true;update()
  }
 }
 function media(k,short,test=false){
  const id=++attempt;
  clearTimeout(stopTimer);
  const failure=()=>{
   if(id!==attempt||!canPlay())return;
   mediaReady=false;failed=true;update();
   notice(test?"音效無法播放，請用手機瀏覽器開啟並再試一次":"音效未能播放，請點右上角「試聽」")
  };
  try{
   player ||= new Audio();
   player.preload="auto";
   if(track!==k||player.error){track=k;player.src=url(k)}
   else player.currentTime=0;
   const result=player.play();
   Promise.resolve(result).then(()=>{
    if(id!==attempt||!canPlay())return;
    // Skip the very quiet lead-in of the mahjong collision.
    if(short){
     const start=k==="tile"?.50:.17;
     try{player.currentTime=start}catch{}
     stopTimer=setTimeout(()=>{if(id===attempt)player.pause()},k==="tile"?710:480)
    }
    mediaReady=true;failed=false;update();
    if(test)notice("正在試聽，請確認手機媒體音量")
   },failure)
  }catch{failure()}
 }
 function buffer(k,short){
  const src=context.createBufferSource();
  src.buffer=buffers.get(k);
  src.onended=()=>sources.delete(src);
  if(short){
   const gain=context.createGain(),t=context.currentTime;
   const length=k==="tile"?.71:.48;
   gain.gain.setValueAtTime(1,t);gain.gain.setValueAtTime(1,t+length-.08);
   gain.gain.linearRampToValueAtTime(0,t+length);
   src.connect(gain);gain.connect(context.destination);src.start(t,k==="tile"?.50:.17,length)
  }else{src.connect(context.destination);src.start()}
  sources.add(src);
  if(failed){failed=false;update()}
 }
 function play(k,short=false){
  if(!canPlay()||!activated)return;
  const id=++serial;
  function emit(){
   if(id!==serial||!canPlay())return;
   if(!native&&context?.state==="running"&&buffers.has(k)){
    try{buffer(k,short);return}catch{buffers.delete(k)}
   }
   media(k,short)
  }
  if(native||!context||buffers.has(k)){emit();return}
  load(k);
  // Do not drop a short effect if a player taps before decoding completes.
  let sent=false;
  const once=()=>{if(!sent){sent=true;clearTimeout(timer);emit()}};
  const timer=setTimeout(once,400);
  loading.get(k).then(once)
 }
 function listen(k){
  if(!allowed())return notice("聊天室音效由擁有者關閉");
  halt();activated=true;muted=false;failed=false;native=true;mediaReady=false;
  media(k,false,true);update()
 }
 function toggle(k){
  if(!allowed())return notice("聊天室音效由擁有者關閉");
  if(muted||!ready()){listen(k);return}
  muted=true;halt();update();notice("本機靜音")
 }
 function gesture(e){
  if(e.target?.closest?.("#audio,#listen"))return;
  unlock();
  if(native&&!mediaReady&&canPlay()&&e.type==="click"&&e.target?.closest?.("#primary,[data-chip],#secondary")){
   media(currentCue(),true)
  }
 }
 function currentCue(){
  const mode=document.querySelector("button[data-mode].on")?.dataset?.mode;
  return mode==="dice"?"dice":mode==="tile"?"tile":"deal"
 }
 // Touch activation occurs on release. LINE's webview may suspend again
 // after the user switches apps, so keep listening after the first tap.
 for(const event of ["pointerup","touchend","click","keydown"]){
  document.addEventListener(event,gesture,{capture:true,passive:true})
 }
 document.addEventListener("visibilitychange",()=>{
  if(document.hidden){halt();mediaReady=false;update()}
  else if(activated)unlock()
 });
 return {play,toggle,listen,update,ready,unlock}
}

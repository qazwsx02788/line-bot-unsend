// Audio failure modes and mobile activation. No microphone or external playback.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const code=fs.readFileSync("static/club/sound.js","utf8");
const next=()=>new Promise(ok=>setImmediate(ok));
function table({ios=false,fail=false,suspended=false,blocked=false}={}){
 const output=[],events={},messages=[];
 let enabled=true,icon,context;
 const document={hidden:false,addEventListener:(e,f)=>events[e]=f,querySelector:()=>({dataset:{mode:"half"}})};
 const ctx={document,setTimeout,clearTimeout,
  fetch:async path=>({ok:true,arrayBuffer:async()=>path}),
  window:{navigator:{userAgent:ios?"iPhone":""},AudioContext:class{
   constructor(){context=this;this.currentTime=0;this.state=suspended?"suspended":"running"}
   resume(){this.state="running";return Promise.resolve()}
   decodeAudioData(bytes){if(fail)throw Error("decode");return Promise.resolve(bytes)}
   createBufferSource(){return {connect(){},start(...args){output.push(["web",this.buffer,...args])},stop(){}}}
   createGain(){return {gain:{setValueAtTime(){},linearRampToValueAtTime(){}},connect(){}}}
  }},
  Audio:class{
   play(){if(blocked)return Promise.reject(Error("blocked"));output.push(["media",this.src]);return Promise.resolve()}
   pause(){}
  }};
 const sound=vm.runInNewContext(code+";createClubSound",ctx)({
  allowed:()=>enabled,changed:v=>icon=v,notice:v=>messages.push(v)
 });
 sound.update();
 return {output,events,sound,messages,document,icon:()=>icon,context:()=>context,off:()=>{enabled=false;sound.update()}};
}
(async()=>{
 for(const e of ["touchend","pointerup","click","keydown"]){
  const x=table({suspended:true});
  x.events[e]({type:e});
  x.sound.play("deal",true);
  await next();
  assert.equal(x.output.length,1);assert.equal(x.output[0][0],"web");
  assert.equal(x.icon().ready,true);
  x.context().state="interrupted";
  x.events.click({type:"click"});
  assert.equal(x.context().state,"running");
  x.sound.play("tile",true);
  assert.equal(x.output[1][3],.5);
  x.sound.toggle("tile");x.sound.play("dice");
  assert.equal(x.output.length,2);
  x.sound.toggle("dice");await next();
  assert.equal(x.output[2][0],"media");
  x.off();x.sound.toggle("tile");x.sound.play("deal");
  assert.equal(x.output.length,3)
 }
 for(const settings of [{fail:true},{ios:true}]){
  const x=table(settings);
  x.events.touchend({type:"touchend"});x.sound.play("deal",true);
  await next();
  assert.deepEqual(x.output,[["media","/static/sfx/deal.mp3"]]);
  x.document.hidden=true;x.events.visibilitychange();x.sound.play("dice");
  assert.equal(x.output.length,1)
 }
 const x=table({blocked:true});
 x.sound.toggle("tile");await next();
 assert.ok(x.icon().failed);assert.ok(x.messages.length);
 console.log("Audio activation, retry, short clips, mute and fallback OK");
})()

const vm=require("node:vm"),fs=require("node:fs"),assert=require("node:assert/strict");
class Element{
 constructor(tag="DIV"){this.tagName=tag;this.events={};this.value="";this.children=[];this.classList={toggle(){}}}
 style={};dataset={};
 append(...els){for(const el of els)el.parent=this;this.children.push(...els)}
 remove(){this.parent.children=this.parent.children.filter(el=>el!==this)}
 contains(el){return this.children.includes(el)}
 scrollIntoView(){this.scrolled=true}
 get lastElementChild(){return this.children.at(-1)}
 replaceChildren(...els){this.children=els}
 get firstChild(){return this.children[0]}
 addEventListener(k,v){this.events[k]=v}
 showModal(){this.open=true}
 close(){this.open=false;this.events.close?.()}
 load(){} pause(){} removeAttribute(){}
}
const els={},get=id=>els[id]??=new Element();
const doc=new Element();doc.getElementById=get;doc.createElement=t=>new Element(t.toUpperCase());
let denied=true,stopped=0;
const mediaDevices={async getUserMedia(){
 if(denied)throw Error("denied");
 return {getTracks:()=>[{stop(){stopped++}}]}
}};
class MediaRecorder {
 constructor(stream){this.stream=stream}
 start(){this.state="recording"}
 stop(){
  this.state="inactive";this.ondataavailable({data:new Blob(["example recording"])});
  this.onstop?.()
 }
}
let plays=0;
class Audio{play(){plays++;return Promise.resolve()}pause(){}}
const timers=new Map(),speech=get("speech");
const chat=vm.runInNewContext(fs.readFileSync("static/club/chat.js","utf8")+";createTableChat",{
 document:doc,window:{MediaRecorder},navigator:{mediaDevices},MediaRecorder,Audio,URL,Blob,setInterval,clearInterval,
 setTimeout(fn,ms){timers.set(fn,ms);return fn},clearTimeout(fn){timers.delete(fn)}
})({bearer:()=>"none"});
(async()=>{
 chat.receive({id:"one",practice:true});
 chat.position([{me:true,x:50,y:400,r:20,edge:310}],360,430);
 get("chatBtn").onclick();
 assert.ok(get("chat").open);
 await get("mic").onclick();
 assert.ok(get("chatAlert").textContent.includes("麥克風"));
 assert.equal(get("words").disabled,false);
 get("words").value="<b>hello</b>";
 await get("composer").onsubmit({preventDefault(){}});
 assert.equal(get("feed").children[0].children[1].textContent,"<b>hello</b>");
 assert.equal(get("chat").open,false);
 assert.equal(speech.firstChild.lastElementChild.textContent,"<b>hello</b>");
 assert.equal(speech.firstChild.style.left,"76px");
 speech.firstChild.onclick();
 assert.ok(get("feed").firstChild.scrolled);
 denied=false;
 await get("mic").onclick();await get("mic").onclick();
 assert.equal(stopped,1);assert.equal(get("draft").hidden,false);
 get("discard").onclick();
 assert.equal(get("draft").hidden,true);
 await get("mic").onclick();await get("mic").onclick();
 await get("composer").onsubmit({preventDefault(){}});
 assert.equal(get("feed").children.length,2);
 assert.equal(speech.children.length,1);
 assert.equal(plays,0);
 await speech.firstChild.onclick();
 assert.equal(plays,1);
 assert.match(speech.firstChild.lastElementChild.textContent,/停止/);
 await speech.firstChild.onclick();
 assert.match(speech.firstChild.lastElementChild.textContent,/語音/);
 get("chatBtn").onclick();
 await get("mic").onclick();doc.hidden=true;doc.events.visibilitychange();
 assert.equal(stopped,3);
 chat.receive({id:"two",practice:false,chat:{at:1,items:[{id:"a",name:"guest",at:1,text:"hi"}]}});
 assert.equal(get("chat").open,false);
 assert.equal(get("feed").children.length,1);
 assert.equal(get("unread").textContent,"1");
 const seats=[{speaker:"p",x:20,y:80,r:15,side:true},{speaker:"q",x:260,y:80,r:15,side:true}];
 const items=[{id:"b",speaker:"q",name:"同名",at:19,text:"右邊"},{id:"c",speaker:"p",name:"同名",at:20,text:"左邊"}];
 chat.receive({id:"three",chat:{at:20,items:[{id:"old",at:1,text:"old"},...items]}});
 chat.position(seats,360,430);
 assert.equal(speech.children.length,2);
 assert.equal(speech.firstChild.style.right,"121px");
 assert.equal(speech.lastElementChild.style.left,"41px");
 chat.position(seats.map(s=>({...s,x:280-s.x})),360,430);
 assert.equal(speech.firstChild.style.left,"41px");
 assert.equal(speech.lastElementChild.style.right,"121px");
 for(const fn of [...timers.keys()])fn();
 assert.equal(speech.children.length,0);
 chat.receive({id:"three",chat:{at:21,items}});
 assert.equal(speech.children.length,0);
 get("chatBtn").onclick();assert.ok(get("unread").hidden);
 chat.reset();assert.equal(get("feed").children.length,0);
 assert.equal(timers.size,0);
 console.log("Text, unread count, voice drafts, permission refusal, mic cleanup and table isolation OK")
})()

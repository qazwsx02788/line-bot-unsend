const vm=require("node:vm"),fs=require("node:fs"),assert=require("node:assert/strict");
class Element{
 constructor(tag="DIV"){this.tagName=tag;this.events={};this.value="";this.children=[];this.classList={toggle(){}}}
 append(...els){this.children.push(...els)}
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
const chat=vm.runInNewContext(fs.readFileSync("static/club/chat.js","utf8")+";createTableChat",{
 document:doc,window:{MediaRecorder},navigator:{mediaDevices},MediaRecorder,URL,Blob,setInterval,clearInterval
})({bearer:()=>"none"});
(async()=>{
 chat.receive({id:"one",practice:true});
 get("chatBtn").onclick();
 assert.ok(get("chat").open);
 await get("mic").onclick();
 assert.ok(get("chatAlert").textContent.includes("麥克風"));
 assert.equal(get("words").disabled,false);
 get("words").value="<b>hello</b>";
 await get("composer").onsubmit({preventDefault(){}});
 assert.equal(get("feed").children[0].children[1].textContent,"<b>hello</b>");
 denied=false;
 await get("mic").onclick();await get("mic").onclick();
 assert.equal(stopped,1);assert.equal(get("draft").hidden,false);
 get("discard").onclick();
 assert.equal(get("draft").hidden,true);
 await get("mic").onclick();await get("mic").onclick();
 await get("composer").onsubmit({preventDefault(){}});
 assert.equal(get("feed").children.length,2);
 await get("mic").onclick();doc.hidden=true;doc.events.visibilitychange();
 assert.equal(stopped,3);
 chat.receive({id:"two",practice:false,chat:{at:1,items:[{id:"a",name:"guest",at:1,text:"hi"}]}});
 assert.equal(get("chat").open,false);
 assert.equal(get("feed").children.length,1);
 assert.equal(get("unread").textContent,"1");
 get("chatBtn").onclick();assert.ok(get("unread").hidden);
 chat.reset();assert.equal(get("feed").children.length,0);
 console.log("Text, unread count, voice drafts, permission refusal, mic cleanup and table isolation OK")
})()

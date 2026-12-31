// Offline view logic test. Fake nodes and HTTP responses, no browser or network.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('static/club/index.html','utf8');
assert.doesNotMatch(html,/id="listen"|試聽/);
assert.match(html,/id="audio"/);
const ids=new Map();
let now=0,id=0;
const frames=new Map(), drawn=[];
const ctx=new Proxy({measureText:s=>({width:s.length*10}),drawImage:i=>{if(i.src)drawn.push(i.src)},
 createLinearGradient:()=>({addColorStop(){}}),createRadialGradient:()=>({addColorStop(){}})},
 {get:(target,key)=>target[key]??(()=>{})});
class Node{
 addEventListener(){}
 get clientWidth(){return 370}
 get clientHeight(){return 430}
 getBoundingClientRect(){return {width:370,height:430,left:0,top:0}}
 getContext(){return ctx}
 constructor(data={}) {this.dataset=data;this.children=[];this.style={setProperty(){}};this.classList={toggle(){}};this.value='100'}
 replaceChildren(...args){this.children=args}
 append(...args){for(const node of args)if(typeof node==="object")node.parent=this;this.children.push(...args)}
 remove(){this.parent.children=this.parent.children.filter(n=>n!==this)}
 removeAttribute(){}
 get firstChild(){return this.children[0]}
 get firstElementChild(){return this}
 setAttribute(){}
 showModal(){this.open=true}
 close(){this.open=false}
 querySelector(){return this}
 play(){return Promise.resolve()}
}
for(const m of html.matchAll(/ id="([^"]+)"/g))ids.set(m[1],new Node());
const selectors={};
for(const m of html.matchAll(/ data-([a-z]+)="([^"]+)"/g))(selectors['[data-'+m[1]+']']??=[]).push(new Node({[m[1]]:m[2]}));
const document={getElementById:k=>ids.get(k),createElement:()=>new Node(),querySelector:()=>new Node(),querySelectorAll:q=>selectors[q],addEventListener(){}};
const recordings=JSON.parse(fs.readFileSync(0,'utf8'));
const calls=[],audio=[];
const context={document,location:{hash:'',search:''},URLSearchParams,window:{innerWidth:390,matchMedia:()=>({matches:false})},AbortController,setTimeout,clearTimeout,clearInterval,console,
 Date:class extends Date{static now(){return now}},Image:class{naturalWidth=150},audio,
 requestAnimationFrame:fn=>{frames.set(++id,fn);return id},cancelAnimationFrame:k=>frames.delete(k),
fetch:async(path,opts)=>{
 if(path.startsWith("/static/sfx/"))return {ok:true,arrayBuffer:async()=>path.split("/").at(-1).split(".")[0]};
 const input=JSON.parse(opts.body);calls.push(input);
 const next=recordings.shift();assert.equal(input.op,next.op);
 if(input.op==='confirm')assert.deepEqual(input.pick,next.pick);
 if(input.op==='bet'&&next.state.deal)now=next.state.deal.start-200;
 if(next.state.reveal)now=next.state.reveal.start-350;
 return {ok:true,json:async()=>({token:"demo-this",state:next.state})}
}};
for(const f of ["chat","sound","oval","poker"])vm.runInNewContext(fs.readFileSync('static/club/'+f+'.js','utf8'),context);
context.window.AudioContext=class{
 state="running";currentTime=0;
 decodeAudioData(data){return Promise.resolve(data)}
 createGain(){return {gain:{setValueAtTime(){},linearRampToValueAtTime(){}},connect(){}}}
 createBufferSource(){return {connect(){},start(){audio.push(this.buffer)}}}
};
vm.runInNewContext(fs.readFileSync('static/club/table.js','utf8'),context);
const get=k=>ids.get(k);
function checkTurns(){
 const s=vm.runInNewContext('state',context);
 audio.length=0;
 assert.equal(get('primary').disabled,true);
 assert.equal(s.seats.length,5);
 for(let i=0;i<=5;i++){
  now=s.reveal.start+(i+.92)*s.reveal.step;drawn.length=0;
  const callbacks=[...frames.values()];frames.clear();
  callbacks.forEach(f=>f());
  if(i===5)break;
  assert.equal(audio.length,i+1);
  assert.equal(audio[i],s.mode==='tile'?'tile':'deal');
  assert.ok(get('verdict').textContent.includes(s.hands[i].title));
  assert.equal(get('more').children.length,0);
  assert.equal(get('myNet').textContent,'$0');
  for(const row of get('netRows').children)assert.equal(row.children[2].textContent,'$0');
  for(const row of get('rows').children)assert.equal(row.children[2].textContent,'—');
  if(s.mode==='niu')assert.equal(drawn.filter(x=>x.endsWith('/back.png')).length,(4-i)*5);
  else if(s.mode==="half")assert.equal(drawn.filter(x=>x.endsWith('/back.png')).length,s.seats.filter(p=>!p.me&&p.turn>i).length);
  else assert.ok(!drawn.some(x=>x.endsWith('/jade.png')));
 }
 assert.equal(get('more').children.length,5);
 assert.equal(get('myNet').textContent,vm.runInNewContext('signed(state.delta)',context));
 assert.equal(get('netRows').children.length,5);
 assert.match(get('through').textContent,/1 局/);
 assert.equal(get('primary').disabled,false);
}
async function sendAtTable(mode){
 get("chatBtn").onclick();
 get("words").value=mode;
 await get("composer").onsubmit({preventDefault(){}});
 assert.equal(get("chat").open,false,get("chatAlert").textContent);
 const bubble=get("speech").firstChild;
 assert.equal(bubble.children[1].textContent,mode);
 if(mode==="dice")assert.equal(bubble.dataset.tail,"none");
 else {
  assert.equal(bubble.dataset.tail,"left");
  assert.ok(parseFloat(bubble.style.top)>215,"own message appears by bottom seat");
 }
}
setImmediate(async()=>{
 vm.runInNewContext("gameSound.unlock()",context);
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(get('primary').textContent,'下注並發牌');
 assert.match(get('counter').textContent,/52/);
 await sendAtTable("niu");
 assert.deepEqual(selectors['[data-mode]'].map(b=>b.dataset.mode),['niu','tile','half','dice','poker']);
 selectors['[data-chip]'][1].onclick();
 await get('primary').onclick();
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(calls.at(-1).amount,50);
 const deal=vm.runInNewContext('state.deal',context);
 function advance(t){
  now=t;const callbacks=[...frames.values()];frames.clear();callbacks.forEach(f=>f());
 }
 advance(deal.start+500);
 assert.equal(get('rack').hidden,true);
 assert.equal(get('primary').disabled,true);
 advance(deal.start+deal.duration+1);
 assert.equal(get('rack').children.length,5);
 assert.equal(get('rack').hidden,false);
 get('rack').children[0].onclick();
 assert.equal(get('primary').disabled,true);
 get('secondary').onclick();
 for(const i of recordings[0].pick)get('rack').children[i].onclick();
 assert.equal(get('primary').disabled,false);
 await get('primary').onclick();
 assert.equal(get('rack').hidden,true);
 checkTurns();
 assert.match(get('verdict').textContent,/\$/);
 assert.equal(get('primary').textContent,'下一局');
 assert.equal(get('rows').children.length,5);
 const firstTotal=get('myNet').textContent;
 get('tally').onclick();
 assert.equal(get('totals').open,true);
 await get('primary').onclick();
 assert.equal(get('primary').textContent,'收牌中…');
 advance(now+1000);
 assert.equal(get('myNet').textContent,firstTotal);
 assert.match(get('through').textContent,/1 局/);
 assert.equal(get('primary').textContent,'下注並發牌');
 for(const b of selectors['[data-mode]'].slice(1)){
    await b.onclick();
    if(b.dataset.mode==="poker"){
     assert.equal(get("pokerSetup").hidden,false);
     get("pBuy").value="1000";get("pSmall").value="5";get("pBig").value="10";
     await get("pokerSetup").onsubmit({preventDefault(){}});
     assert.equal(get("pokerSeats").children.length,5);
     const controls=()=>get("pokerActions").children.at(-1).children;
     await controls()[0].onclick();
     while(recordings.length){
      assert.equal(get("pokerBoard").children.length,5);
      assert.equal(controls()[0].textContent,"棄牌");
      await controls()[1].onclick();
      if(get("modal").open)await get("confirm").onclick()
     }
     assert.equal(get("pokerStreet").textContent,"本手結束");
     assert.equal(get("pokerBoard").children.filter(c=>c.children.length).length,5);
     vm.runInNewContext("PokerTable.clear()",context);
     continue
    }
    await sendAtTable(b.dataset.mode);
    assert.equal(get('totals').open,false);
    assert.equal(get('tally').hidden,b.dataset.mode==='dice');
    assert.equal(get('myNet').textContent,'$0');
    if(b.dataset.mode==="half"){
     assert.equal(get('primary').textContent,"下注並發牌");
     assert.equal(get('odds').hidden,false);
     await get("primary").onclick();await new Promise(resolve=>setImmediate(resolve));
     const halfDeal=vm.runInNewContext('state.deal',context);
     audio.length=0;
     advance(halfDeal.start+100);
     assert.deepEqual(audio,['deal']);
     advance(halfDeal.start+halfDeal.duration+1);
     assert.equal(get('primary').textContent,'要牌');
     assert.equal(get('secondary').textContent,'停牌');
     await get('primary').onclick();
     assert.deepEqual(audio,['deal','deal']);
     if(vm.runInNewContext('state.half',context))await get('secondary').onclick();
     checkTurns();
     continue
    }
    assert.equal(get('primary').textContent,b.dataset.mode==='dice'?'擲骰子':'下注並開牌');
    await get('primary').onclick();await new Promise(resolve=>setImmediate(resolve));
    if(b.dataset.mode==='tile')checkTurns();
    if(b.dataset.mode==='dice')assert.equal(audio.at(-1),'dice');
    assert.match(get('verdict').textContent,b.dataset.mode==='tile'?/\$/:/點/);
 }
 assert.deepEqual(recordings,[]);
 vm.runInNewContext(`totals({banker:"A",number:3,finished:true,seats:[
   {name:"A",host:true,me:true,delta:-50,net:150},{name:"A",delta:50,net:-150}]},true)`,context);
 assert.equal(get('myNet').textContent,'+$200');
 assert.equal(get('netRows').children[1].children[2].textContent,'−$200');
 vm.runInNewContext(`totals({banker:"A",number:3,finished:true,seats:[
   {name:"A",host:true,me:true,delta:-50,net:150},{name:"A",delta:50,net:-150}]},false)`,context);
 assert.equal(get('myNet').textContent,'+$150');
 assert.equal(get('netRows').children[0].children[1].textContent,'−$50');
 assert.equal(get('netRows').children[1].children[2].textContent,'−$150');
 vm.runInNewContext("tableChat.reset()",context);
 console.log('Practice UI logic passed');
});

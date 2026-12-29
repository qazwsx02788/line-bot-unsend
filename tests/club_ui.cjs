// Offline view logic test. Fake nodes and HTTP responses, no browser or network.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('static/club/index.html','utf8');
const ids=new Map();
class Node{
 constructor(data={}) {this.dataset=data;this.children=[];this.style={setProperty(){}};this.classList={toggle(){}};this.value='100'}
 replaceChildren(...args){this.children=args}
 append(...args){this.children.push(...args)}
 get firstChild(){return this.children[0]}
 get firstElementChild(){return this}
 setAttribute(){}
 querySelector(){return this}
 play(){return Promise.resolve()}
}
for(const m of html.matchAll(/ id="([^"]+)"/g))ids.set(m[1],new Node());
const selectors={};
for(const m of html.matchAll(/ data-([a-z]+)="([^"]+)"/g))(selectors['[data-'+m[1]+']']??=[]).push(new Node({[m[1]]:m[2]}));
const document={getElementById:k=>ids.get(k),createElement:()=>new Node(),querySelector:()=>new Node(),querySelectorAll:q=>selectors[q],addEventListener(){}};
const recordings=JSON.parse(fs.readFileSync(0,'utf8'));
const calls=[];
const context={document,location:{hash:'',search:''},URLSearchParams,window:{innerWidth:390},AbortController,setTimeout,clearTimeout,console,
fetch:async(path,opts)=>{
 const input=JSON.parse(opts.body);calls.push(input);
 const next=recordings.shift();assert.equal(input.op,next.op);
 return {ok:true,json:async()=>({token:"demo-this",state:next.state})}
}};
vm.runInNewContext(fs.readFileSync('static/club/table.js','utf8'),context);
const get=k=>ids.get(k);
setImmediate(async()=>{
 assert.equal(get('primary').textContent,'下注並開牌');
 assert.match(get('counter').textContent,/416/);
 const banker=selectors['[data-side]'][2];banker.onclick();
 selectors['[data-chip]'][1].onclick();
 await get('primary').onclick();
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(calls.at(-1).amount,50);assert.equal(calls.at(-1).side,'banker');
 assert.equal(get('primary').textContent,'下一局');
 assert.equal(get('rows').children.length,2);
 assert.equal(get('stage').firstChild.children.length,2);
 await get('primary').onclick();
 for(const b of selectors['[data-mode]'].slice(1)){
    await b.onclick();
    assert.equal(get('primary').textContent,b.dataset.mode==='dice'?'擲骰子':'下注並開牌');
    await get('primary').onclick();await new Promise(resolve=>setImmediate(resolve));
    assert.match(get('verdict').textContent,/點/);
 }
 assert.deepEqual(recordings,[]);console.log('Practice UI logic passed');
});

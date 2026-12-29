const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')

// Run the shipped scripts together, including the actual tree click handlers.
function viewer(origin='http://localhost'){
 const elements=new Map()
 function events(){
  const listeners={}
  return {
   addEventListener(type,fn){(listeners[type]??=[]).push(fn)},
   emit(type){for(const fn of listeners[type]||[])fn()}
  }
 }
 function element(){
  return {
   ...events(),dataset:{},style:{},children:[],value:'',textContent:'',
   classList:{contains(name){return name==='mini'&&this.mini}},
   append(...nodes){this.children.push(...nodes)},
   prepend(node){this.children.unshift(node)},
   replaceChildren(...nodes){this.children=nodes},
   contains(node){return this===node||this.children.some(child=>child.contains?.(node))},
   focus(){context.document.activeElement=this},
   getElementsByClassName(){return []},
   querySelectorAll(selector){return selector==='button'?people(this):[]},
   setAttribute(key,value){this[key]=value}
  }
 }
 function get(id){
  if(!elements.has(id))elements.set(id,element())
  return elements.get(id)
 }
 const context=vm.createContext({
  document:{...events(),location:{origin},getElementById:get,createElement:element,createTextNode:s=>s},
  window:events(),location:{hostname:new URL(origin).hostname},performance,
  MutationObserver:class{constructor(fn){this.fn=fn}observe(node){node.mutate=this.fn}},
  setInterval(){},showWindow(node){node.open=true;node.classList.mini=false;node.mutate?.()}
 })
 for(const file of ['info','site'])
  vm.runInContext(fs.readFileSync(__dirname+'/../dist/'+file+'.js','utf8'),context)
 function people(node=get('rooms')){
  if(node.title?.includes(' — '))return [node]
  return node.children.flatMap(people)
 }
 return {get,people,display:context.display,unavailable:context.unavailable,context}
}

function room(name,...people){
 return {name,parent:-1,users:people.map(p=>p[0]),
  details:people.map(([,session,ping,profile])=>({session,ping,profile,state:'active',traffic:[]}))}
}
const first=['Same','one',12],second=['Same','two',95]

test('the title flag follows the selected session through moves and renames',()=>{
 const html=fs.readFileSync(__dirname+'/../dist/index.html','utf8')
 assert.match(html,/id="infoTitle">Connection Info<\/span><span id="infoCountry" role="img" hidden>/)
 const {get,people,display,unavailable}=viewer()
 const lobby=room('Lobby',first,second)
 lobby.details[0].country='CA'
 lobby.details[1].country='US'
 display([lobby])
 people()[1].onclick()
 const flag=get('infoCountry')
 assert.equal(flag.hidden,false)
 assert.equal(flag.title,'United States')
 assert.equal(flag['aria-label'],'United States')
 assert.equal(flag.style.backgroundPosition,'-325px -281px')
 const den=room('Den',['Tyler','two',13])
 den.details[0].country='CA'
 display([room('Lobby',first),den])
 assert.equal(get('infoTitle').textContent,'Connection Info – Tyler')
 assert.equal(flag.title,'Canada')
 assert.equal(flag.style.backgroundPosition,'-1px -29px')
 unavailable()
 assert.equal(flag.hidden,true)
 assert.equal(flag.title,'')
 assert.equal(flag.style.backgroundPosition,'')
 display([den])
 assert.equal(flag.hidden,false)
 display([room('Den',['Tyler','new-session',13])])
 assert.equal(flag.hidden,true)
})

test('a client without a country never inherits another user’s flag',()=>{
 const {get,people,display}=viewer()
 const lobby=room('Lobby',first,second)
 lobby.details[0].country='DE'
 display([lobby])
 people()[0].onclick()
 assert.equal(get('infoCountry').title,'Germany')
 people()[1].onclick()
 for(const code of [undefined,null,'','ZZ','USA','us','../','<img>']){
  lobby.details[1].country=code
  display([lobby])
  assert.equal(get('infoCountry').hidden,true)
  assert.equal(get('infoCountry')['aria-label'],'')
 }
})

test('client name is followed by just the live status icon',()=>{
 const html=fs.readFileSync(__dirname+'/../dist/index.html','utf8').split('id="info"')[1].split('</dialog>')[0]
 assert.doesNotMatch(html,/<dt>Status|Server average ping/)
 assert.match(html,/Client name<\/dt><dd><span id="nickname"><\/span><span id="presence" role="img"/)
 const {get,people,display}=viewer()
 for(const [state,label] of Object.entries({active:'Unmuted and active',muted:'Muted',deafened:'Deafened',away:'Away'})){
  const lobby=room('Lobby',first)
  lobby.details[0].state=state
  display([lobby])
  if(state==='active')people()[0].onclick()
  assert.equal(get('nickname').textContent,'Same')
  const icon=get('presence')
  assert.equal(icon.className,'ico person '+state)
  assert.equal(icon.title,label)
  assert.equal(icon['aria-label'],label)
  assert.equal(icon.textContent,'')
  assert.equal(icon.hidden,false)
 }
})

test('only client measurements appear, with real zero loss distinct from missing data',()=>{
 const {get,people,display}=viewer()
 const lobby=room('Lobby',first,second)
 Object.assign(lobby.details[1],{ping:null,average:55})
 lobby.details[0].loss=[4.5,6.1]
 display([lobby])
 people()[1].onclick()
 assert.equal(get('ping').hidden,true)
 assert.equal(get('pingLabel').hidden,true)
 assert.equal(get('ping').textContent,'')
 assert.equal(get('packetLoss').hidden,true)
 Object.assign(lobby.details[1],{ping:25.27,loss:[0,0.125],traffic:[[120,140]]})
 display([lobby])
 assert.equal(get('ping').hidden,false)
 assert.equal(get('pingLabel').hidden,false)
 assert.equal(get('ping').textContent,'25.3 ms')
 assert.equal(get('packetLoss').hidden,false)
 assert.equal(get('lossIn').textContent,'0.00 %')
 assert.equal(get('lossOut').textContent,'0.13 %')
 assert.deepEqual(get('traffic').children[0].children.map(td=>td.textContent),['Packets transferred','120','140'])
 Object.assign(lobby.details[1],{ping:null,loss:[null,0]})
 display([lobby])
 assert.equal(get('ping').hidden,true)
 assert.equal(get('ping').textContent,'')
 assert.equal(get('lossIn').textContent,'—')
 assert.equal(get('lossOut').textContent,'0.00 %')
 lobby.details[1].loss=[null,null]
 display([lobby])
 assert.equal(get('packetLoss').hidden,true)
})

test('the second namesake keeps its own metrics through rename, move and profile recovery',()=>{
 const {get,people,display,context}=viewer()
 display([room('Lobby',first,second)])
 people()[1].onclick()
 assert.equal(get('ping').textContent,'95 ms')
 assert.equal(get('showProfile').disabled,true)
 people()[1].focus()
 display([room('Lobby',first),room('Den',['Renamed','two',87,'stats-ref'])])
 assert.equal(context.document.activeElement,people()[1])
 assert.equal(get('nickname').textContent,'Renamed')
 assert.equal(get('infoTitle').textContent,'Connection Info – Renamed')
 assert.equal(get('ping').textContent,'87 ms')
 assert.equal(get('showProfile').disabled,false)
 let opened
 context.openProfile=(...args)=>{opened=args}
 get('showProfile').onclick()
 assert.deepEqual(opened,['Renamed','stats-ref'])
 display([room('Lobby',first),room('Den',['Renamed','two',82])])
 assert.equal(get('ping').textContent,'82 ms')
 assert.equal(get('showProfile').disabled,true)
})

test('a session-only change refreshes click handlers without retargeting the open window',()=>{
 const {get,people,display,unavailable}=viewer()
 display([room('Lobby',first),room('Den',second)])
 people()[1].onclick()
 assert.equal(get('ping').textContent,'95 ms')
 unavailable()
 assert.equal(get('stats').hidden,true)
 assert.match(get('notice').textContent,/unavailable/)
 display([room('Lobby',first),room('Den',second)])
 assert.equal(get('stats').hidden,false)
 display([room('Lobby',first),room('Den',['Same','replacement',43])])
 assert.equal(get('stats').hidden,true)
 assert.match(get('notice').textContent,/disconnected/)
 assert.equal(get('showProfile').disabled,true)
 people()[1].onclick()
 assert.equal(get('stats').hidden,false)
 assert.equal(get('ping').textContent,'43 ms')
})

test('missing or ambiguous references never select by label or position',()=>{
 const {get,people,display}=viewer()
 for(const ref of [undefined,'','duplicate']){
  display([room('Lobby',['Same',ref,12],['Same',ref,95])])
  people()[1].onclick()
  assert.equal(get('stats').hidden,true)
  assert.equal(get('showProfile').disabled,true)
  assert.ok(get('notice').textContent)
 }
})

test('a legacy live profile is usable, but losing it never switches to a namesake',()=>{
 const {get,people,display}=viewer()
 const a=['Same',undefined,12,'profile-a'],b=['Same',undefined,95,'profile-b']
 display([room('Lobby',a,b)])
 people()[1].onclick()
 assert.equal(get('ping').textContent,'95 ms')
 display([room('Lobby',b,a)])
 assert.equal(get('ping').textContent,'95 ms')
 display([room('Lobby',a),{name:'Den',parent:-1,users:['Same']}])
 assert.equal(get('stats').hidden,true)
 assert.equal(get('showProfile').disabled,true)
})

const one='1'.repeat(32),two='2'.repeat(32)
function pingViewer(origin='https://thelounge.to'){
 const ui=viewer(origin),{context,get}=ui
 const calls=[],timers=new Map(),info=get('info')
 let now=0
 // Keep the ordinary live viewer lifecycle running without any real network.
 const events=class {addEventListener(){} close(){}}
 context.window.EventSource=events
 Object.assign(context,{
  EventSource:events,AbortController,performance:{now:()=>now},
  setTimeout(fn,ms){timers.set(fn,now+ms);return fn},
  clearTimeout(fn){timers.delete(fn)},
  fetch(url,opts){
   return new Promise(resolve=>{
    calls.push({url,...opts,finish:async(ms,ok=true)=>{
     resolve({ok,json:async()=>({ms})})
     await new Promise(done=>setImmediate(done))
    }})
   })
  }
 })
 function advance(ms){
  now+=ms
  for(const [fn,due] of [...timers])if(due<=now&&timers.delete(fn))fn()
 }
 function close(){info.open=false;info.mutate?.();info.emit('close')}
 function minimize(value){info.classList.mini=value;info.mutate()}
 const roster=[room('Lobby',['Same',one],['Same',two])]
 ui.display(roster)
 return {...ui,roster,calls,advance,close,minimize,ping:()=>get('ping').textContent}
}

test('one request per explicit opening, never periodic and never sending an address',async()=>{
 const {calls,people,display,roster,advance,get,ping,close}=pingViewer()
 advance(30000)
 display(roster)
 assert.equal(calls.length,0)
 people()[1].onclick()
 assert.equal(calls.length,1)
 const req=calls[0]
 assert.equal(req.method,'POST')
 assert.equal(req.url,'/api/channels?ping=1')
 assert.equal(req.mode,'same-origin')
 assert.equal(req.headers['Content-Type'],'text/plain')
 assert.equal(req.body,two)
 assert.equal(ping(),'…')
 await req.finish(12.36)
 assert.equal(ping(),'≈ 12.4 ms')
 assert.match(get('ping').title,/ICMP/)
 assert.equal(get('pingLabel').hidden,false)
 for(let i=0;i<60;i++){
  advance(10000)
  roster[0].details[1].country=i%2?'CA':'US'
  display(roster)
 }
 assert.equal(get('infoCountry').title,'Canada')
 people()[1].onclick()
 assert.equal(ping(),'≈ 12.4 ms')
 assert.equal(calls.length,1)
 close()
 people()[1].onclick()
 assert.equal(calls.length,2)
 await calls[1].finish(null)
 assert.equal(ping(),'N/A')
 assert.equal(get('packetLoss').hidden,true)
 close()
 advance(30000)
 display(roster)
 assert.equal(calls.length,2)
})

test('changing clients, stale responses, and disconnects cannot cross sessions',async()=>{
 const {calls,people,display,advance,ping,get}=pingViewer('https://ts.thelounge.to')
 people()[0].onclick()
 people()[1].onclick()
 assert.equal(calls[0].signal.aborted,true)
 await calls[1].finish(16)
 await calls[0].finish(90)
 assert.equal(ping(),'≈ 16 ms')
 advance(10000)
 assert.equal(calls.length,2)
 people()[0].onclick()
 assert.equal(calls[2].body,one)
 display([room('Lobby',['Same',two],['Same','3'.repeat(32)])])
 assert.equal(calls[2].signal.aborted,true)
 assert.equal(get('stats').hidden,true)
 await calls[2].finish(100)
 advance(30000)
 assert.equal(calls.length,3)
})

test('restoring a window, tab or page never rechecks latency',()=>{
 const {calls,people,advance,close,minimize,context:{window,document}}=pingViewer()
 people()[0].onclick()
 for(const [stop,start] of [
  [()=>minimize(true),()=>minimize(false)],
  [()=>{document.hidden=true;document.emit('visibilitychange')},()=>{document.hidden=false;document.emit('visibilitychange')}],
  [()=>window.emit('pagehide'),()=>window.emit('pageshow')]
 ]){
  const before=calls.length
  stop()
  assert.equal(calls.at(-1).signal.aborted,true)
  advance(20000)
  assert.equal(calls.length,before)
  start()
  advance(20000)
  assert.equal(calls.length,before)
  close()
  people()[0].onclick()
  assert.equal(calls.length,before+1)
 }
})

test('native ping takes precedence while stale, ambiguous and profile-only references never trigger ICMP',async()=>{
 const {calls,people,display,roster,advance,ping,get,close}=pingViewer()
 for(const entries of [[['A',undefined,null,one]],[['A','short']],[['A',one],['B',one]]]){
  display([room('Lobby',...entries)])
  people()[0].onclick()
  assert.equal(calls.length,0)
 }
 roster[0].details[0].ping=0
 display(roster)
 people()[0].onclick()
 assert.equal(ping(),'0 ms')
 assert.equal(calls.length,0)
 roster[0].details[0].ping=null
 display(roster)
 assert.equal(calls.length,0)
 close()
 people()[0].onclick()
 assert.equal(calls.length,1)
 roster[0].details[0].ping=8
 display(roster)
 assert.equal(calls[0].signal.aborted,true)
 await calls[0].finish(10)
 advance(20000)
 assert.equal(ping(),'8 ms')
 assert.equal(get('ping').title,'')
 assert.equal(calls.length,1)
 const preview=pingViewer('https://preview.example')
 preview.people()[1].onclick()
 assert.equal(preview.calls.length,0)
})

test('timeouts, invalid readings and errors report N/A without triggering extra attempts',async()=>{
 const {calls,people,advance,ping,close}=pingViewer()
 people()[0].onclick()
 advance(4000)
 assert.equal(calls[0].signal.aborted,true)
 await calls[0].finish(9)
 assert.equal(ping(),'N/A')
 for(const [ms,ok] of [[-1,true],[5,false],['9',true],[0,true]]){
  const count=calls.length
  advance(60000)
  assert.equal(calls.length,count)
  close()
  people()[0].onclick()
  await calls.at(-1).finish(ms,ok)
  assert.equal(ping(),ms===0?'≈ 0 ms':'N/A')
 }
 assert.equal(calls.length,5)
})

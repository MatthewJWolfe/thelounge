const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')

// Run the shipped scripts together, including the actual tree click handlers.
function viewer(){
 const elements=new Map()
 function element(){
  return {
   dataset:{},children:[],value:'',textContent:'',
   append(...nodes){this.children.push(...nodes)},
   prepend(node){this.children.unshift(node)},
   replaceChildren(...nodes){this.children=nodes},
   contains(node){return this===node||this.children.some(child=>child.contains?.(node))},
   focus(){context.document.activeElement=this},
   getElementsByClassName(){return []},
   querySelectorAll(selector){return selector==='button'?people(this):[]},
   addEventListener(){},setAttribute(key,value){this[key]=value}
  }
 }
 function get(id){
  if(!elements.has(id))elements.set(id,element())
  return elements.get(id)
 }
 const context=vm.createContext({
  document:{getElementById:get,createElement:element,createTextNode:s=>s,addEventListener(){}},
  window:{addEventListener(){}},location:{hostname:'localhost'},performance,
  setInterval(){},showWindow(){}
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

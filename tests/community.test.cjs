const test=require('node:test')
const assert=require('node:assert/strict')
const vm=require('node:vm')
const fs=require('node:fs')
const context=vm.createContext({
 $:()=>({addEventListener(){}}),
 clientSort:new Intl.Collator('en')
})
vm.runInContext(fs.readFileSync(__dirname+'/../dist/community.js','utf8'),context)
const now=Date.UTC(2026,11,22)/1000
const sample=[
 {nickname:'A',firstConnected:Date.UTC(2015,0,1,3)/1000,lastSeen:now-86400*7,connections:11,measured:3,seconds:3601},
 {nickname:'B',firstConnected:null,lastSeen:now-86400*30,connections:30,measured:0,seconds:null},
 {nickname:'C',firstConnected:now-86400*60,lastSeen:now-86400*60,online:true,connections:1,measured:1,seconds:3900}
]
test('counts one row per identity, includes live clients, uses Toronto years',()=>{
 const t=context.communityTotals(sample,now)
 assert.deepEqual([t.connections,t.measured,t.seconds,t.week,t.month],[42,4,7501,2,3])
 assert.equal(t.first,sample[0].firstConnected)
 assert.equal(t.years.get(2014),1)
 assert.equal(t.years.get(2026),1)
 assert.equal(t.years.size,2)
})
test('rankings skip missing values and preserve Client List order',()=>{
 const names=key=>context.leaders(sample,key).map(c=>c.nickname).join('')
 assert.equal(names('connections'),'BAC')
 assert.equal(names('firstConnected'),'AC')
 assert.equal(names('seconds'),'CA')
 assert.equal(sample[0].nickname,'A')
})
test('empty data and top five cutoff',()=>{
 assert.equal(context.communityTotals([],now).first,null)
 assert.equal(context.leaders(Array(7).fill(sample[0]),'connections').length,5)
})

function viewer(){
 const nodes=new Map()
 const tag=(type,textContent)=>({textContent,children:[],append(...items){this.children.push(...items)},
  replaceChildren(node){this.children=node.children},addEventListener(){},querySelectorAll(){return []}})
 function $(id){
  if(!nodes.has(id))nodes.set(id,tag('div',''))
  return nodes.get(id)
 }
 const env=vm.createContext({
  $,document:{getElementById:$,createDocumentFragment:()=>tag(),createTextNode:t=>t,hidden:true},
  tag,ico:()=>tag(),rankColumns(){},performance:{now:()=>1000},clients:sample,
  clientSort:new Intl.Collator('en'),data:[{server:{uptime:90060},users:[]}],setInterval(){}
 })
 const read=file=>fs.readFileSync(__dirname+'/../dist/'+file,'utf8')
 vm.runInContext(read('info.js'),env)
 vm.runInContext(read('community.js'),env)
 vm.runInContext(read('timeline.js').split('function drawTimeline(')[0],env)
 const clients=read('clients.js')
 vm.runInContext(clients.slice(clients.indexOf('function lifetime('),clients.indexOf('function drawClients(')),env)
 return env
}
test('community summary, coverage and rankings all use Connected time',()=>{
 const env=viewer(),$=env.$
 $('communityWindow').open=true
 $('communitySort').value='seconds'
 $('communitySort').selectedOptions=[{textContent:'Connected time'}]
 env.drawYears=()=>{}
 env.drawCommunity()
 assert.equal($('communityTime').textContent,'0 days, 2 hours, 5 mins')
 assert.equal($('communityMetric').textContent,'Connected time')
 assert.match($('communityNote').textContent,/^Connected time covers 4 of 42/)
 assert.equal($('communityLeaders').children[0].children[2].textContent,'0 days, 1 hour, 5 mins')
 env.clients=[]
 env.drawCommunity()
 assert.equal($('communityTime').textContent,'—')
 const html=fs.readFileSync(__dirname+'/../dist/index.html','utf8')
 assert.match(html,/<dt>Connected time<\/dt><dd id="communityTime"/)
 assert.match(html,/<option value="seconds">Connected time<\/option>/)
 assert.doesNotMatch(html,/recorded time/i)
})
test('client totals, live milliseconds, server uptime and history use one duration format',()=>{
 const env=viewer()
 const expected='1 day, 1 hour, 1 min'
 assert.equal(env.duration(90059000,1000),expected)
 assert.equal(env.duration(null,1000),'—')
 assert.equal(env.lifetime({seconds:90061,measured:1,connections:3}),'≥ '+expected)
 assert.equal(env.lifetime({seconds:null}),'Unavailable')
 env.serverClock()
 assert.equal(env.$('sUptime').textContent,expected)
 assert.equal(env.historyValue(90061,2),expected)
 assert.equal(env.historyValue(39,2),'0 days, 0 hours, <1 min')
 assert.equal(env.graphScale(39,2).label(1),'1 min')
 assert.equal(env.graphScale(14400,2).label(1),'1 hour')
 assert.equal(env.graphScale(345600,2).label(1),'1 day')
})

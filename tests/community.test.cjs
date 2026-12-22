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
 assert.equal(context.recordedTime(null),'—')
 assert.equal(context.recordedTime(3900),'1h 5m')
})
test('empty data and top five cutoff',()=>{
 assert.equal(context.communityTotals([],now).first,null)
 assert.equal(context.leaders(Array(7).fill(sample[0]),'connections').length,5)
})

const test=require('node:test')
const assert=require('node:assert/strict')
const vm=require('node:vm')
const fs=require('node:fs')
const source=fs.readFileSync(__dirname+'/../dist/clients.js','utf8')
function setup(saved,blocked=false,sizes=[220,160,200,210,160]){
 const store=new Map([['lounge.clientColumns.v1',saved]])
 const headers=sizes.map((n,i)=>({
  style:{},dataset:{},button:{textContent:'Label '+i,replaceChildren(el){this.label=el},querySelector(){return this.label}},
  append(handle){this.handle=handle},
  querySelector(sel){return sel==='button'?this.button:this.button.label},
  getBoundingClientRect(){return {width:parseFloat(this.style.width)||n}}
 }))
 const table={style:{},tHead:{rows:[{cells:headers}]},tBodies:[{rows:[]}]}
 const reset={}
 const env=vm.createContext({
  clientWindow:{querySelector:()=>table},$:()=>reset,
  tag:(name,textContent)=>({textContent,classList:{add(){},remove(){}},setPointerCapture(){},setAttribute(k,v){this[k]=v}}),
  ResizeObserver:class {observe(){}},
  document:{createRange:()=>({selectNodeContents(){},getBoundingClientRect(){return {width:64}}})},
  localStorage:{
   getItem(k){if(blocked)throw Error();return store.get(k)},
   setItem(k,v){if(blocked)throw Error();store.set(k,v)},removeItem(k){store.delete(k)}
  }
 })
 vm.runInContext(source.slice(source.indexOf('function setupColumns('),source.indexOf('setupColumns(clientWindow')),env)
 const sync=env.setupColumns(table,reset,'clientColumns')
 return {table,headers,reset,sync,storage:()=>store.get('lounge.clientColumns.v1')??null}
}
function drag(handle,dx){
 handle.onpointerdown({isPrimary:true,button:0,clientX:40,pointerId:7,preventDefault(){}})
 handle.onpointermove({clientX:40+dx,pointerId:7})
 handle.onlostpointercapture()
}
test('drag changes only the intended column and persists through reopening',()=>{
 const a=setup()
 drag(a.headers[0].handle,60)
 drag(a.headers[4].handle,-40)
 assert.equal(a.table.style.width,'970px')
 const b=setup(a.storage())
 assert.deepEqual(b.headers.map(h=>h.style.width),['280px','160px','200px','210px','120px'])
 b.reset.onclick()
 assert.equal(b.storage(),null)
 assert.equal(b.table.style.width,'')
 assert.ok(b.headers.every(h=>h.style.width===''))
})
test('limits, keyboard and auto-fit work with unavailable storage',()=>{
 const {headers}=setup(null,true)
 const h=headers[1].handle
 drag(h,-2000)
 assert.equal(h['aria-valuenow'],58)
 h.onkeydown({key:'ArrowRight',preventDefault(){}})
 assert.equal(h['aria-valuenow'],68)
 drag(h,2000)
 assert.equal(h['aria-valuenow'],1200)
 h.ondblclick()
 assert.equal(h['aria-valuenow'],100)
})
test('invalid saved widths leave the default layout intact',()=>{
 for(const s of ['invalid','[2]','[220,160,200,210,-1]','[220,160,200,210,"160"]'])
  assert.equal(setup(s).table.style.width,'')
})
test('Channels and Shared time keep distinct column widths, labels and reset settings',()=>{
 const {headers,table,sync,reset}=setup(null,false,[280,65,106])
 const [name,visits,time]=headers
 sync('channelColumns')
 drag(name.handle,-80)
 drag(visits.handle,10)
 assert.equal(table.style.width,'381px')
 visits.hidden=true
 name.button.label.textContent='Nickname ▲'
 sync('peerColumns')
 assert.equal(name.handle['aria-label'],'Resize Nickname')
 assert.equal(table.style.width,'')
 drag(time.handle,60)
 assert.equal(table.style.width,'446px')
 sync('peerColumns')
 assert.equal(table.style.width,'446px')
 visits.hidden=false
 sync('channelColumns')
 assert.deepEqual(headers.map(h=>h.style.width),['200px','75px','106px'])
 reset.onclick()
 visits.hidden=true
 sync('peerColumns')
 assert.equal(time.style.width,'166px')
 assert.equal(table.style.width,'446px')
})
test('auto-fit works for two-column data and ignores a spanning empty-state row',()=>{
 const {headers,table,sync}=setup(null,false,[280,65,106])
 headers[1].hidden=true
 sync('peerColumns')
 table.tBodies[0].rows=[{cells:[{colSpan:3}]},{cells:[{}, {lastChild:{},querySelector:()=>null}]}]
 headers[2].handle.ondblclick()
 assert.equal(headers[2].style.width,'100px')
})
test('Connected time shows elapsed days, hours and whole minutes',()=>{
 const info=fs.readFileSync(__dirname+'/../dist/info.js','utf8')
 const fmt=vm.runInNewContext(info.slice(info.indexOf('function connectedTime('),info.indexOf('function profileTable('))+'\nconnectedTime')
 assert.equal(fmt(null),'Unavailable')
 assert.equal(fmt(0),'0 days, 0 hours, 0 mins')
 assert.equal(fmt(45),'0 days, 0 hours, <1 min')
 assert.equal(fmt(90061),'1 day, 1 hour, 1 min')
 assert.equal(fmt(38*86400+4*3600+10*60+56),'38 days, 4 hours, 10 mins')
})

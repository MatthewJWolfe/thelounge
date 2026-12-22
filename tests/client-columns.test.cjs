const test=require('node:test')
const assert=require('node:assert/strict')
const vm=require('node:vm')
const fs=require('node:fs')
const source=fs.readFileSync(__dirname+'/../dist/clients.js','utf8')
function setup(saved,blocked=false){
 const sizes=[220,160,200,210,160]
 const headers=sizes.map((n,i)=>({
  style:{},button:{textContent:'Label '+i,replaceChildren(){}},
  append(handle){this.handle=handle},
  querySelector(){return this.button},
  getBoundingClientRect(){return {width:parseFloat(this.style.width)||n}}
 }))
 const table={style:{},tHead:{rows:[{cells:headers}]},tBodies:[{rows:[]}]}
 const reset={}
 const env=vm.createContext({
  clientWindow:{querySelector:()=>table},$:()=>reset,
  tag:()=>({classList:{add(){},remove(){}},setPointerCapture(){},setAttribute(k,v){this[k]=v}}),
  ResizeObserver:class {observe(){}},
  document:{createRange:()=>({selectNodeContents(){},getBoundingClientRect(){return {width:64}}})},
  localStorage:{
   getItem(){if(blocked)throw Error();return saved},
   setItem(k,v){if(blocked)throw Error();saved=v},removeItem(){saved=null}
  }
 })
 vm.runInContext(source.slice(source.indexOf('function setupClientColumns()')),env)
 return {table,headers,reset,storage:()=>saved}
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
  assert.equal(setup(s).table.style.width,undefined)
})

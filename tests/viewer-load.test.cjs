const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const {createHash}=require('node:crypto')
const read=name=>fs.readFileSync(__dirname+'/../dist/'+name,'utf8')
const html=read('index.html')
test('the viewer requests the exact revision of every script and stylesheet',()=>{
 const assets=[...html.matchAll(/(?:src|href)="([^"?]+\.(?:js|css))(?:\?v=([^"]+))?"/g)]
 assert.equal(assets.length,7)
 for(const [,path,version] of assets)
  assert.equal(version,createHash('sha256').update(read(path)).digest('hex').slice(0,12),path)
})
function menu(scripts){
 const details={open:true},note={}
 let click,retry
 const button={closest:()=>details,addEventListener:(name,fn)=>{if(name==='click')click=fn}}
 const desktop={querySelectorAll:()=>[],querySelector:selector=>{
  assert.equal(selector,'[data-do="community"]')
  assert.ok(html.includes('data-do="community"'))
  return button
 }}
 const dialog={open:false,querySelector:()=>({replaceWith:node=>{retry=node}})}
 const elements={communityNote:note,channels:desktop,communityWindow:dialog}
 const context=vm.createContext({
  ...scripts,document:{getElementById:id=>elements[id],addEventListener(){},createElement:()=>({})},
  ResizeObserver:class {observe(){}},console:{error(){}}
 })
 vm.runInContext(read('windows.js'),context)
 context.showWindow=win=>{win.open=true}
 click()
 assert.equal(details.open,false)
 assert.equal(dialog.open,true)
 return {note,retry}
}
test('the menu opens and loads independently of the viewer action switch',()=>{
 const calls=[]
 menu({drawCommunity:()=>calls.push('draw'),loadClients:()=>calls.push('load')})
 assert.deepEqual(calls,['draw','load'])
})
test('a missing stats script still opens a window with a recovery action',()=>{
 let reload=false
 const {note,retry}=menu({location:{reload(){reload=true}}})
 assert.match(note.textContent,/could not load/)
 retry.onclick()
 assert.equal(reload,true)
})

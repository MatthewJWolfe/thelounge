const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const {createHash}=require('node:crypto')
const read=name=>fs.readFileSync(__dirname+'/../dist/'+name,'utf8')
const html=read('index.html')
test('the viewer requests the exact revision of every script and stylesheet',()=>{
 const assets=[...html.matchAll(/(?:src|href)="([^"?]+\.(?:js|css))(?:\?v=([^"]+))?"/g)]
 assert.equal(assets.length,10)
 for(const [,path,version] of assets)
  assert.equal(version,createHash('sha256').update(read(path)).digest('hex').slice(0,12),path)
})
function menu(scripts,fromServer=false){
 const details={open:true},note={}
 let retry
 const buttons=[details,null].map(parent=>({
  closest:()=>parent,addEventListener(name,fn){if(name==='click')this.click=fn}
 }))
 const desktop={querySelectorAll:selector=>selector==='[data-do="community"]'?buttons:[]}
 const dialog={open:false,querySelector:()=>({replaceWith:node=>{retry=node}})}
 const elements={communityNote:note,channels:desktop,communityWindow:dialog}
 const context=vm.createContext({
  ...scripts,document:{getElementById:id=>elements[id],addEventListener(){},createElement:()=>({})},
  ResizeObserver:class {observe(){}},console:{error(){}}
 })
 vm.runInContext(read('windows.js'),context)
 context.showWindow=win=>{win.open=true}
 const button=buttons[Number(fromServer)]
 button.click({currentTarget:button})
 assert.equal(details.open,fromServer)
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

test('server info opens the same community dialog without a menu ancestor',()=>{
 assert.match(html,/<dialog [^>]*id="serverWindow"(?:(?!<\/dialog>)[\s\S])*data-do="community"[^>]*aria-controls="communityWindow"/)
 const calls=[]
 menu({drawCommunity:()=>calls.push('draw'),loadClients:()=>calls.push('load')},true)
 assert.deepEqual(calls,['draw','load'])
})

test('feed divider resizes inside the viewer, preserves tree space and resets',()=>{
 let saved,observed
 const context=vm.createContext({
  document:{getElementById:id=>id==='channels'?{querySelectorAll:()=>[]}:null,addEventListener(){}},
  ResizeObserver:class{constructor(fn){observed=fn}observe(){}},
  localStorage:{getItem:()=>saved,setItem:(k,v)=>{saved=v},removeItem:()=>{saved=null}}
 })
 vm.runInContext(read('windows.js'),context)
 const grip={setPointerCapture(){},classList:{add(){},remove(){}},setAttribute(k,v){this[k]=v}}
 const log={offsetHeight:90,scrollHeight:700,addEventListener(){},
            style:{setProperty(k,v){log.offsetHeight=parseInt(v)},removeProperty(){log.offsetHeight=90}}}
 const rooms={get offsetHeight(){return 500-log.offsetHeight}}
 context.setupActivityDivider(grip,log,rooms)
 grip.onpointerdown({isPrimary:true,button:0,pointerId:1,clientY:200,preventDefault(){}})
 grip.onpointermove({clientY:130,pointerId:1})
 assert.equal(log.offsetHeight,160)
 grip.onlostpointercapture()
 assert.equal(saved,'160')
 grip.onkeydown({key:'ArrowDown',preventDefault(){}})
 assert.equal(log.offsetHeight,144)
 grip.onpointerdown({isPrimary:true,button:0,pointerId:2,clientY:400,preventDefault(){}})
 grip.onpointermove({clientY:-300,pointerId:2})
 grip.onlostpointercapture()
 observed()
 assert.equal(rooms.offsetHeight,68)
 assert.equal(grip['aria-valuenow'],432)
 assert.equal(log.scrollTop,700)
 grip.ondblclick()
 assert.equal(saved,null)
 assert.equal(log.offsetHeight,90)
})

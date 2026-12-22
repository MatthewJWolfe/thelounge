const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')

test('activity lines use server time, literal text and only the current stream',()=>{
 const elements={},sources=[]
 function element(){
  return {children:[],append(...items){this.children.push(...items)},addEventListener(){}}
 }
 class EventSource{
  constructor(){sources.push(this)}
  addEventListener(name,cb){this[name]=cb}
  close(){}
 }
 const context=vm.createContext({
  EventSource,location:{hostname:'thelounge.to'},setInterval(){},setTimeout(){},clearTimeout(){},
  window:{EventSource,addEventListener(){}},document:{
   getElementById:id=>elements[id]??=element(),addEventListener(){},
   createElement:element,createTextNode:text=>({text})
  }
 })
 vm.runInContext(fs.readFileSync(__dirname+'/../dist/site.js','utf8'),context)
 context.startLive()
 const input={data:JSON.stringify([[0,'“<test>” connected to “Main”.'],[1,'“<test>” muted.']])}
 sources[0].activity(input)
 context.startLive()
 sources[0].activity(input)
 const log=elements.log.children
 assert.equal(log.length,2)
 assert.equal(log[0].children[0].textContent,'<7:00:00 PM>')
 assert.equal(log[0].children[1].text,'“<test>” connected to “Main”.')
 assert.equal(log[1].children[1].text,'“<test>” muted.')
})

const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')

test('activity lines use server time, literal text and only the current stream',()=>{
 const elements={},sources=[]
 function element(){
  return {
   children:[],get childElementCount(){return this.children.length},
   getElementsByClassName(name){return this.children.filter(child=>child.className===name)},
   replaceChildren(){this.children=[]},
   append(...items){
    for(const item of items)item.remove=()=>this.children.splice(this.children.indexOf(item),1)
    this.children.push(...items)
   },addEventListener(){}
  }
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
 assert.equal(log[0].children[0].textContent,'<Dec 31, 1969 · 7:00:00 PM>')
 assert.equal(log[0].children[1].text,'“<test>” connected to “Main”.')
 assert.equal(log[1].children[1].text,'“<test>” muted.')
 const recent={data:JSON.stringify(Array.from({length:40},(_,n)=>[n,'activity '+n]))}
 sources[1].recent(recent)
 sources[1].recent(recent)
 assert.equal(elements.log.childElementCount,40)
 assert.equal(elements.log.children[0].children[1].text,'activity 0')
 sources[1].activity(input)
 assert.equal(elements.log.childElementCount,40)
 assert.equal(elements.log.children[0].children[1].text,'activity 2')
 assert.equal(elements.log.children[39].children[1].text,'“<test>” muted.')
 context.eventLine('Refreshing')
 assert.equal(elements.log.getElementsByClassName('serverEvent').length,40)
})

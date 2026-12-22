const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const {execFileSync}=require('node:child_process')
const read=file=>fs.readFileSync(__dirname+'/../dist/'+file,'utf8')

function openGuide(){
 const fields=new Map(),copied=[],prompts=[],menu={open:true}
 function tag(name,textContent){
  return {name,textContent,dataset:{},children:[],
   get childElementCount(){return this.children.length},
   append(...items){this.children.push(...items)},
   replaceChildren(fragment){this.children=fragment.children},
   querySelectorAll(){return this.children.filter(c=>c.dataset.command)},
   querySelector:selector=>get(name+' '+selector),
   closest:()=>menu,cloneNode:()=>tag('svg'),focus(){},setAttribute(){}
  }
 }
 function get(id){
  if(!fields.has(id))fields.set(id,tag(id))
  return fields.get(id)
 }
 const env=vm.createContext({
  document:{querySelector:get,createDocumentFragment:()=>tag('fragment')},
  navigator:{clipboard:{async writeText(example){copied.push(example)}}},
  window:{prompt:(...args)=>prompts.push(args)},setTimeout(){},clearTimeout(){},
  $:get,tag,Option:class{},showWindow(win){win.open=true},matchMedia:()=>({matches:false}),
  setupColumns(){}
 })
 vm.runInContext(read('commands.js'),env)
 const button=get('[data-do="commands"]')
 button.onclick({currentTarget:button})
 return {get,menu,copied,prompts,env,rows:()=>get('commandRows').querySelectorAll()}
}

test('Tools opens a private, local reference with examples for every shipped command',()=>{
 const html=read('index.html')
 assert.match(html,/<summary>Tools<\/summary>(?:(?!<\/details>)[\s\S])*aria-controls="commandWindow">Bot Commands<\/button>/)
 assert.match(html,/<dialog class="window popup" id="commandWindow"/)
 const {get,menu,rows}=openGuide()
 assert.equal(menu.open,false)
 assert.equal(get('commandWindow').open,true)
 const names=JSON.parse(execFileSync('python3',['-B','-c',
  "import json,bot_commands; print(json.dumps(sorted('!'+k for k in bot_commands.HELP)))"
 ],{cwd:__dirname+'/../server',encoding:'utf8'}))
 assert.deepEqual(rows().map(r=>r.dataset.command).sort(),names)
 for(const row of rows()){
  const [name,description,usage]=row.children
  assert.equal(name.textContent,row.dataset.command)
  assert.ok(description.textContent.length>10)
  assert.ok(usage.children.length>0)
  for(const button of usage.children){
   assert.equal(button.children[0].textContent.split(' ')[0],name.textContent)
  }
 }
})

test('search combines with category, clears empty state and copies only the chosen example',async()=>{
 const {get,rows,copied,prompts,env}=openGuide()
 const filter=get('commandFilter'),category=get('commandCategory')
 filter.value='  PRIVATE MESSAGE  '
 filter.oninput()
 assert.deepEqual(rows().map(r=>r.dataset.command),['!tell'])
 category.value='Server'
 category.onchange()
 assert.equal(get('commandEmpty').hidden,false)
 get('commandEmpty button').onclick()
 assert.equal(get('commandEmpty').hidden,true)
 filter.value='!TELL'
 filter.oninput()
 const [message,cancel]=rows()[0].children[2].children
 assert.deepEqual(copied,[])
 await message.onclick()
 assert.deepEqual(copied,['!tell "Player One" Hello'])
 assert.match(get('commandCount').textContent,/^Copied /)
 env.navigator.clipboard=null
 await cancel.onclick()
 assert.deepEqual(prompts,[['Copy this command','!tell cancel']])
})

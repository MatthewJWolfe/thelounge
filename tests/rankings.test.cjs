const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const {execFileSync}=require('node:child_process')
const read=file=>fs.readFileSync(__dirname+'/../dist/'+file,'utf8')

// Exercise the viewer against real exporter output, entirely in a temporary directory.
const results=JSON.parse(execFileSync('python3',['-B','-c',`
from test_rankings import PublicRankings
from rankings import export
case=PublicRankings()
try:
    case.setUp()
    case.init()
    case.record(1, 'cs2', 'A', '13-9', played=1735693200)
    case.record(2, 'Rocket League', 'draw', '2-2')
    case.record(3, 'CS2', 'B', played=1735696800)
    case.db.commit()
    export(case.source,case.target)
    print(case.target.read_text())
finally:
    case.doCleanups()
`],{cwd:__dirname+'/../server',encoding:'utf8'}))

function viewer(data){
 const nodes=new Map(),menu={open:true},columns=[],requests=[]
 function tag(name,textContent=''){
  return {name,textContent,children:[],dataset:{},attrs:{},value:'',
   append(...items){this.children.push(...items)},
   replaceChildren(...items){this.children=items[0]?.name==='fragment'?items[0].children:items},
   querySelector(selector){
    if(selector==='[aria-pressed="true"]'){
     return this.children.map(r=>r.children[0].children[0]).find(b=>b.attrs['aria-pressed']==='true')
    }
    return get(name+' '+selector)
   },
   setAttribute(k,v){this.attrs[k]=v},
   addEventListener(k,fn){this[k]=fn},
   closest:()=>menu,
   click(){return this.onclick({currentTarget:this})}
  }
 }
 function get(id){
  if(!nodes.has(id))nodes.set(id,tag(id))
  return nodes.get(id)
 }
 const document={hidden:false,querySelector:get,createDocumentFragment:()=>tag('fragment'),
  addEventListener(k,fn){this[k]=fn}}
 const state={data}
 const env=vm.createContext({document,tag,$:get,showWindow:w=>{w.open=true},AbortController,
  setupColumns:(table,reset,key)=>columns.push(key),
  setTimeout(){},clearTimeout(){},setInterval(fn,ms){state.tick=fn;state.interval=ms},clearInterval(){state.tick=null},
  Option:class{constructor(text,value){this.text=text;this.value=value}},
  async fetch(url,opts){
   requests.push([url,opts.cache])
   return {ok:!!state.data,text:async()=>JSON.stringify(state.data)}
  }
 })
 vm.runInContext(read('rankings.js'),env)
 return {get,menu,columns,requests,state,document,open:()=>get('[data-do="rankings"]').click(),
  rows:id=>get(id).children,first:id=>get(id).children[0].children.map(cell=>cell.textContent)}
}

test('View opens a game-specific ladder with tied ranks and the full win record',async()=>{
 assert.match(read('index.html'),/<summary>View<\/summary>(?:(?!<\/details>)[\s\S])*aria-controls="rankingsWindow">Rankings<\/button>/)
 const {get,rows,open,first,menu,columns,requests}=viewer(results)
 assert.equal(requests.length,0)
 await open()
 assert.equal(menu.open,false)
 assert.equal(get('rankingsWindow').open,true)
 assert.deepEqual(columns,['ladderColumns','matchColumns'])
 assert.deepEqual(requests,[['rankings/index.json','no-cache']])
 assert.equal(get('rankingGame').value,'cs2')
 assert.equal(get('ladderGrid').hidden,false)
 assert.deepEqual(rows('ladderRows').map(r=>r.children[0].textContent),['1','1','3','3'])
 assert.deepEqual(first('ladderRows'),['1','B 0','1001','2','1','1','0','50%'])
 assert.equal(get('matchesGrid').hidden,true)
 assert.equal(get('rankingStatus').textContent,'4 players  ·  2 confirmed matches')
})

test('selecting a match shows the original captains, score and Elo changes in Toronto time',async()=>{
 const {get,rows,open,first,state}=viewer(results)
 await open()
 get('matchesTab').click()
 assert.equal(get('matchesGrid').hidden,false)
 assert.equal(get('resetMatches').hidden,false)
 assert.match(first('matchesRows')[1],/Dec.*31.*2024.*21:00/)
 assert.deepEqual(first('matchesRows').slice(2),['A 0','B 0','—','Team B won'])
 rows('matchesRows')[1].onclick()
 assert.match(get('matchLabel').textContent,/#1.*Team A won.*13-9/)
 const [a,b]=rows('matchTeams')
 assert.equal(a.children[1].children[0].children[0].textContent,' (Captain)')
 assert.equal(a.children[2].children[1].textContent,'1000 → 1016 (+16)')
 assert.equal(b.children[1].children[1].textContent,'1000 → 984 (-16)')
 state.data={games:results.games.slice().reverse()}
 await state.tick()
 assert.match(get('matchLabel').textContent,/#1 /)
 get('rankingGame').value='rocket league'
 get('rankingGame').onchange()
 assert.deepEqual(first('ladderRows').slice(2),['1000','1','0','0','1','0%'])
 assert.equal(rows('matchesRows').length,1)
 assert.match(get('matchLabel').textContent,/#2.*Draw.*2-2/)
 get('ladderTab').click()
 assert.equal(get('matchDetails').hidden,true)
})

test('empty, failed, recovered and stale snapshots stay distinct and refresh only while visible',async()=>{
 const {get,open,state,document,requests,first}=viewer({games:[]})
 await open()
 assert.equal(get('rankingsEmpty').hidden,false)
 assert.equal(get('rankingGame').disabled,true)
 assert.equal(get('rankingGuide').hidden,false)
 assert.equal(state.interval,15000)
 state.data=null
 await get('rankingRefresh').click()
 assert.equal(get('rankingGuide').hidden,true)
 assert.match(get('rankingStatus').textContent,/Unable/)
 state.data=JSON.parse(JSON.stringify(results))
 state.data.games[0].leaders[0].nickname='<b>test</b>'
 await state.tick()
 assert.equal(get('rankingsEmpty').hidden,true)
 assert.equal(first('ladderRows')[1],'<b>test</b>')
 state.data=null
 await state.tick()
 assert.match(get('rankingStatus').textContent,/Showing saved/)
 assert.equal(first('ladderRows')[1],'<b>test</b>')
 document.hidden=true
 await state.tick()
 assert.equal(requests.length,4)
 get('rankingsWindow').open=false
 get('rankingsWindow').close()
 assert.equal(state.tick,null)
 document.hidden=false
 await document.visibilitychange()
 assert.equal(requests.length,4)
})

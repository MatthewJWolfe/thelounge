const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const {execFileSync}=require('node:child_process')
const read=file=>fs.readFileSync(__dirname+'/../dist/'+file,'utf8')

// Exercise the viewer against real exporter output, entirely in a temporary directory.
const {results,clients}=JSON.parse(execFileSync('python3',['-B','-c',`
from test_rankings import PublicRankings
from rankings import export
import json,player_rankings
case=PublicRankings()
try:
    case.setUp()
    case.init()
    case.record(1, 'cs2', 'A', '13-9', played=1735693200)
    case.record(2, 'Rocket League', 'draw', '2-2')
    case.record(3, 'CS2', 'B', played=1735696800)
    case.db.commit()
    export(case.source,case.target)
    player_rankings.SOURCE=case.source
    clients={'one':{},'two':{},'new':{}}
    player_rankings.attach(clients,[('PRIVATE-A-0',{'profile':'one'}),('PRIVATE-B-0',{'profile':'two'}),
                                    ('PRIVATE-unranked',{'profile':'new'})])
    print(json.dumps(dict(results=json.loads(case.target.read_text()),clients=clients)))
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
   closest:()=>menu,focus(){},scrollIntoView(){},querySelectorAll(){return []},
   click(){return this.onclick({currentTarget:this})}
  }
 }
 function get(id){
  if(!nodes.has(id))nodes.set(id,tag(id))
  return nodes.get(id)
 }
 const document={hidden:false,getElementById:get,querySelector:get,createDocumentFragment:()=>tag('fragment'),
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
 return {env,get,menu,columns,requests,state,document,open:()=>get('[data-do="rankings"]').click(),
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

function client(stats=clients.one){
 const ui=viewer(results)
 const {env,get,state}=ui
 env.drawTimeline=()=>{}
 env.drawEloChart=(root,matches,id,pick)=>{
  const chart={matches,id,pick,select(n){this.id=n},destroy(){this.closed=true}}
  state.chart=chart
  return chart
 }
 vm.runInContext(read('info.js'),env)
 vm.runInContext(read('player.js'),env)
 env.v={entry:{nickname:'Same'},ref:'session1',stats,tab:'history',chart:{}}
 vm.runInContext('profileView=v',env)
 ui.start=async()=>{
  get('playerTab').click()
  await new Promise(resolve=>setImmediate(resolve))
 }
 return ui
}

test('Client Stats matches the correct roster slot through renamed and identical nicknames',async()=>{
 assert.match(read('index.html'),/id="playerTab"[^>]+aria-controls="playerPanel">Rankings/)
 const {get,state,rows,first,columns,start,env}=client()
 const duplicate=JSON.parse(JSON.stringify(results))
 for(const g of duplicate.games)for(const m of g.matches){
  for(const team of m.teams)for(const player of team)player.nickname=m.id===1?'Old':'Same'
 }
 state.data=duplicate
 await start()
 assert.equal(columns.at(-1),'playerMatchColumns')
 assert.equal(get('playerPanel').hidden,false)
 assert.equal(get('profileHistory').hidden,true)
 assert.equal(get('playerRating').textContent,'999')
 assert.equal(get('playerPeak').textContent,'1,016')
 assert.equal(get('playerRank').textContent,'#3')
 assert.equal(get('playerRecord').textContent,'1 / 1 / 0')
 assert.deepEqual(first('playerRows').slice(2),['A','—','Loss','999','-17'])
 assert.match(first('playerRows')[1],/Dec.*31.*2024.*21:00/)
 const chart=state.chart
 assert.deepEqual(Array.from(chart.matches,m=>m.id),[1,3])
 assert.equal(chart.id,3)
 chart.pick(1)
 assert.match(get('playerPick').textContent,/#1.*1000 → 1016.*Captain/)
 get('playerOpen').click()
 assert.equal(get('rankingsWindow').open,true)
 assert.equal(get('matchesGrid').hidden,false)
 assert.match(get('matchLabel').textContent,/#1.*13-9/)
 rows('playerRows')[0].onclick()
 assert.equal(chart.id,3)
 get('playerGame').value='rocket league'
 get('playerGame').onchange()
 assert.equal(chart.closed,true)
 assert.equal(get('playerRating').textContent,'1,000')
 assert.deepEqual(first('playerRows').slice(2),['A','2-2','Draw','1000','0'])
 env.profileTable()
 assert.equal(state.chart.id,2)
 get('historyTab').click()
 assert.equal(state.chart.closed,true)
 assert.equal(get('profileHistory').hidden,false)
 assert.equal(get('playerPanel').hidden,true)
 assert.equal(rows('playerRows').length,0)
})

test('the other team gets its own wins and Elo, and unranked profiles never inherit rows',async()=>{
 const {get,env,rows,start}=client(clients.two)
 await start()
 assert.equal(get('playerRating').textContent,'1,001')
 assert.equal(get('playerRank').textContent,'#1')
 assert.equal(rows('playerRows')[0].children[4].textContent,'Win')
 env.v.stats=clients.new
 await env.showPlayerRankings(env.v)
 assert.equal(rows('playerRows').length,0)
 assert.equal(get('playerRank').textContent,'Unranked')
 assert.equal(get('playerGraph').hidden,true)
 assert.equal(get('playerOpen').disabled,true)
})

test('an empty ladder, a busy database and unsynchronized snapshots are distinct',async()=>{
 const {get,env,requests,rows,start}=client({ranked:[],rankedCount:0,archiveOnly:true})
 await start()
 env.paintProfile(env.v.stats)
 assert.equal(get('playerTab').attrs['aria-pressed'],'true')
 assert.equal(get('playerMessage').textContent,'No confirmed matches yet')
 assert.equal(requests.length,0)
 env.v.stats={ranked:null,rankedCount:null}
 await env.showPlayerRankings(env.v)
 assert.match(get('playerMessage').textContent,/unavailable/)
 env.v.stats={...clients.one,rankedCount:4}
 await env.showPlayerRankings(env.v)
 assert.match(get('playerMessage').textContent,/Updating/)
 assert.equal(rows('playerRows').length,0)
 env.v.stats=clients.one
 await env.showPlayerRankings(env.v)
 assert.equal(rows('playerRows').length,2)
})

test('leaving a client during a delayed rankings request discards its response',async()=>{
 const {env,rows,get}=client()
 let finish
 env.fetch=()=>new Promise(resolve=>{finish=resolve})
 get('playerTab').click()
 env.clearProfile()
 finish({ok:true,text:async()=>JSON.stringify(results)})
 await new Promise(resolve=>setImmediate(resolve))
 assert.equal(rows('playerRows').length,0)
 assert.equal(get('playerGraph').hidden,true)
})

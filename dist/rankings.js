// Public snapshot of confirmed games. Keep the current game and match on refresh.
async function readRankings(signal){
 const response=await fetch('rankings/index.json',{cache:'no-cache',credentials:'omit',signal})
 if(!response.ok)throw Error('Rankings unavailable')
 const raw=await response.text(),{games}=JSON.parse(raw)
 if(!Array.isArray(games)||!games.every(g=>g.game&&g.title&&g.matches?.length&&g.leaders?.length))
  throw Error('Invalid rankings')
 return {raw,games}
}
function setupRankings(){
 const dialog=$('rankingsWindow'),game=$('rankingGame'),refresh=$('rankingRefresh')
 const ladder=$('ladderGrid'),history=$('matchesGrid'),status=$('rankingStatus')
 const date=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Toronto',month:'short',
  day:'numeric',year:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
 let games=[],raw=null,historyOpen=false,selection=null,request,timer
 setupColumns(ladder.querySelector('table'),$('resetLadder'),'ladderColumns')
 setupColumns(history.querySelector('table'),$('resetMatches'),'matchColumns')

 function tabs(showHistory){
  historyOpen=showHistory
  $('ladderTab').setAttribute('aria-pressed',String(!showHistory))
  $('matchesTab').setAttribute('aria-pressed',String(showHistory))
  ladder.hidden=$('resetLadder').hidden=showHistory
  history.hidden=$('resetMatches').hidden=!showHistory
  $('matchDetails').hidden=!showHistory||!games.length
  $('rankingsEmpty').hidden=!!games.length
  if(!games.length){
   const grid=showHistory?history:ladder
   grid.append($('rankingsEmpty'))
  }
  if(!games.length&&status.dataset.stale){
   $('rankingHint').textContent='Use the refresh button to try again.'
   return
  }
  $('rankingHint').textContent=showHistory?
   (games.length?'Select a match to see both teams and their Elo changes.':'Scores list Team A first. Results are shown in Toronto time.'):
   'Elo starts at 1,000 per game. Equal ratings share a rank.'
 }
 function result(match){
  return match.result==='draw'?'Draw':'Team '+match.result+' won'
 }
 function showMatch(match,button){
  selection=match.id
  $('matchesRows').querySelector('[aria-pressed="true"]')?.setAttribute('aria-pressed','false')
  button.setAttribute('aria-pressed','true')
  $('matchLabel').textContent='Match #'+match.id+'  ·  '+result(match)+(match.score?'  ·  '+match.score:'')
  const teams=$('matchTeams')
  teams.replaceChildren()
  match.teams.forEach((players,i)=>{
   const side=i?'B':'A',box=tag('fieldset','')
   box.append(tag('legend','Team '+side+(match.result===side?' (Winner)':'')))
   players.forEach((p,j)=>{
    const row=tag('div',''),name=tag('span',p.nickname)
    name.dir='auto'
    if(!j)name.append(tag('small',' (Captain)'))
    const rating=tag('span',p.before+' → '+p.after+' ('+(p.change>0?'+':'')+p.change+')')
    rating.className=p.change>0?'gain':p.change<0?'loss':''
    row.append(name,rating)
    box.append(row)
   })
   teams.append(box)
  })
  $('matchDetails').scrollTop=0
 }
 function cells(row,values){
  for(const v of values){
   const cell=tag('td',String(v))
   cell.title=String(v)
   row.append(cell)
  }
 }
 function drawGame(){
  tabs(historyOpen)
  const current=games.find(item=>item.game===game.value)
  if(!current){
   $('ladderRows').replaceChildren()
   $('matchesRows').replaceChildren()
   $('matchTeams').replaceChildren()
   $('matchLabel').textContent=''
   selection=null
   status.textContent='0 confirmed matches'
   return
  }
  const {leaders,matches}=current
  const rows=document.createDocumentFragment()
  for(const p of leaders){
   const row=tag('tr',''),n=p.wins+p.losses+p.draws
   cells(row,[p.rank,p.nickname,p.rating,n,p.wins,p.losses,p.draws,
    n?Number((100*p.wins/n).toFixed(1))+'%':'—'])
   rows.append(row)
  }
  $('ladderRows').replaceChildren(rows)
  const list=document.createDocumentFragment()
  const selected=matches.find(m=>m.id===selection)||matches[0]
  let selectedButton
  for(const match of matches){
   const row=tag('tr',''),id=tag('td',''),button=tag('button','#'+match.id)
   button.setAttribute('aria-label','Match #'+match.id)
   button.setAttribute('aria-controls','matchDetails')
   button.setAttribute('aria-pressed','false')
   id.append(button)
   row.append(id)
   cells(row,[date.format(match.played*1000),match.teams[0][0].nickname,
    match.teams[1][0].nickname,match.score||'—',result(match)])
   row.onclick=()=>showMatch(match,button)
   list.append(row)
   if(match===selected)selectedButton=button
  }
  $('matchesRows').replaceChildren(list)
  showMatch(selected,selectedButton)
  if(!status.dataset.stale)status.textContent=leaders.length+' players  ·  '+matches.length+' confirmed match'+(matches.length===1?'':'es')
  return selectedButton
 }
 function message(failed){
  game.disabled=true
  game.replaceChildren(new Option(failed?'Unavailable':'No games yet',''))
  $('rankingsMessage').textContent=failed?'Rankings unavailable':'No confirmed matches yet'
  $('rankingsEmpty').querySelector('p').hidden=failed
  $('rankingGuide').hidden=failed
 }
 async function load(){
  if(request||!dialog.open||document.hidden)return
  const controller=request=new AbortController()
  const timeout=setTimeout(()=>controller.abort(),10000)
  refresh.disabled=true
  try{
   const next=await readRankings(controller.signal)
   if(request!==controller||raw===next.raw&&!status.dataset.stale)return
   displaySnapshot(next,game.value)
  }catch{
   if(request!==controller)return
   status.dataset.stale='true'
   if(!games.length){tabs(historyOpen);message(true)}
   status.textContent=games.length?'Refresh failed. Showing saved results.':'Unable to load rankings. Retrying…'
  }finally{
   clearTimeout(timeout)
   if(request===controller){request=null;refresh.disabled=false}
  }
 }
 game.onchange=()=>{
  selection=null
  ladder.scrollTop=history.scrollTop=ladder.scrollLeft=history.scrollLeft=0
  drawGame()
 }
 $('ladderTab').onclick=()=>tabs(false)
 $('matchesTab').onclick=()=>tabs(true)
 $('rankingGuide').onclick=()=>{
  document.querySelector('[data-do="commands"]').click()
  $('commandFilter').value=''
  $('commandCategory').value='Drafts'
  $('commandCategory').onchange()
 }
 refresh.onclick=load
 function displaySnapshot(next,preferred){
  games=next.games
  if(games.length){
   game.replaceChildren(...games.map(g=>new Option(g.title,g.game)))
   game.disabled=false
   game.value=games.some(g=>g.game===preferred)?preferred:games[0].game
  }else message(false)
  delete status.dataset.stale
  const selected=drawGame()
  raw=next.raw
  return selected
 }
 function open(){
  showWindow(dialog)
  clearInterval(timer)
  timer=setInterval(load,15000)
 }
 document.querySelector('[data-do="rankings"]').onclick=event=>{
  event.currentTarget.closest('details').open=false
  open()
  return load()
 }
 document.addEventListener('visibilitychange',load)
 dialog.addEventListener('close',()=>{
  clearInterval(timer)
  request?.abort()
  request=null
 })
 // Client Stats already has the exact public snapshot for this result.
 return (snapshot,key,id)=>{
  request?.abort()
  request=null
  refresh.disabled=false
  selection=id
  historyOpen=true
  open()
  const button=displaySnapshot(snapshot,key)
  history.scrollLeft=0
  button.scrollIntoView({block:'center',inline:'nearest'})
  button.focus({preventScroll:true})
  load()
 }
}
const openRankedMatch=setupRankings()

// Each slot is one confirmed match, team and roster position. Names can change
// and need not be unique, so never use a nickname to identify the player.
function playerGames(games,slots,total){
 const positions=new Map(slots.map(([id,team,index])=>[id,{team,index}]))
 if(positions.size!==slots.length||games.reduce((n,g)=>n+g.matches.length,0)!==total)return null
 const list=[]
 for(const {game,title,matches,leaders} of games){
  const history=[]
  let wins=0,losses=0,draws=0,peak=1000
  // The public snapshot is newest first, including the match ID tie-break.
  for(let i=matches.length-1;i>=0;i--){
   const m=matches[i],slot=positions.get(m.id)
   if(!slot)continue
   const p=m.teams[slot.team]?.[slot.index]
   if(!p||p.before+p.change!==p.after||p.before!==(history.at(-1)?.after??1000))return null
   const side=slot.team===0?'A':'B'
   const outcome=m.result==='draw'?'Draw':m.result===side?'Win':'Loss'
   if(outcome==='Win')wins++
   else if(outcome==='Loss')losses++
   else draws++
   peak=Math.max(peak,p.after)
   history.push({id:m.id,played:m.played,side,captain:slot.index===0,score:m.score,outcome,
    before:p.before,change:p.change,after:p.after})
   positions.delete(m.id)
  }
  const latest=history.at(-1)
  // The published ladder uses competition ranking, including ties.
  const rank=latest?leaders.find(p=>p.rating===latest.after)?.rank:null
  if(latest&&!rank)return null
  list.push({game,title,matches:history,rank,peak,wins,losses,draws,rating:latest?.after??1000})
 }
 if(positions.size)return null
 return list.sort((a,b)=>(b.matches.at(-1)?.played??-1)-(a.matches.at(-1)?.played??-1)||
  (b.matches.at(-1)?.id??0)-(a.matches.at(-1)?.id??0))
}

const playerDate=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Toronto',year:'numeric',
 month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
function clearPlayerPanel(){
 $('playerRows').replaceChildren()
 $('playerGraph').hidden=$('playerSummary').hidden=true
 $('playerNoRows').hidden=$('playerEmpty').hidden=false
 $('playerOpen').disabled=true
 $('playerPick').textContent=''
 $('profileSince').textContent=''
 $('profileHint').textContent=''
}
function playerMessage(title,explanation,placeholder){
 clearPlayerPanel()
 $('playerMessage').textContent=title
 $('playerExplanation').textContent=explanation
 if(placeholder){
  $('playerGame').disabled=true
  $('playerGame').replaceChildren(new Option(placeholder,''))
 }
}
function stopPlayerRankings(v){
 const p=v.player
 if(!p)return
 v.player=null
 p.request?.abort()
 p.chart?.destroy()
 clearTimeout(p.retry)
 clearPlayerPanel()
}
function playerSummary(g){
 const played=!!g?.matches.length
 $('playerSummary').hidden=false
 $('playerRatingLabel').textContent=played?'Current Elo':'Starting Elo'
 $('playerRating').textContent=(g?.rating??1000).toLocaleString('en-US')
 $('playerRank').textContent=played?'#'+g.rank:'Unranked'
 $('playerPeak').textContent=played?g.peak.toLocaleString('en-US'):'—'
 $('playerRecord').textContent=played?[g.wins,g.losses,g.draws].join(' / '):'0 / 0 / 0'
}
function displayPlayerGame(v){
 const p=v.player,g=p.list.find(g=>g.game===v.playerKey)
 p.chart?.destroy()
 p.chart=null
 clearPlayerPanel()
 if(!g){
  playerMessage('No confirmed matches yet',
   'The Elo graph and match history appear when one captain reports a result and the other confirms it.','No games yet')
  playerSummary(null)
  $('profileSince').textContent='Unranked'
  $('profileHint').textContent='Start a game in TeamSpeak with !draft followed by the game name.'
  return
 }
 const matches=g.matches,n=matches.length
 if(!n)playerMessage('No matches for this game','This player will be ranked after their first confirmed result.')
 playerSummary(g)
 $('profileSince').textContent=n+' confirmed match'+(n===1?'':'es')
 $('profileHint').textContent=n?'Select a point or match to inspect Elo. Scores list Team A first.':'Starting Elo is 1,000 for each game.'
 if(!n)return
 $('playerNoRows').hidden=$('playerEmpty').hidden=true
 $('playerGraph').hidden=$('playerOpen').disabled=false
 const frag=document.createDocumentFragment(),buttons=new Map()
 const grid=$('playerGrid')
 function select(id,scroll){
  buttons.get(v.playerMatch)?.setAttribute('aria-pressed','false')
  const button=buttons.get(id),m=matches.find(m=>m.id===id)
  v.playerMatch=id
  button.setAttribute('aria-pressed','true')
  p.chart?.select(id)
  $('playerPick').textContent='#'+id+'  ·  '+m.before+' → '+m.after+(m.captain?'  ·  Captain':'')
  if(scroll){
   const row=button.closest('tr')
   grid.scrollTop=row.offsetTop-(grid.clientHeight-row.offsetHeight)/2
  }
 }
 for(let i=n-1;i>=0;i--){
  const m=matches[i],row=tag('tr',''),cell=tag('td',''),button=tag('button','#'+m.id)
  button.setAttribute('aria-label','Select match #'+m.id)
  button.setAttribute('aria-pressed','false')
  buttons.set(m.id,button)
  cell.append(button)
  row.append(cell)
  for(const text of [playerDate.format(m.played*1000),m.side,m.score||'—',m.outcome,
   String(m.after),(m.change>0?'+':'')+m.change]){
   const td=tag('td',text)
   td.title=text
   row.append(td)
  }
  row.onclick=()=>select(m.id,false)
  frag.append(row)
 }
 $('playerRows').replaceChildren(frag)
 const chosen=buttons.has(v.playerMatch)?v.playerMatch:matches.at(-1).id
 select(chosen,false)
 p.chart=drawEloChart($('playerGraph'),matches,chosen,id=>select(id,true))
}
async function showPlayerRankings(v){
 const {ranked,rankedCount}=v.stats
 const signature=JSON.stringify([rankedCount,ranked])
 if(v.player?.signature===signature)return
 stopPlayerRankings(v)
 const p=v.player={signature}
 const refresh=$('playerRefresh')
 refresh.disabled=false
 if(!Array.isArray(ranked)||!Number.isInteger(rankedCount)){
  playerMessage('Rankings unavailable','Use Refresh to retry.','Unavailable')
  return
 }
 if(!rankedCount&&!ranked.length){
  p.list=[]
  displayPlayerGame(v)
  return
 }
 const controller=p.request=new AbortController()
 const timer=setTimeout(()=>controller.abort(),10000)
 refresh.disabled=true
 playerMessage('Loading rankings…','','Loading games…')
 try{
  const snapshot=await readRankings(controller.signal)
  if(v.player!==p)return
  const list=playerGames(snapshot.games,ranked,rankedCount)
  if(!list){
   playerMessage('Updating rankings…','Waiting for the latest confirmed results.','Updating…')
   return
  }
  p.snapshot=snapshot
  p.list=list
  const select=$('playerGame')
  select.replaceChildren(...list.map(g=>new Option(g.title,g.game)))
  select.disabled=false
  if(!list.some(g=>g.game===v.playerKey))v.playerKey=list[0].game
  select.value=v.playerKey
  displayPlayerGame(v)
 }catch{
  if(v.player===p)playerMessage('Rankings unavailable','Use Refresh to retry.','Unavailable')
 }finally{
  clearTimeout(timer)
  if(v.player===p){
   p.request=null
   refresh.disabled=false
   if(!p.list)p.retry=setTimeout(()=>{
    if(v.player!==p)return
    p.signature=null
    if(!document.hidden)refreshPlayer()
   },10000)
  }
 }
}
async function refreshPlayer(){
 const v=profileView
 if(!v?.player)return
 const previous=v.player
 $('playerRefresh').disabled=true
 await refreshProfile()
 if(v.player===previous){
  previous.signature=null
  await showPlayerRankings(v)
 }
}
$('playerRefresh').onclick=refreshPlayer
$('playerGame').onchange=()=>{
 const v=profileView
 v.playerKey=$('playerGame').value
 v.playerMatch=null
 $('playerGrid').scrollTop=$('playerGrid').scrollLeft=0
 displayPlayerGame(v)
}
$('playerOpen').onclick=()=>{
 const v=profileView
 if(v?.player?.snapshot&&v.playerMatch)openRankedMatch(v.player.snapshot,v.playerKey,v.playerMatch)
}
setupColumns($('playerGrid').querySelector('table'),$('resetPlayerColumns'),'playerMatchColumns')

// A local reference only. Examples are copied verbatim, never submitted to chat.
const botGuide = [
 ['Games', 'Server chat includes all available players. Channel chat and private draws use your room.', [
  ['!pick', 'Choose a random player. On your draft turn, add an exact nickname or player number to select a teammate.', '!pick', '!pick Bob B', '!pick #3'],
  ['!teams', 'Split players into balanced random teams. The default is two teams.', '!teams 2'],
  ['!captains', 'Pick two random captains. Add a game name to start a ranked draft with them.', '!captains', '!captains CS2'],
  ['!ready', 'Start or answer a 60-second ready check in the same chat. You can also message the bot to answer a server check.', '!ready'],
  ['!countdown', 'Count down to GO! Choose 1 to 60 seconds. The default is 5.', '!countdown 10']
 ]],
 ['Drafts', 'Captains use !pick in the original chat. For a server draft, they can also DM the bot. Replace 12 with your match ID.', [
  ['!draft', 'Start a ranked game with all available players in server or channel chat. Captains are random unless you specify two exact nicknames. Away players, !afk users and the AFK room sit out.', '!draft CS2', '!draft CS2 | Ada | Bob B'],
  ['!match', 'See the teams, remaining players and next captain. Picks follow A, B, B, A, repeating until the bot assigns the last player. Add a match ID for a past result and Elo changes.', '!match', '!match 12'],
  ['!result', 'As captain, report the winner (A or B), a draw or the score. Always put Team A’s score first. The other captain must confirm.', '!result A', '!result 13-9', '!result draw'],
  ['!confirm', 'As the other captain, approve the result to record the match and update Elo, or approve a cancellation without changing ratings.', '!confirm 12'],
  ['!dispute', 'As the other captain, reject a report so it can be corrected. Ratings stay unchanged.', '!dispute 12'],
  ['!cancel', 'Server Admins can end this chat’s match immediately, even with a pending score. The match ID is optional for admins. Otherwise, the organizer or a captain can cancel during picks, and both captains must agree after teams lock.', '!cancel', '!cancel 12']
 ]],
 ['Ratings', 'Replies are private. Each game starts at 1,000 Elo. Changes use team averages and a K-factor of 32.', [
  ['!elo', 'Check your rating, wins, losses and draws for a game.', '!elo CS2'],
  ['!leaderboard', 'See the top 10 players by Elo for a game.', '!leaderboard CS2'],
  ['!matches', 'Show the five most recent results for a game.', '!matches CS2'],
  ['!games', 'List recently played games to find the name of a ladder.', '!games']
 ]],
 ['Rolls', '', [
  ['!roll', 'Roll from 1 to the number you enter, including both ends. The default maximum is 100.', '!roll', '!roll 100', '!roll 6'],
  ['!rolloff', 'Roll 0–100 for each available player and rank the results. Use server chat for all rooms or channel chat for your room.', '!rolloff']
 ]],
 ['Stats', 'The bot replies privately. Use exact nicknames without quotes.', [
  ['!stats', 'See your connection count, recorded time and first connection, or look up another player. Older sessions may lack durations.', '!stats', '!stats Ada'],
  ['!seen', 'Check whether someone is online or see their last known activity in Toronto time.', '!seen Ada'],
  ['!duo', 'See how long you and another player shared voice channels since tracking began on this server.', '!duo Ada']
 ]],
 ['Server', '', [
  ['!ping', 'Check the average ping across the server.', '!ping'],
  ['!uptime', 'See how long the TeamSpeak server has been running.', '!uptime'],
  ['!server', 'Show the server address, location, voice occupancy, average ping and uptime.', '!server']
 ]],
 ['Personal', 'Use s, m, h or d for durations up to 30 days. Cancel clears all your pending requests of that type.', [
  ['!afk', 'Announce that you’re away and sit out games without moving channels.', '!afk'],
  ['!back', 'Rejoin games. Clear Away in TeamSpeak and leave the AFK channel if needed.', '!back'],
  ['!remind', 'Get a private reminder after a delay. If you’re offline, the bot waits up to seven days for you to return.', '!remind 10m stretch', '!remind cancel'],
  ['!timer', 'Set an alarm in this chat with an optional label. If you leave the room, the bot alerts you privately.', '!timer 5m pizza', '!timer cancel'],
  ['!tell', 'Send a private message to the player online with that nickname or the first person who connects with it. Anyone can use that name. Quote names with spaces.', '!tell "Player One" Hello', '!tell cancel']
 ]],
 ['Help', '', [
  ['!help', 'Get a private list of commands or instructions for one command.', '!help', '!help teams']
 ]]
]

function setupCommandGuide(){
 const dialog=$('commandWindow'),filter=$('commandFilter'),category=$('commandCategory')
 const grid=$('commandGrid'),rows=$('commandRows'),status=$('commandCount')
 const total=botGuide.reduce((n,[,,items])=>n+items.length,0)
 const copyIcon=document.querySelector('#copy svg')
 let restore
 for(const [group] of botGuide)category.append(new Option(group,group))

 function exampleButton(example){
  const button=tag('button','')
  button.title='Copy '+example
  button.setAttribute('aria-label',button.title)
  button.append(tag('code',example),copyIcon.cloneNode(true))
  button.onclick=async()=>{
   try{
    await navigator.clipboard.writeText(example)
    clearTimeout(restore)
    status.textContent='Copied '+example
    restore=setTimeout(showCount,2200)
   }catch{
    window.prompt('Copy this command',example)
   }
  }
  return button
 }
 function showCount(){
  const count=rows.querySelectorAll('tr[data-command]').length
  status.textContent=(count===total?total:count+' of '+total)+' commands'
 }
 function draw(){
  const query=filter.value.trim().toLowerCase()
  const fragment=document.createDocumentFragment()
  for(const [group,note,items] of botGuide){
   if(category.value && category.value!==group)continue
   const matches=items.filter(item=>[group,...item].join(' ').toLowerCase().includes(query))
   if(!matches.length)continue
   const heading=tag('tr',''),cell=tag('td','')
   cell.colSpan=3
   cell.append(tag('b',group))
   if(note)cell.append(tag('span',note))
   heading.append(cell)
   fragment.append(heading)
   for(const [name,description,...examples] of matches){
    const row=tag('tr',''),usage=tag('td','')
    row.dataset.command=name
    usage.append(...examples.map(exampleButton))
    row.append(tag('th',name),tag('td',description),usage)
    fragment.append(row)
   }
  }
  rows.replaceChildren(fragment)
  $('commandEmpty').hidden=!!rows.childElementCount
  grid.scrollTop=0
  clearTimeout(restore)
  showCount()
 }
 function reset(){
  category.value=filter.value=''
  grid.scrollLeft=0
  draw()
 }
 filter.oninput=category.onchange=draw
 $('commandEmpty').querySelector('button').onclick=()=>{reset();filter.focus()}
 document.querySelector('[data-do="commands"]').onclick=event=>{
  event.currentTarget.closest('details').open=false
  if(!dialog.open)reset()
  showWindow(dialog)
  if(matchMedia('(pointer:fine)').matches)filter.focus({preventScroll:true})
 }
 setupColumns(grid.querySelector('table'),$('resetCommandColumns'),'commandColumns')
}
setupCommandGuide()

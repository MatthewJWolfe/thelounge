// A local reference only. Examples are copied verbatim, never submitted to chat.
const botGuide = [
 ['Games', 'Server chat includes all available players. Channel chat and private draws use your room.', [
  ['!pick', 'Choose one player at random.', '!pick'],
  ['!teams', 'Split players into balanced random teams. The default is two teams.', '!teams 2'],
  ['!captains', 'Pick two different players as captains.', '!captains'],
  ['!ready', 'Start or answer a 60-second ready check in the same chat. You can also message the bot to answer a server check.', '!ready'],
  ['!countdown', 'Count down to GO! Choose 1 to 60 seconds. The default is 5.', '!countdown 10']
 ]],
 ['Rolls', '', [
  ['!roll', 'Roll from 0 to the number you enter, including both ends. The default maximum is 100.', '!roll 100'],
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
  ['!tell', 'Leave a private message for a known player. The bot delivers it when they’re online. Quote names with spaces.', '!tell "Player One" Hello', '!tell cancel']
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

"""Lounge game, presence and information commands, run outside feed callbacks."""
import math
import re
import sqlite3
import time

import bot_draft
from bot_jobs import Jobs, QUEUE, seconds
from bot_stats import Usage, duration, summary
from roll import display_name, outgoing, roll, unescape


SCOPE = ' Server chat includes available players across all channels. Channel chat stays local.'
SERVER_CHAT = bot_draft.SERVER

HELP = {
    **bot_draft.HELP,
    'pick': '!pick chooses a random player. On your draft turn use !pick Bob B or !pick #3.' + SCOPE,
    'teams': '!teams 2 splits available players into balanced random teams.' + SCOPE,
    'captains': '!captains picks two players. !captains CS2 starts a ranked draft with random captains.' + SCOPE,
    'ready': '!ready starts a 60s check. Reply in the same chat or DM !ready for a server check.' + SCOPE,
    'countdown': '!countdown 10 starts a countdown with a final 3, 2, 1, GO! Use 1–60 seconds.',
    'roll': '!roll gives a number from 1 to 100. Use !roll 6 to roll from 1 to 6, inclusive.',
    'rolloff': '!rolloff rolls 0–100 per player, highest first.' + SCOPE,
    'stats': '!stats or !stats nickname shows recorded connection totals.',
    'seen': '!seen nickname shows online status or the most recent known activity in Toronto time.',
    'duo': '!duo nickname shows your total recorded time together across channels.',
    'help': '!help command shows examples. DM a channel bot for private commands.',
    'ping': '!ping shows the current server average ping.',
    'uptime': '!uptime shows how long TeamSpeak has been running.',
    'server': '!server shows voice occupancy, address, location, ping and uptime.',
    'afk': '!afk opts you out of games in this session. You stay in your channel.',
    'back': '!back opts you back in. Also clear Away in your client if set.',
    'remind': '!remind 10m stretch sends you a private reminder. Use !remind cancel to clear yours.',
    'timer': '!timer 5m pizza sets a chat alarm. Use !timer cancel to clear yours.',
    'tell': '!tell "Player One" hello sends a private message to that nickname now or to the first person who connects with it. Anyone can use that name. DM the bot for privacy. !tell cancel clears your pending messages.',
}
INDEX = ('Games • !pick !teams !captains !ready !countdown\n'
         'Drafts • !draft !match !result !confirm !dispute !cancel\n'
         'Ratings • !elo !leaderboard !matches !games\n'
         'Rolls • !roll !rolloff\n'
         'Stats • !stats !seen !duo\n'
         'Server • !ping !uptime !server\n'
         'Personal • !afk !back !remind !timer !tell\n'
         'Try !help teams. DM the bot for privacy. Time units s/m/h/d.')
GAMES = {'pick', 'teams', 'captains', 'ready', 'rolloff'}


def shuffle(players, draw):
    for i in range(len(players)-1, 0, -1):
        j = roll(i, draw)
        players[i], players[j] = players[j], players[i]


class Lounge:
    commands = HELP

    def __init__(self, bot, draw, path=QUEUE, clock=time.time):
        self.bot, self.draw, self.clock = bot, draw, clock
        self.jobs = Jobs(path)
        self.drafts = bot_draft.Drafts(path.with_name('matches.sqlite3'))
        self.away = {}
        self.checks = {}
        self.countdowns = {}

    def handle(self, req):
        try:
            return self.answer(req)
        except Usage as err:
            return req.private(str(err))
        except (KeyError, ValueError, IndexError, sqlite3.Error, RuntimeError, OSError) as err:
            print('Command unavailable', req.command, type(err).__name__, flush=True)
            return req.private('Command unavailable. Try again shortly.')

    def answer(self, req):
        cmd, args = req.command, req.args
        if cmd == 'help':
            return req.private(HELP.get(args.lower().lstrip('!'), INDEX), multiline=True)
        if args and cmd in {'afk','back','rolloff','ready','ping','server','uptime'}:
            raise Usage(HELP[cmd])
        if cmd in {'ping','uptime','server'}:
            return req.reply(self.server(cmd))
        if cmd == 'countdown':
            return self.countdown(req)
        online = self.bot.online(groups=cmd == 'cancel')
        me = next((c for c in online if int(c['clid']) == req.sender and req.uid
                   and unescape(c['client_unique_identifier']) == req.uid), None)
        if not me or req.mode == 2 and int(me['cid']) != req.target:
            return None
        now = self.clock()
        if cmd in {'stats','seen','duo'}:
            return req.private(summary(cmd, args, me, online, now))
        if cmd in {'timer','tell','remind'}:
            return self.jobs.add(req, online, now)
        if cmd == 'afk':
            self.away[req.sender] = req.uid
            return req.reply(f'{req.name} is AFK. Use !back to rejoin games.')
        if cmd == 'back':
            self.away.pop(req.sender, None)
            extra = ' Clear Away in TeamSpeak to join games.' if me.get('client_away') == '1' else ''
            return req.reply(f'{req.name} is back.' + extra)
        if cmd in bot_draft.HELP or (args and cmd in {'pick','captains'}):
            players = None
            if cmd in ('draft','captains'):
                players = self.available(online, int(me['cid']), req.mode == 3)
            admin_cancel = cmd == 'cancel' and self.bot.is_server_admin(me)
            return self.drafts.handle(req, players, self.draw, now, admin_cancel=admin_cancel)
        if cmd in GAMES:
            return self.game(req, online, me, now)
        raise Usage(INDEX)

    def server(self, cmd):
        row = self.bot.primary.run('serverinfo')[0]
        if cmd == 'uptime':
            return 'TeamSpeak uptime • ' + duration(row['virtualserver_uptime'])
        ping = row.get('virtualserver_total_ping')
        avg = 'server average ping ' + (f'{float(ping):.1f} ms' if ping else 'unavailable')
        if cmd == 'ping':
            return 'Pong! ' + avg
        count = int(row['virtualserver_clientsonline']) - int(row['virtualserver_queryclientsonline'])
        return (f"The Lounge • thelounge.to • Toronto • {count}/{row['virtualserver_maxclients']} in voice"
                f" • {avg} • uptime {duration(row['virtualserver_uptime'])}")

    def available(self, online, room, server):
        players = {}
        for c in online:
            cid = int(c['cid'])
            if not server and cid != room:
                continue
            if self.bot.names.get(cid, '').casefold() == 'afk':
                continue
            uid = unescape(c['client_unique_identifier'])
            if uid and c.get('client_away') != '1' and self.away.get(int(c['clid'])) != uid:
                players.setdefault(uid, display_name(c['client_nickname']))
        return players

    def game(self, req, online, me, now):
        room = int(me['cid'])
        if self.bot.names.get(room, '').casefold() == 'afk':
            raise Usage('Join a voice channel outside AFK first.')
        # A private !ready may answer an existing server check, never start one.
        server = req.mode == 3 or (req.mode == 1 and req.command == 'ready')
        players = self.available(online, room, server)
        if req.uid not in players:
            raise Usage('Use !back and clear Away in your client to join games.')
        # Keep all players visible even when a full room uses long Unicode names.
        if sum(len(n.encode()) for n in players.values()) + 14 * len(players) > 940:
            for uid, name in players.items():
                if len(name.encode()) > 15:
                    players[uid] = name.encode()[:15].decode('utf8', 'ignore') + '…'
        cmd = req.command
        if cmd == 'ready':
            key = SERVER_CHAT if server else (req.mode, req.target)
            return self.ready(req, key, players, now)
        names = list(players.values())
        if cmd == 'pick':
            return req.reply('Picked • ' + names[roll(len(names)-1, self.draw)])
        if cmd == 'rolloff':
            scores = sorted([(roll(100, self.draw), n) for n in names], reverse=True)
            return req.reply('Rolloff • ' + ' | '.join(f'{n} {score}' for score,n in scores))
        if len(names) < 2:
            where = 'on the server' if server else 'in your voice channel'
            raise Usage(f'At least two available players are needed {where}.')
        value = req.args or '2'
        if not re.fullmatch('[0-9]{1,2}', value) or not 2 <= int(value) <= len(names):
            raise Usage(f'Use !teams with a number from 2 to {len(names)}.')
        shuffle(names, self.draw)
        if cmd == 'captains':
            return req.reply(f'Captains • {names[0]} and {names[1]}')
        count = int(value)
        return req.reply(' | '.join(f"Team {i+1} • {', '.join(names[i::count])}" for i in range(count)))

    def ready(self, req, key, players, now):
        check = self.checks.get(key)
        if not check or now >= check[0]:
            if req.mode == 1:
                raise Usage('No server ready check is running. Start one in a shared chat.')
            check = self.checks[key] = (now + 60, set(players), set())
        _, invited, ready = check
        invited.intersection_update(players)
        invited.add(req.uid)
        ready.add(req.uid)
        missing = invited - ready
        if not missing:
            del self.checks[key]
            return outgoing(*key, f'All {len(invited)} ready!')
        count = f'{len(invited)-len(missing)}/{len(invited)} ready'
        if req.mode == 1:
            return req.private(f'You’re marked ready for the server check • {count}')
        waiting = ', '.join(name for uid,name in players.items() if uid in missing)
        prompt = 'type !ready here or DM the bot' if key == SERVER_CHAT else 'type !ready'
        return req.reply(f'{count} • {prompt} • waiting for {waiting}')

    def countdown(self, req):
        key = req.mode, req.target
        if key in self.countdowns:
            raise Usage('A countdown is already running in this chat.')
        delay = seconds(req.args or '5')
        if delay > 60:
            raise Usage(HELP['countdown'])
        self.countdowns[key] = (self.clock() + delay, delay)
        return req.reply(f'Countdown • {delay}s')

    def tick(self):
        now = self.clock()
        for key, (deadline, last) in list(self.countdowns.items()):
            left = math.ceil(deadline - now)
            if left <= 0:
                del self.countdowns[key]
                if now - deadline <= 5:
                    self.bot.send(outgoing(*key, 'GO!'))
                    return
            elif left <= 3 and left < last:
                self.countdowns[key] = deadline, left
                self.bot.send(outgoing(*key, str(left)))
                return
        for key, (deadline, invited, ready) in list(self.checks.items()):
            if now >= deadline:
                del self.checks[key]
                self.bot.send(outgoing(*key, f'Ready check ended • {len(invited & ready)}/{len(invited)} ready.'))
                return
        self.jobs.tick(self.bot, now)

"""Ranked captain drafts, one active match per shared chat. No background polling."""
from contextlib import closing
import json
import re
import sqlite3
import unicodedata

import bot_elo as elo
from bot_stats import Usage, stamp
from roll import clean, outgoing, roll

HELP = {
    'draft': '!draft CS2 includes everyone available in this chat. Random captains, or !draft CS2 | Ada | Bob. Pick order A B B A, repeated. The last pick is automatic.',
    'match': '!match shows the current teams, turn and player numbers. !match 12 shows a recorded result and Elo changes.',
    'result': 'A captain reports !result A, !result B, !result draw or !result 13-9 (always A-B). The other captain must confirm.',
    'confirm': '!confirm 12 accepts the other captain’s result or cancellation for match #12. Use the ID from the report.',
    'dispute': '!dispute 12 rejects the other captain’s report. Either captain can then report the correct result.',
    'cancel': 'Server Admins can use !cancel or !cancel 12 to end this chat’s match immediately, even with a pending report. Otherwise, !cancel 12 requires the organizer or a captain during picks and both captains after teams lock.',
    'elo': '!elo CS2 shows your rank, Elo and record. Everyone starts at 1000 per game. K = 32, based on team averages.',
    'leaderboard': '!leaderboard CS2 shows the top 10 players by Elo for that game.',
    'matches': '!matches CS2 lists the last five confirmed results. Use !match 12 for the full record.',
    'games': '!games lists recently played games with confirmed results. Game names ignore case and extra spaces.'
}
READ = {'elo', 'leaderboard', 'matches', 'games'}
SERVER = (3, 1)
PICK_TIMEOUT = 30 * 60
MATCH_TIMEOUT = 24 * 3600


def game_name(text):
    title = ' '.join(unicodedata.normalize('NFKC', text).split())
    if (not title or len(title) > 48 or len(title.encode()) > 96 or '|' in title
            or clean(title) != title):
        raise Usage('Use a game name up to 48 characters, e.g. CS2 or Rocket League. Avoid brackets and pipes.')
    return title.casefold(), title


def number(text):
    if not re.fullmatch(r'#?[1-9][0-9]{0,14}', text):
        raise Usage('Use the match number shown by the bot, e.g. 12.')
    return int(text.lstrip('#'))


def short(text, length=24):
    raw = text.encode()
    return text if len(raw) <= length else raw[:length-3].decode('utf8', 'ignore') + '…'


def verdict(result, score):
    outcome = {'A':'Team A won', 'B':'Team B won', 'draw':'Draw', 'void':'Cancel match'}[result]
    return outcome + (f' ({score})' if score else '')


def parse_score(args):
    score = re.fullmatch(r'([0-9]{1,5})\s*-\s*([0-9]{1,5})', args)
    if score:
        a, b = map(int, score.groups())
        return ('draw' if a == b else 'A' if a > b else 'B'), f'{a}-{b}'
    if args.casefold() in ('a','b','draw'):
        return ('draw' if args.casefold() == 'draw' else args.upper()), None
    raise Usage(HELP['result'])


def recorded(match):
    header = (f"#{match['id']} • {match['title']} • {verdict(match['result'],match['score'])}"
              f" • {stamp(match['played'])} • Elo")
    width = 15 if sum(map(len, match['teams'])) > 12 else 32
    lines = [header]
    for label, team in zip('AB', match['teams']):
        names = ', '.join(f"{short(p['nickname'],width)} {p['after']}" for p in team)
        lines.append(f"{label} ({team[0]['change']:+d}) • {names}")
    return '\n'.join(lines)


def lookup(db, req):
    if req.command == 'match':
        match = elo.detail(db, number(req.args))
        if not match:
            raise Usage('No confirmed match with that ID. Use !match for the current draft.')
        return recorded(match)
    if req.command == 'games':
        if req.args:
            raise Usage(HELP['games'])
        games = elo.games(db)
        return ('Recent games • ' + ' | '.join(games)) if games else 'No confirmed games yet. Start with !draft CS2.'
    if not req.args:
        raise Usage(HELP[req.command])
    game, title = game_name(req.args)
    if req.command == 'elo':
        player = elo.get(db, game, req.uid)
        if not player:
            return f'{title} • {elo.START} Elo • unranked until your first confirmed result.'
        return (f"{title} • #{player['rank']} • {player['rating']} Elo • "
                f"{player['wins']}W {player['losses']}L {player['draws']}D")
    if req.command == 'leaderboard':
        rows = [f"#{p['rank']} {short(p['nickname'],36)} • {p['rating']} Elo • "
                f"{p['wins']}W {p['losses']}L {p['draws']}D" for p in elo.leaders(db, game)]
    else:
        rows = [f"#{m['id']} • {stamp(m['played'])} • {short(m['captain_a'])} vs "
                f"{short(m['captain_b'])} • {verdict(m['result'],m['score'])}" for m in elo.recent(db, game)]
    return '\n'.join([title, *rows]) if rows else f'{title} • no confirmed matches. Try !games.'


def by_name(names, text):
    key = clean(text).casefold()
    found = [uid for uid, name in names.items() if clean(name).casefold() == key]
    if len(found) != 1:
        raise Usage('Use a unique player name, or a remaining number from !match when picking.')
    return found[0]


def create(db, req, players, draw):
    if req.mode == 1:
        raise Usage('Start !draft in a channel or server chat.')
    parts = [s.strip() for s in req.args.split('|')]
    if len(parts) not in (1, 3) or not parts[0]:
        raise Usage(HELP['draft'])
    game, title = game_name(parts[0])
    if req.uid not in players:
        raise Usage('Leave AFK, clear Away and use !back before starting a draft.')
    if len(players) < 2:
        raise Usage('A ranked match needs at least two available players.')
    # Server and channel drafts can coexist, but a player cannot be rated
    # twice for the same game in two overlapping matches.
    for row in db.execute('SELECT id, state FROM drafts'):
        active = json.loads(row['state'])
        if active['game'] == game and players.keys() & active['names'].keys():
            raise Usage(f"A player is already in {title} match #{row['id']}. Finish that match first.")
    if len(parts) == 3:
        a, b = (by_name(players, name) for name in parts[1:])
        if a == b:
            raise Usage('Choose two different captains.')
    else:
        pool = list(players)
        a = pool.pop(roll(len(pool)-1, draw))
        b = pool.pop(roll(len(pool)-1, draw))
    # Keep names and pick numbers stable through renames, moves and reconnects.
    ratings = {uid: (elo.get(db, game, uid) or {}).get('rating', elo.START) for uid in players}
    return dict(game=game, title=title, owner=req.uid, names=players, ratings=ratings,
                teams=[[a],[b]], pool=[uid for uid in players if uid not in (a,b)], report=None)


def turn(state):
    taken = sum(map(len, state['teams'])) - 2
    return (0,1,1,0)[taken % 4]


def choose(state, req):
    if not state['pool']:
        raise Usage('Teams are locked. Check !match for the roster.')
    side = turn(state)
    if req.uid != state['teams'][side][0]:
        raise Usage('Only the captain whose turn it is can pick. Check !match.')
    if re.fullmatch(r'#[0-9]+', req.args):
        pos = int(req.args[1:]) if len(req.args) <= 3 else 0
        if not 1 <= pos <= len(state['pool']):
            raise Usage('That pick number is unavailable. Check !match.')
        uid = state['pool'][pos-1]
    else:
        uid = by_name({u:state['names'][u] for u in state['pool'] if u}, req.args)
    if not uid:
        raise Usage('That player was already picked.')
    state['teams'][side].append(uid)
    state['pool'][state['pool'].index(uid)] = None


def describe(state, mid):
    names, teams = state['names'], state['teams']
    width = 14 if len(names) > 14 else 26
    def player(uid):
        return f"{short(names[uid], width)} {state['ratings'][uid]}"
    lines = [f"#{mid} • {state['title']} • Elo • captains first"]
    for side, members in zip('AB', teams):
        lines.append(side + ' • ' + ', '.join(player(uid) for uid in members))
    if state['pool']:
        captain = teams[turn(state)][0]
        next_number = next(i for i,u in enumerate(state['pool'],1) if u)
        lines.append(f"{short(names[captain])} picks • use !pick name or a number like !pick #{next_number}")
        lines.append(' | '.join(f'#{i} {player(u)}' for i,u in enumerate(state['pool'],1) if u))
    elif state['report']:
        report = state['report']
        other = next(t[0] for t in teams if t[0] != report['by'])
        lines.append(f"{verdict(report['result'],report['score'])} proposed • {short(names[other])}, "
                     f"!confirm {mid} or !dispute {mid}")
    else:
        lines.append('Teams locked • captains report !result A, !result B, !result draw or a score (A-B).')
    return '\n'.join(lines)


class Drafts:
    def __init__(self, path):
        self.path = path

    def handle(self, req, players, draw, now, *, admin_cancel=False):
        # Acquire the write lock before reading the turn or a pending result.
        # A failed write rolls back the match, every Elo update and draft removal.
        with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('BEGIN IMMEDIATE')
            elo.init(db)
            db.execute("""CREATE TABLE IF NOT EXISTS drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT, mode INTEGER NOT NULL, target INTEGER NOT NULL,
                expires REAL NOT NULL, state TEXT NOT NULL, UNIQUE(mode,target))""")
            db.execute('DELETE FROM drafts WHERE expires<=?', (now,))
            if req.command in READ or (req.command == 'match' and req.args):
                return req.private(lookup(db, req), multiline=True)
            return self.action(db, req, players, draw, now, admin_cancel)

    def action(self, db, req, players, draw, now, admin_cancel):
        scope = SERVER if req.mode == 1 else (req.mode,req.target)
        row = db.execute('SELECT * FROM drafts WHERE mode=? AND target=?', scope).fetchone()
        cmd = req.command
        if cmd in ('draft','captains'):
            if row:
                raise Usage(f"Match #{row['id']} is already active. Use !match.")
            state = create(db, req, players, draw)
            mid = db.execute("INSERT INTO drafts(mode,target,expires,state) VALUES (?,?,0,'')",scope).lastrowid
        else:
            if not row:
                raise Usage('No active match here. Start !draft in a shared chat.')
            mid, state = row['id'], json.loads(row['state'])
            if cmd == 'match':
                return req.private(describe(state, mid), multiline=True)
            if cmd == 'pick':
                choose(state, req)
            else:
                # Always honor an explicit ID, even when a Server Admin cancels.
                instant = cmd == 'cancel' and admin_cancel
                if cmd in ('confirm','dispute','cancel') and (req.args or not instant):
                    if number(req.args) != mid:
                        raise Usage(f'This chat is on match #{mid}. Use !match to check it.')
                if instant:
                    final = f'Match #{mid} cancelled by a Server Admin. No ratings changed.'
                else:
                    final = self.report(db, req, state, mid, now)
                if final:
                    db.execute('DELETE FROM drafts WHERE id=?', (mid,))
                    return outgoing(*scope, final, multiline=True)
        remaining = [u for u in state['pool'] if u]
        if len(remaining) == 1:
            state['teams'][turn(state)].append(remaining[0])
            state['pool'] = []
        expires = now + (PICK_TIMEOUT if state['pool'] else MATCH_TIMEOUT)
        db.execute('UPDATE drafts SET expires=?, state=? WHERE id=?', (expires,json.dumps(state),mid))
        message = describe(state, mid)
        if cmd == 'dispute':
            message = 'Report rejected. Elo unchanged.\n' + message
        return outgoing(*scope, message, multiline=True)

    def report(self, db, req, state, mid, now):
        cmd = req.command
        captains = [team[0] for team in state['teams']]
        if state['pool']:
            if cmd == 'cancel' and req.uid in [state['owner'], *captains]:
                return f'Draft #{mid} cancelled. No ratings changed.'
            raise Usage('Finish picking before reporting. Use !match to check the turn.')
        if req.uid not in captains:
            raise Usage('Only the two captains can manage this result.')
        report = state['report']
        if cmd in ('result','cancel'):
            if report:
                raise Usage('A report is pending. The other captain must confirm or dispute it.')
            result, score = ('void',None) if cmd == 'cancel' else parse_score(req.args)
            state['report'] = dict(by=req.uid, result=result, score=score)
            return
        if not report:
            raise Usage('No report to confirm. A captain must use !result first.')
        if req.uid == report['by']:
            raise Usage('Only the other captain can confirm or dispute that report.')
        if cmd == 'dispute':
            state['report'] = None
            return
        if cmd != 'confirm':
            raise Usage('Use !match to check the pending report.')
        if report['result'] == 'void':
            return f'Match #{mid} cancelled by both captains. No ratings changed.'
        teams = [[(uid, state['names'][uid]) for uid in team] for team in state['teams']]
        elo.record(db, mid, state['game'], state['title'], teams, report['result'], now,
                   report['by'], req.uid, score=report['score'])
        return recorded(elo.detail(db, mid))

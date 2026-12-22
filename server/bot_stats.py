"""Private, read-only access to the same verified history as the viewer."""
from collections import defaultdict
from contextlib import closing
from datetime import datetime
import json
import sqlite3
from zoneinfo import ZoneInfo

import channel_time
import history
import roster
from roll import clean, unescape


class Usage(Exception):
    pass


def duration(seconds):
    if seconds is None:
        return 'unknown'
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    values = [(days, 'd'), (hours, 'h'), (minutes, 'm'), (seconds, 's')]
    return ' '.join(f'{n}{unit}' for n, unit in values if n) or '0s'


def stamp(seconds):
    if not seconds:
        return 'unknown'
    return datetime.fromtimestamp(seconds, ZoneInfo('America/Toronto')).strftime('%Y-%m-%d %H:%M %Z')


def records(online, now):
    # history.history() owns a writable log cursor. Read its checkpoint instead.
    with closing(sqlite3.connect(roster.DB, uri=True, timeout=.5)) as db:
        rows = db.execute("""SELECT c.client_id,c.client_nickname,c.client_totalconnections,
            c.client_lastconnected,CAST(p.value AS INTEGER),c.client_unique_id
            FROM clients c LEFT JOIN client_properties p
            ON p.server_id=c.server_id AND p.id=c.client_id AND p.ident='client_created'
            WHERE c.server_id=1 AND c.client_totalconnections>0""").fetchall()
    live = defaultdict(list)
    names = {}
    for c in online:
        key = c['client_database_id']
        live[key].append(max(0, now - int(c['client_lastconnected'])))
        names[key] = unescape(c['client_nickname'])
    refs = {str(r[0]): str(r[0]) for r in rows}
    events = json.loads(history.STATE.read_text())['events']
    result = history.combined(rows, events, live, refs)
    for row, source in zip(result, rows):
        row['uid'] = source[5]
        if row['profile'] in names:
            row['nickname'] = names[row['profile']]
    return result


def lookup(rows, nickname):
    matches = [r for r in rows if r['nickname'].casefold() == nickname.casefold()]
    if len(matches) > 1:
        raise Usage('More than one identity has that nickname. Please use a unique nickname.')
    if not matches:
        raise Usage('No matching client. Use their exact nickname.')
    return matches[0]


def shared(first, second, online, now):
    if not second:
        raise Usage('Shared time is only tracked on the current server.')
    if first == second:
        raise Usage('Choose someone other than yourself.')
    state = json.loads(channel_time.STATE.read_text())
    age = now - state['asOf']
    active = channel_time.snapshot(online)
    state['active'] = {k:v for k,v in active.items() if state['active'].get(k) == v}
    if 0 <= age <= channel_time.CHECKPOINT + 12:
        channel_time.advance(state, age)
    a, b = sorted((first, second))
    return duration(state['pairs'].get(a, {}).get(b, 0)), stamp(state['start'])


def summary(cmd, args, me, online, now):
    if cmd != 'stats' and not args:
        raise Usage(f'Use !{cmd} nickname')
    rows = records(online, now)
    if args:
        row = lookup(rows, args)
    else:
        row = next((r for r in rows if r.get('profile') == me['client_database_id']), None)
        if not row:
            raise Usage('Your stats are still syncing. Try again shortly.')
    name = clean(row['nickname'])
    if cmd == 'duo':
        elapsed, start = shared(me['client_database_id'], row.get('profile'), online, now)
        return f'You and {name} shared {elapsed} in voice channels since tracking began {start}.'
    if cmd == 'seen':
        if row['online']:
            return f'{name} is online now.'
        kind = 'last login' if row['loginOnly'] else 'last seen'
        return f"{name} • {kind} {stamp(row['lastSeen'])}"
    count, measured = row['connections'], row['measured']
    elapsed = duration(row['seconds'])
    if measured < count:
        elapsed += f' ({measured:,} of {count:,} timed)'
    return (f"{name} • {count:,} connections • connected time {elapsed}"
            f" • first connected {stamp(row['firstConnected'])} • {'online' if row['online'] else 'offline'}")

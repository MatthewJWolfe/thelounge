"""Public events for the live viewer. Keep query identifiers and free text local."""
from collections import deque
from dataclasses import dataclass, replace
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
import sys
import time

import roster


@dataclass(frozen=True)
class Client:
    person: str
    name: str
    room: str
    state: str = ''
    groups: frozenset = frozenset()


def client(row):
    return Client(row['client_database_id'], roster.decode(row['client_nickname']), row['cid'],
                  roster.status(row), frozenset((b['scope'], b['name']) for b in row.get('badges', [])))


def quote(name):
    return '“' + ' '.join(name.split()) + '”'


def status_change(old, new):
    if new == 'away':
        return 'went away'
    if old == 'away':
        return 'returned from away' + {'active': '', 'muted': ' (muted)', 'deafened': ' (deafened)'}[new]
    if new == 'deafened':
        return 'deafened'
    if old == 'deafened':
        return 'undeafened' + (' (muted)' if new == 'muted' else ' (unmuted)')
    return 'muted' if new == 'muted' else 'unmuted'


class Activity:
    def __init__(self):
        self.clients = None
        self.rooms = {}
        self.pending = deque(maxlen=128)

    def notify(self, line):
        # Keep only voice transitions, never raw notifications or reason messages.
        kind, _, raw = line.partition(b' ')
        if self.clients is None or kind not in (b'notifycliententerview', b'notifyclientmoved', b'notifyclientleftview'):
            return
        at = int(time.time())
        common = {}
        for part in raw.decode(errors='replace').split('|'):
            fields = dict(item.split('=', 1) for item in part.split() if '=' in item)
            for key in ('ctid', 'reasonid', 'invokerid'):
                if key in fields:
                    common[key] = fields[key]
            sid = fields.get('clid')
            if not sid or fields.get('client_type') == '1':
                continue
            joining = None
            if kind == b'notifycliententerview':
                if fields.get('client_type') != '0' or not fields.get('client_database_id') or not fields.get('client_nickname'):
                    continue
                joining = Client(fields['client_database_id'], roster.decode(fields['client_nickname']), common.get('ctid'))
            self.pending.append((at, kind, sid, common.get('ctid'), common.get('reasonid'), common.get('invokerid'), joining))

    def update(self, clients, channels, rooms):
        current = {r['clid']: client(r) for r in clients}
        visible = {ch['cid']: room for ch, room in zip(channels, rooms) if not room['heading']}
        previous, old_rooms = self.clients, self.rooms
        self.clients = current
        self.rooms = {cid: {k: room[k] for k in ('name', 'icon', 'description', 'default')}
                      for cid, room in visible.items()}
        if previous is None:
            return []
        now = int(time.time())
        lines = deque(maxlen=40)

        def room_name(cid):
            room = visible.get(cid) or old_rooms.get(cid)
            return quote(room['name']) if room and room['name'] else 'an unnamed channel'

        def joined(c, at):
            lines.append((at, f'{quote(c.name)} connected to {room_name(c.room)}.'))

        def left(c, at, reason=None, actor=''):
            action = {'3': 'lost connection', '5': 'was kicked from the server' + actor,
                      '6': 'was banned from the server' + actor}.get(reason, 'disconnected')
            lines.append((at, f'{quote(c.name)} {action} (last channel {room_name(c.room)}).'))

        def moved(c, target, at, reason=None, actor=''):
            before, after = room_name(c.room), room_name(target)
            if reason == '4':
                message = f'was kicked from {before}{actor} and moved to {after}'
            elif reason == '1':
                message = f'was moved from {before} to {after}{actor}'
            else:
                message = f'moved from {before} to {after}'
            lines.append((at, f'{quote(c.name)} {message}.'))

        # Replay rapid moves in order, even if the next roster shows only the final room.
        moved_ids = set()
        while self.pending:
            at, kind, sid, target, reason, invoker, joining = self.pending.popleft()
            c = previous.get(sid)
            actor = ' by ' + quote(previous[invoker].name) if invoker in previous and invoker != sid else ''
            if joining:
                if not target or target == '0' or (c and c.person == joining.person):
                    continue
                if c:
                    left(c, at)
                joined(joining, at)
                previous[sid] = joining
            elif c and kind == b'notifyclientleftview':
                left(c, at, reason, actor)
                del previous[sid]
            elif c and target and target != '0' and c.room != target:
                moved(c, target, at, reason, actor)
                previous[sid] = replace(c, room=target)
                moved_ids.add(sid)

        # Reconcile missed notifications and changes only visible in the roster.
        for sid, c in previous.items():
            if sid not in current or current[sid].person != c.person:
                left(c, now)
        for sid, c in current.items():
            old = previous.get(sid)
            if not old or old.person != c.person:
                joined(c, now)
                continue
            name = quote(c.name)
            if old.name != c.name:
                lines.append((now, f'{quote(old.name)} changed nickname to {name}.'))
            if old.room != c.room:
                moved(old, c.room, now)
            if not old.state:
                continue
            if old.state != c.state:
                lines.append((now, f'{name} {status_change(old.state, c.state)}.'))
            for scope, group in sorted(old.groups ^ c.groups):
                # Changing rooms can change the displayed badge without a role edit.
                if scope == 'channel' and (sid in moved_ids or old.room != c.room):
                    continue
                action = 'joined' if (scope, group) in c.groups else 'left'
                where = ' in ' + room_name(c.room) if scope == 'channel' else ''
                lines.append((now, f'{name} {action} the {scope} group {quote(group)}{where}.'))

        for cid, room in self.rooms.items():
            name = quote(room['name'])
            old = old_rooms.get(cid)
            if not old:
                lines.append((now, f'Channel {name} was created.'))
                continue
            if old['name'] != room['name']:
                lines.append((now, f'Channel {quote(old["name"])} was renamed to {name}.'))
            for key in ('description', 'icon'):
                if old[key] != room[key]:
                    lines.append((now, f'The {key} for {name} changed.'))
            if room['default'] and not old['default']:
                lines.append((now, f'{name} became the default channel.'))
        for cid in old_rooms.keys() - self.rooms.keys():
            lines.append((now, f'Channel {quote(old_rooms[cid]["name"])} was deleted.'))
        return list(lines)


class RecentActivity:
    """One private, bounded file of already-public messages, owned by the reader."""

    def __init__(self, path, seed):
        self.path = path
        self.lines = deque(maxlen=40)
        try:
            saved = json.loads(path.read_text())
            if not isinstance(saved, list) or not all(
                isinstance(row, list) and len(row) == 2 and isinstance(row[0], int)
                and 0 <= row[0] <= 253402300799 and isinstance(row[1], str) for row in saved
            ):
                raise ValueError('Invalid activity file')
            self.lines.extend(saved)
        except FileNotFoundError:
            self.lines.extend(seed())
            self.save()
        except (ValueError, OSError):
            print('Could not read recent activity', file=sys.stderr)

    def save(self):
        tmp = self.path.with_suffix('.tmp')
        try:
            tmp.write_text(json.dumps(list(self.lines), separators=(',', ':')))
            tmp.chmod(0o600)
            tmp.replace(self.path)
        except OSError:
            # A full disk must not take down the live viewer.
            print('Could not save recent activity', file=sys.stderr)

    def append(self, events):
        if events:
            self.lines.extend(events)
            self.save()


def seed_connections(logs, db_uri):
    """First deployment only. Resolve voice IDs to names already visible in Client List."""
    from history import EVENT
    with closing(sqlite3.connect(db_uri, uri=True, timeout=1)) as db:
        names = {str(i).encode(): name for i, name in db.execute(
            'SELECT client_id,client_nickname FROM clients WHERE server_id=1 '
            'AND client_id>1 AND client_totalconnections>0')}
    recent = deque(maxlen=40)
    for path in sorted(logs.glob('tsserver_*_1.log'), reverse=True):
        if path.is_symlink() or not path.is_file():
            continue
        batch = deque(maxlen=40)
        with path.open('rb') as stream:
            for line in stream:
                if not line.endswith(b'\n'):
                    continue
                match = EVENT.match(line)
                if not match or not names.get(match[3]):
                    continue
                try:
                    date = datetime.fromisoformat(match[1].decode().strip()).replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
                action = 'connected to' if match[2] == b'connected' else 'disconnected from'
                batch.append((int(date.timestamp()), f'{quote(names[match[3]])} {action} the server.'))
        recent.extendleft(reversed(list(batch)[-(40-len(recent)):]))
        if len(recent) == 40:
            break
    return list(recent)

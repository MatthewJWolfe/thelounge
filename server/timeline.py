"""Sparse Toronto calendar days. Only date, joins and seconds leave the host."""
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from history import STATE, ARCHIVE, EVENT, totals

ZONE = ZoneInfo('America/Toronto')
DAILY = STATE.with_name('daily.json')
LEGACY_DAYS = STATE.with_name('legacy-days.json')


def day(stamp):
    return datetime.fromtimestamp(stamp, ZONE).date()


def add_time(days, start, end):
    while start < end:
        date = day(start)
        midnight = datetime.combine(date + timedelta(days=1), datetime.min.time(), ZONE).timestamp()
        stop = min(end, midnight)
        days.setdefault(date.isoformat(), [0, 0])[1] += stop - start
        start = stop


def record(events, key, stamp, kind):
    item = events.setdefault(key, dict(starts=[], days={}, timed=0))
    if kind == 'connected':
        item['days'].setdefault(day(stamp).isoformat(), [0, 0])[0] += 1
        item['starts'].append(stamp)
    elif kind == 'disconnected' and item['starts']:
        start = item['starts'].pop()
        if stamp >= start:
            add_time(item['days'], start, stamp)
            item['timed'] += 1


def consume_day(events, line):
    match = EVENT.match(line)
    if match:
        date, kind, key = match.groups()
        try:
            stamp = datetime.fromisoformat(date.decode().strip()).replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            return
        record(events, key.decode(), stamp, kind.decode())


def build_legacy(records, events):
    result = {}
    for date, kind, key in sorted(events):
        row = records.get(key)
        if not row or int(row['client_totalconnections']) <= 0:
            continue
        stamp = datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp()
        if stamp >= int(row['client_created']):
            record(result, row['client_unique_identifier'], stamp, kind)
    for item in result.values():
        del item['starts']
    return result


def series(current, prior, sessions, now, total):
    # Open sessions are projected into a copy, never into completed totals.
    active = {d: list(values) for d, values in current.get('days', {}).items()}
    timed = current.get('timed', 0) + prior.get('timed', 0)
    starts = list(current.get('starts', []))
    for elapsed in sessions:
        start = now - elapsed
        logged = min(starts, key=lambda t: abs(t-start), default=None)
        if logged is not None and abs(logged-start) <= 5:
            starts.remove(logged)
            start = logged
        else:
            active.setdefault(day(start).isoformat(), [0, 0])[0] += 1
        add_time(active, start, now)
        timed += 1
    # The Client List truncates each server's accumulated seconds once.
    # Carry sub-second remainders forward instead of losing them every day.
    days = {}
    for source in (active, prior.get('days', {})):
        elapsed = 0
        for d, (joins, seconds) in sorted(source.items()):
            bucket = days.setdefault(d, [0, 0])
            bucket[0] += joins
            bucket[1] += int(elapsed + seconds) - int(elapsed)
            elapsed += seconds
    return dict(days=[[d, *values] for d, values in sorted(days.items())],
                timed=timed, total=total, today=day(now).isoformat())


class Timelines:
    def __init__(self):
        self.refs = {}

    def attach(self, profiles, pairs, rows, archive, links, live, now):
        events = totals(state=DAILY, consume_line=consume_day)
        legacy = json.loads(LEGACY_DAYS.read_text()) if LEGACY_DAYS.exists() else {}
        remaining = archive.copy()
        for (identity, row), source in zip(pairs, rows):
            person = str(source[0])
            key = links.get(identity)
            old = remaining.pop(key, None)
            profile = profiles.get(row.get('profile'))
            if profile is not None:
                profile['timeline'] = series(events.get(person, {}), legacy.get(key, {}) if old else {},
                                             live.get(person, []), now,
                                             row['connections'] + (old['connections'] if old else 0))
        # Old-server-only clients have no channel tracking or live connection.
        self.refs = {key: self.refs.get(key) or secrets.token_hex(12) for key in remaining}
        for key, row in remaining.items():
            ref = self.refs[key]
            row['profile'] = ref
            profiles[ref] = dict(archiveOnly=True, timeline=series(
                {}, legacy.get(key, {}), [], now, row['connections']))


if __name__ == '__main__':
    from import_history import build
    os.umask(0o077)
    records = json.loads(Path('db.json').read_text())
    events = json.loads(Path('events.json').read_text())
    archive = json.loads(ARCHIVE.read_text())
    if build(records, events) != archive:
        raise ValueError('Import does not match the deployed archive')
    legacy = build_legacy(records, events)
    for key, row in archive.items():
        if row['measured'] != legacy.get(key, {}).get('timed', 0):
            raise ValueError('Timed session count mismatch')
    tmp = LEGACY_DAYS.with_suffix('.tmp')
    tmp.write_text(json.dumps(legacy, separators=(',', ':')))
    tmp.replace(LEGACY_DAYS)
    print(len(legacy), 'identities with dated events;', sum(i['timed'] for i in legacy.values()), 'timed sessions')

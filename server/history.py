"""Incremental per-identity totals. No raw log lines, names or IPs in saved state."""
import json
import os
import re
import sqlite3
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

LOGS=Path('/var/lib/docker/volumes/teamspeak-data/_data/logs')
STATE=Path('/var/lib/lounge-history/totals.json')
EVENT=re.compile(rb"^([0-9:. -]+)\|INFO +\|VirtualServer +\|1 +\|client (connected|disconnected) '.*'\(id:([0-9]+)\)(?: |$)")

def consume(events, line):
    match=EVENT.match(line)
    if not match:
        return
    date,kind,identity=match.groups()
    try:
        stamp=datetime.fromisoformat(date.decode().strip()).replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return
    item=events.setdefault(identity.decode(),dict(starts=[],seconds=0,count=0,last=0))
    if kind==b'connected':
        item['starts'].append(stamp)
    else:
        item['last']=stamp
        if item['starts']:
            start=item['starts'].pop()
            if stamp>=start:
                item['seconds']+=stamp-start
                item['count']+=1

def totals(logs=LOGS,state=STATE,consume_line=consume):
    try:
        cache=json.loads(state.read_text())
    except (FileNotFoundError,ValueError):
        cache={'events':{},'files':{}}
    changed=False
    files=cache['files']
    for path in sorted(logs.glob('tsserver_*_1.log')):
        if path.is_symlink() or not path.is_file():
            continue
        stat=path.stat()
        old=files.get(path.name)
        if old and old['offset']==stat.st_size and old['inode']==stat.st_ino:
            continue
        changed=True
        if not old or old['inode']!=stat.st_ino or stat.st_size<old['offset']:
            for item in cache['events'].values():
                item['starts']=[]
            old=files[path.name]={'offset':0,'inode':stat.st_ino}
        with path.open('rb') as stream:
            stream.seek(old['offset'])
            for line in stream:
                if not line.endswith(b'\n'):
                    break
                old['offset']+=len(line)
                if b'|client ' in line:
                    consume_line(cache['events'],line)
    if not changed:
        return cache['events']
    tmp=state.with_suffix('.tmp')
    tmp.write_text(json.dumps(cache,separators=(',',':')))
    os.replace(tmp,state)
    return cache['events']

def summary(rows,events,live):
    result=[]
    for identity,nick,count,login in rows:
        key=str(identity)
        if not count or count<1:
            continue
        record=events.get(key,{})
        sessions=live.get(key,[])
        seen=record.get('last',0)
        measured=record.get('count',0)+len(sessions)
        result.append(dict(nickname=nick,connections=count,online=bool(sessions),
            lastSeen=int(max(seen,login)),loginOnly=not sessions and seen<login,
            seconds=int(record.get('seconds',0)+sum(sessions)) if measured else None,
            measured=measured))
    return result

def history(db_uri,clients,list_refs=None,*,timelines=None,profiles=None):
    live=defaultdict(list)
    now=time.time()
    for r in clients:
        if r.get('client_type')=='0':
            elapsed=float(r['connection_connected_time'])/1000 if r.get('connection_connected_time') else now-int(r['client_lastconnected'])
            live[r['client_database_id']].append(max(0,elapsed))
    db=sqlite3.connect(db_uri,uri=True,timeout=1)
    try:
        rows=db.execute("""SELECT c.client_id,c.client_nickname,c.client_totalconnections,c.client_lastconnected,
            CAST(p.value AS INTEGER),c.client_unique_id FROM clients c LEFT JOIN client_properties p
            ON p.server_id=c.server_id AND p.id=c.client_id AND p.ident='client_created'
            WHERE c.server_id=1 AND c.client_totalconnections>0""").fetchall()
    finally:
        db.close()
    return combined(rows,totals(),live,list_refs,timelines=timelines,profiles=profiles,now=now)

ARCHIVE=STATE.with_name('legacy.json')
LINKS=STATE.with_name('links.json')

def merge(rows,archive,links):
    # One archived identity can contribute to only one current row.
    remaining=archive.copy()
    output=[]
    for identity,row in rows:
        prior=remaining.pop(links.get(identity),None)
        if prior:
            row=row.copy()
            row['connections']+=prior['connections']
            row['measured']+=prior['measured']
            if row['measured']:
                row['seconds']=(row['seconds'] or 0)+(prior['seconds'] or 0)
            row['firstConnected']=min(filter(None,[row['firstConnected'],prior['firstConnected']]),default=None)
            if prior['lastSeen']>row['lastSeen'] and not row['online']:
                row['lastSeen']=prior['lastSeen']
                row['loginOnly']=prior['loginOnly']
        output.append(row)
    return output+list(remaining.values())

def combined(rows,events,live,list_refs=None,*,timelines=None,profiles=None,now=None):
    current=summary([r[:4] for r in rows],events,live)
    pairs=[]
    for (dbid,_,_,_,created,identity),row in zip(rows,current):
        if list_refs is not None:
            # None means temporarily unavailable. Archive-only rows omit this field.
            row['profile']=list_refs.get(str(dbid))
        row['firstConnected']=created or None
        pairs.append((identity,row))
    archive=json.loads(ARCHIVE.read_text()) if ARCHIVE.exists() else {}
    links=json.loads(LINKS.read_text()) if LINKS.exists() else {}
    if timelines is not None and profiles is not None:
        try:
            timelines.attach(profiles,pairs,rows,archive,links,live,now)
        except (OSError,ValueError,KeyError,TypeError,OverflowError):
            # Keep the existing roster and lifetime statistics available.
            pass
    if profiles is not None:
        # The viewer reader is the only history consumer that needs match references.
        from player_rankings import attach
        attach(profiles,pairs)
    return merge(pairs,archive,links)

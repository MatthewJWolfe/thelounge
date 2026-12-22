"""Attach anonymous, connection-scoped references to the public roster."""
import json
import secrets
import sqlite3
import time
from collections import defaultdict
from contextlib import closing

import channel_time
import roster


def public_profile(state,person,rooms,admins,names,stale):
    visits=[]
    for room,(count,seconds) in state['rooms'].get(person,{}).items():
        visits.append(dict(name=rooms.get(room,'Removed channel'),visits=count,seconds=int(seconds)))
    peers=[]
    for left,others in state['pairs'].items():
        if person==left:
            items=others.items()
        elif person in others:
            items=[(left,others[person])]
        else:
            continue
        for other,seconds in items:
            if seconds>0:
                peers.append(dict(nickname=names.get(other,'Former client'),seconds=int(seconds)))
    return dict(since=int(state['start']),stale=stale,admins=[rooms[c] for c in rooms if c in admins],
                rooms=sorted(visits,key=lambda r:-r['seconds']),
                peers=sorted(peers,key=lambda p:-p['seconds']),
                together=int(state['together'].get(person,0)))


def profiles(clients,channels,refs,path=channel_time.STATE,db_uri=roster.DB):
    if not clients:
        refs.clear()
        return {}
    state=json.loads(path.read_text())
    age=time.time()-state['asOf']
    stale=age<0 or age>channel_time.CHECKPOINT+12
    # Only extrapolate for memberships confirmed by both live and saved state.
    current=channel_time.snapshot(clients)
    state['active']={sid:v for sid,v in current.items() if state['active'].get(sid)==v}
    if not stale:
        channel_time.advance(state,age)
    rooms={r['cid']:roster.decode(r['channel_name']) for r in channels}
    admins=defaultdict(set)
    with closing(sqlite3.connect(db_uri,uri=True,timeout=.5)) as db:
        for person,room in db.execute("""SELECT m.id1,m.id2 FROM group_channel_to_client m
                JOIN groups_channel g USING(server_id,group_id)
                WHERE m.server_id=1 AND g.name='Channel Admin'"""):
            admins[str(person)].add(str(room))
        names={str(k):name for k,name in db.execute(
            "SELECT client_id,client_nickname FROM clients WHERE server_id=1 AND client_totalconnections>0")}
    active={}
    output={}
    for r in clients:
        person=r['client_database_id']
        key=(r['clid'],person,r.get('client_lastconnected'))
        ref=refs.get(key) or secrets.token_hex(12)
        active[key]=ref
        r['profile']=ref
        output[ref]=public_profile(state,person,rooms,admins[person],names,stale)
    refs.clear()
    refs.update(active)
    return output

"""Accumulate observed channel visits and overlaps. No raw event or pair/channel log."""
import itertools
import json
import os
import socket
import time
from collections import defaultdict
from pathlib import Path

STATE=Path('/var/lib/lounge-history/channel-time.json')
CHECKPOINT=60

def empty(now):
    return dict(start=now,asOf=now,active={},rooms={},pairs={},together={})

def memberships(active):
    return {(person,room) for person,room in active.values()}

def advance(state,seconds):
    """Deduplicate identities in a room and count a shared second once per pair."""
    groups=defaultdict(set)
    for person,room in memberships(state['active']):
        groups[room].add(person)
        state['rooms'][person][room][1]+=seconds
    pairs=set()
    together=set()
    for people in groups.values():
        if len(people)>1:
            together.update(people)
            pairs.update(itertools.combinations(sorted(people),2))
    for person in together:
        state['together'][person]=state['together'].get(person,0)+seconds
    for left,right in pairs:
        peers=state['pairs'].setdefault(left,{})
        peers[right]=peers.get(right,0)+seconds

def transition(state,new,now,seconds):
    old=memberships(state['active'])
    if seconds>0:
        advance(state,seconds)
    for person,room in memberships(new)-old:
        stats=state['rooms'].setdefault(person,{}).setdefault(room,[0,0.0])
        stats[0]+=1
    state['active']=new
    state['asOf']=now

def snapshot(rows):
    return {str(int(r['clid'])):[str(int(r['client_database_id'])),str(int(r['cid']))]
            for r in rows if r.get('client_type')=='0'}

def apply_event(active,line):
    kind,_,raw=line.partition(b' ')
    if kind not in (b'notifycliententerview',b'notifyclientleftview',b'notifyclientmoved'):
        return active
    changed=active.copy()
    target=None
    for part in raw.decode().split('|'):
        r=dict(x.split('=',1) for x in part.split() if '=' in x)
        if r.get('client_type')=='1':
            continue
        sid=str(int(r['clid']))
        target=r.get('ctid',target)
        if kind==b'notifyclientleftview':
            changed.pop(sid,None)
        elif kind==b'notifyclientmoved':
            if sid in changed:
                changed[sid]=[changed[sid][0],str(int(target))]
        elif r.get('client_type')=='0' and int(r['client_database_id'])>0 and int(target)>0:
            changed[sid]=[str(int(r['client_database_id'])),str(int(target))]
    return changed

class Tracker:
    def __init__(self,path=STATE):
        self.path=path
        self.state=json.loads(path.read_text()) if path.exists() else empty(time.time())
        self.last=None
        self.sync=False

    def commit(self,new):
        now=time.monotonic()
        delta=now-self.last if self.last is not None else 0
        # A restart or lost connection is not evidence of occupancy.
        transition(self.state,new,time.time(),delta if delta<=CHECKPOINT+12 else 0)
        self.last=now
        tmp=self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.state,separators=(',',':')))
        os.replace(tmp,self.path)

    def notify(self,line):
        try:
            new=apply_event(self.state['active'],line)
        except (ValueError,KeyError,TypeError):
            self.sync=True
            return
        if new!=self.state['active']:
            self.commit(new)

    def listen(self,feed):
        feed.run('servernotifyregister event=server')
        feed.run('servernotifyregister event=channel id=0')
        self.commit(snapshot(feed.run('clientlist')))
        feed.on_notify=self.notify
        print('Tracking voice channel changes',flush=True)
        while True:
            deadline=time.monotonic()+CHECKPOINT
            while not self.sync and time.monotonic()<deadline:
                try:
                    list(feed.read(max(.01,deadline-time.monotonic())))
                except socket.timeout:
                    break
            self.sync=False
            # Recover missed notifications and bound lost time after a crash.
            rows=feed.run('clientlist')
            self.commit(snapshot(rows))

if __name__=='__main__':
    import roles
    from live import Feed
    from query_pace import paced
    paced(roles.connect)
    try:
        Tracker().listen(Feed(roles.ch))
    finally:
        roles.ssh.close()

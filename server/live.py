"""One outbound-only socket reader for server activity and all viewer tabs."""
import json
import socket
import select
import sqlite3
import time

import api
from query_pace import paced
from timeline import Timelines
from activity import Activity, RecentActivity, seed_connections
import roster
import group_badges
from profiles import profiles
from history import history, LOGS, STATE


def changed(line, active):
    kind, _, raw=line.partition(b' ')
    if kind.startswith(b'notifychannel') or kind==b'notifyserveredited':
        return True
    for part in raw.split(b'|'):
        fields=dict(item.split(b'=',1) for item in part.split() if b'=' in item)
        if kind==b'notifycliententerview' and fields.get(b'client_type')!=b'1':
            return True
        if kind in (b'notifyclientleftview',b'notifyclientmoved',b'notifyclientupdated') and fields.get(b'clid') in active:
            return True
    return False


class Feed:
    def __init__(self,ch):
        self.ch=ch
        self.active=set()
        self.on_notify=None
        self.dirty=False
        self.channels_dirty=False
        self.closed=select.poll()
        self.closed.register(1,select.POLLHUP|select.POLLERR|select.POLLRDHUP)
        self.tail=b''

    def read(self,timeout):
        self.ch.settimeout(max(.001,timeout))
        packet=self.ch.recv(65536)
        if not packet:
            raise EOFError('Query closed')
        lines=(self.tail+packet).split(b'\n')
        self.tail=lines.pop()
        if len(self.tail)>4194304:
            raise ValueError('Incomplete query response')
        for raw in lines:
            line=raw.strip(b'\r')
            if line.startswith(b'notify'):
                if self.on_notify:
                    self.on_notify(line)
                self.channels_dirty |= line.startswith(b'notifychannel')
                self.dirty |= changed(line,self.active)
            elif line:
                yield line

    def run(self,cmd):
        self.ch.settimeout(4)
        paced(self.ch.sendall,cmd.encode()+b'\n')
        deadline=time.monotonic()+4
        result=[]
        done=False
        while not done:
            if time.monotonic()>=deadline:
                raise TimeoutError()
            for line in self.read(deadline-time.monotonic()):
                if line.startswith(b'error '):
                    if line.split()[1] not in (b'id=0',b'id=1281'):
                        raise RuntimeError('Query failed: '+cmd.split()[0])
                    done=True
                else:
                    for row in line.decode().split('|'):
                        result.append(dict(x.split('=',1) for x in row.split() if '=' in x))
        return result

    def wait(self,deadline):
        while not self.dirty and time.monotonic()<deadline:
            if self.closed.poll(0):
                raise BrokenPipeError()
            try:
                list(self.read(min(1,deadline-time.monotonic())))
            except socket.timeout:
                continue


def signature(rows):
    return sorted((r['clid'],r['client_database_id'],r.get('session'),r['cid'],r['client_nickname'],roster.status(r),
                   roster.country_code(r),r.get('client_channel_group_id',''),r.get('client_servergroups','')) for r in rows)


def serialize_snapshot(rooms):
    # json.dumps escapes non-ASCII characters, so each character uses one byte.
    # Include the newline added by print in the reader's line budget.
    line=json.dumps(rooms,separators=(',',':'))
    if len(line)+1<=api.LIMIT:
        return line
    # Preserve the live viewer if optional match references outgrow the socket frame.
    # Empty lists already take fewer bytes than null and need no substitution.
    reduced={ref:dict(p,ranked=None) if p.get('ranked') else p
             for ref,p in rooms[0]['profiles'].items()}
    return json.dumps([dict(rooms[0],profiles=reduced),*rooms[1:]],separators=(',',':'))


class LatencyRoster:
    """One-way, private session map. Unavailable latency must never stall the viewer."""
    def __init__(self):
        self.stream = None
        self.targets = {}

    def publish(self, active):
        self.targets = {s: ip for s, ip in self.targets.items() if s in active}
        try:
            if self.stream is None:
                self.stream = socket.socket(socket.AF_UNIX)
                self.stream.settimeout(.02)
                self.stream.connect('/run/lounge-latency.sock')
            self.stream.sendall(json.dumps(self.targets).encode() + b'\n')
        except OSError:
            self.close()

    def close(self):
        if self.stream is not None:
            self.stream.close()
            self.stream = None


def serve(feed, recent=None, latency=None):
    feed.run('servernotifyregister event=server')
    feed.run('servernotifyregister event=channel id=0')
    activity=Activity()
    timelines=Timelines()
    sessions=roster.Sessions()
    def notify(line):
        activity.notify(line)
        sessions.notify(line)
        if latency and line.startswith(b'notifyclientleftview '):
            latency.publish({ref for _,ref in sessions.active.values()})
    feed.on_notify=notify
    descs={}
    last=None
    full=0
    tick=0
    extras={}
    refs={}
    list_refs={}
    detail_index=0
    while True:
        feed.wait(tick)
        now=time.monotonic()
        event=feed.dirty
        feed.dirty=False
        clients=[r for r in feed.run('clientlist -voice -times -away -groups -ip -country') if r.get('client_type')=='0']
        sessions.assign(clients)
        # Use the current roster, never a cached clientinfo address or browser input.
        addresses={r['session']:r.pop('connection_client_ip',None) for r in clients}
        if latency:
            latency.targets=addresses
            latency.publish(set(addresses) if not feed.dirty else set())
        feed.active={r['clid'].encode() for r in clients}
        # Refresh channel metadata and counters independently of presence.
        complete=now>=full
        if complete or getattr(feed,'channels_dirty',False):
            feed.channels_dirty=False
            channels=feed.run('channellist -icon -flags')
            try:
                descs=roster.descriptions()
            except sqlite3.Error:
                pass  # A busy database does not mean all descriptions were cleared.
        if complete:
            stats=roster.server_stats(feed.run('serverinfo')[0])
            groups=group_badges.catalog(feed.run('servergrouplist'),feed.run('channelgrouplist'),channels)
            full=now+15
        current={}
        selected=detail_index%len(clients) if clients else None
        for index,r in enumerate(clients):
            key=r['session']
            extra=extras.get(key,{})
            # One detail request per rotation, even on a full refresh or mass join.
            if index==selected:
                detail=feed.run('clientinfo clid=%d'%int(r['clid']))
                if not detail or detail[0].get('client_database_id')!=r['client_database_id']:
                    feed.dirty=True
                    continue
                extra={k:v for k,v in detail[0].items() if (k.startswith('connection_') and k!='connection_client_ip') or k=='client_outputonly_muted'}
            current[key]=extra
            r.update(extra)
            if 'client_lastconnected' in r and (not complete or index!=selected):
                r.pop('connection_connected_time',None)
        detail_index+=1
        extras=current
        tick=min(full,now+1.25) if clients else full
        if feed.dirty:
            continue
        state=signature(clients)
        if state==last and not complete and not event:
            continue
        known={c['cid'] for c in channels}
        if any(r['cid'] not in known for r in clients):
            feed.channels_dirty=True
            feed.dirty=True
            continue
        for client in clients:
            client['badges']=group_badges.for_client(client,groups)
        try:
            profiles_by_ref=profiles(clients,channels,refs,list_refs=list_refs)
        except (OSError,sqlite3.Error,KeyError,ValueError,TypeError):
            profiles_by_ref={}
            list_refs.clear()
            for client in clients:
                client.pop('profile',None)
        rooms=roster.public(channels,clients,descs)
        events=activity.update(clients,channels,rooms)
        if recent is not None:
            recent.append(events)
            if last is None:
                events=list(recent.lines)
        rooms[0]['activity']=events
        rooms[0]['server']=stats
        rooms[0]['profiles']=profiles_by_ref
        try:
            rooms[0]['history']=history(roster.DB,clients,list_refs,timelines=timelines,profiles=profiles_by_ref)
        except (OSError,sqlite3.Error,ValueError,KeyError):
            pass
        print(serialize_snapshot(rooms),flush=True)
        last=state


if __name__=='__main__':
    import roles
    def seed():
        try:
            return seed_connections(LOGS,roster.DB)
        except (OSError,sqlite3.Error):
            return []
    recent=RecentActivity(STATE.with_name('activity.json'),seed)
    paced(roles.connect)
    latency=LatencyRoster()
    try:
        serve(Feed(roles.ch),recent,latency)
    except BrokenPipeError:
        import os
        os._exit(0)
    finally:
        latency.close()
        roles.ssh.close()

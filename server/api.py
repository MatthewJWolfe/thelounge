"""Loopback only. A single reader feeds both snapshots and browser streams."""
from collections import defaultdict, deque
from datetime import date, timedelta
import json
import socket
import re
import threading
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

LIMIT=4194304


def split_snapshot(raw, pingable=None):
    rooms=json.loads(raw)
    if not isinstance(rooms,list) or not rooms:
        raise ValueError('Empty snapshot')
    activity=rooms[0].pop('activity',[])
    history=rooms[0].pop('history',None)
    profiles=rooms[0].pop('profiles',{})
    if pingable is not None:
        pingable.update(d['session'] for r in rooms for d in r.get('details',[])
                        if d.get('session') and d.get('ping') is None)
    return (json.dumps(rooms,separators=(',',':')).encode(),
            json.dumps(history).encode() if isinstance(history,list) else None,profiles,activity)


def community_history(history, profiles):
    """Count only Client List identities. Live profile aliases are not extra users."""
    if history is None:
        return None
    totals = defaultdict(lambda: [0, 0])
    present = defaultdict(set)
    timed = total = 0
    today = None
    for row in json.loads(history):
        ref = row.get('profile')
        series = profiles.get(ref, {}).get('timeline')
        if not series:
            return None  # A partial snapshot would understate the community totals.
        today = date.fromisoformat(series['today'])
        timed += series['timed']
        total += series['total']
        for stamp, joins, seconds in series['days']:
            totals[stamp][0] += joins
            totals[stamp][1] += seconds
            # A daily record also covers sessions continuing past midnight.
            present[date.fromisoformat(stamp)].add(ref)

    # Distinct users are non-additive. Count the union separately for each
    # bar and each visible page, keeping every identity inside the service.
    users = {}
    for period, size in [('day', 7), ('week', 8), ('month', 12), ('year', 5)]:
        bars, pages = defaultdict(set), defaultdict(set)
        for d, refs in present.items():
            if period == 'day':
                start, age = d, (today - d).days
            elif period == 'week':
                start = d - timedelta(days=d.weekday())
                age = (today - start).days // 7
            elif period == 'month':
                start = d.replace(day=1)
                age = (today.year - d.year)*12 + today.month - d.month
            else:
                start, age = d.replace(month=1, day=1), today.year - d.year
            bars[start.isoformat()].update(refs)
            pages[age // size].update(refs)
        users[period] = dict(size=size, bars={k: len(v) for k, v in bars.items()},
                             pages={k: len(v) for k, v in pages.items()})
    return json.dumps(dict(today=today.isoformat() if today else None, total=total,
                           timed=timed, users=users,
                           days=[[k, *v] for k, v in sorted(totals.items())]),
                      separators=(',', ':')).encode()


class Hub:
    def __init__(self):
        self.condition=threading.Condition()
        self.profiles={}
        self.pingable=set()
        self.version=0
        self.activity=deque(maxlen=40)
        self.data=self.history=None
        self.baseline=0
        self.chart_lock=threading.Lock()
        self.chart_version=-1
        self.chart=None

    def community(self):
        # Compute once on demand per snapshot, without holding the stream lock.
        with self.chart_lock:
            with self.condition:
                if self.data is None:
                    return None
                version,history,profiles=self.version,self.history,self.profiles
            if self.chart_version!=version:
                self.chart=community_history(history,profiles)
                self.chart_version=version
            return self.chart

    def get(self,previous=0,ref=None):
        with self.condition:
            self.condition.wait_for(lambda:self.version!=previous and self.data is not None,10)
            if ref:
                return self.profiles.get(ref) if self.data else None
            reset=previous==0 or previous<self.baseline
            events=[line for version,line in self.activity if reset or version>previous]
            return self.version,self.data,self.history,events,reset

    def read(self):
        delay=2
        while True:
            try:
                with socket.socket(socket.AF_UNIX) as s:
                    s.settimeout(22)
                    s.connect('/run/lounge-reader.sock')
                    first=True
                    with s.makefile('rb') as stream:
                        while True:
                            line=stream.readline(LIMIT)
                            if not line.endswith(b'\n'):
                                raise EOFError()
                            pingable=set()
                            data,history,profiles,activity=split_snapshot(line,pingable)
                            delay=2
                            with self.condition:
                                if first:
                                    self.activity.clear()
                                    self.baseline=self.version+1
                                    first=False
                                self.profiles=profiles
                                self.pingable=pingable
                                self.data,self.history=data,history
                                self.version+=1
                                self.activity.extend((self.version,event) for event in activity)
                                self.condition.notify_all()
            except (OSError,EOFError,ValueError,TypeError,AttributeError):
                with self.condition:
                    self.data=self.history=None
                    self.pingable=set()
                time.sleep(delay)
                delay=min(60,delay*2)


hub=Hub()
streams=threading.BoundedSemaphore(128)
ping_slots=threading.BoundedSemaphore(24)


def client_latency(session):
    # Only the unprivileged worker can send an echo. The API has no client IPs.
    if session not in hub.pingable or not ping_slots.acquire(False):
        return None
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(2.5)
            s.connect('/run/lounge-latency.sock')
            s.sendall(session.encode('ascii'))
            with s.makefile('rb') as stream:
                ms=json.loads(stream.readline(32))
            if type(ms) in (float,int) and 0<=ms<=1000 and session in hub.pingable:
                return ms
    except (OSError,ValueError):
        pass
    finally:
        ping_slots.release()
    return None


class API(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        if self.path!='/api/channels?ping=1':
            return self.send_error(404)
        host=self.headers.get('Host','').lower()
        if (host not in ('thelounge.to','ts.thelounge.to') or self.headers.get('Origin')!='https://'+host
                or self.headers.get('Sec-Fetch-Site','same-origin')!='same-origin'):
            return self.send_error(403)
        if (self.headers.get_all('Content-Length')!=['32'] or 'Transfer-Encoding' in self.headers
                or self.headers.get('Content-Type')!='text/plain'):
            return self.send_error(400)
        self.connection.settimeout(2)
        try:
            token=self.rfile.read(32)
        except OSError:
            return self.send_error(408)
        if not re.fullmatch(rb'[0-9a-f]{32}',token):
            return self.send_error(400)
        ms=client_latency(token.decode('ascii'))
        return self.reply(json.dumps(dict(ms=ms)).encode())

    def events(self):
        if not streams.acquire(False):
            self.send_error(503)
            return
        try:
            self.connection.settimeout(10)
            self.send_response(200)
            self.send_header('Content-Type','text/event-stream')
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(b'retry: 2500\n\n')
            last=0
            while True:
                version,data,_,events,reset=hub.get(last)
                if not data:
                    self.wfile.write(b'event: unavailable\ndata: {}\n\n')
                    return
                if version!=last:
                    self.wfile.write(b'data: '+data+b'\n\n')
                    if reset or events:
                        kind=b"recent" if reset else b"activity"
                        self.wfile.write(b'event: '+kind+b'\ndata: '+json.dumps(events).encode()+b'\n\n')
                    last=version
                else:
                    self.wfile.write(b': keepalive\n\n')
                self.wfile.flush()
        except OSError:
            pass
        finally:
            streams.release()

    def do_GET(self):
        if self.path=='/api/channels?community=1':
            return self.reply(hub.community())
        if self.path=='/api/channels?events=1':
            return self.events()
        match=re.fullmatch(r'/api/channels\?stats=([0-9a-f]{24})',self.path)
        if match:
            profile=hub.get(ref=match[1])
            return self.reply(json.dumps(profile).encode() if profile else None)
        if self.path not in ('/api/channels','/api/channels?clients=1','/api/channels?activity=1'):
            self.send_error(404)
            return
        if self.path.endswith("?activity=1"):
            with hub.condition:
                events=[event for _,event in hub.activity]
            return self.reply(json.dumps(events).encode())
        _,data,history,_,_=hub.get()
        payload=history if '?' in self.path else data
        self.reply(payload)

    def reply(self,payload):
        body=payload or b'{}'
        self.send_response(200 if payload else 503)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__=='__main__':
    # Stay subscribed even if no browser is open.
    threading.Thread(target=hub.read,daemon=True).start()
    ThreadingHTTPServer.request_queue_size=64
    ThreadingHTTPServer(('127.0.0.1',17482),API).serve_forever()

"""Loopback only. A single reader feeds both snapshots and browser streams."""
from collections import deque
import json
import socket
import re
import threading
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

LIMIT=4194304


def split_snapshot(raw):
    rooms=json.loads(raw)
    if not isinstance(rooms,list) or not rooms:
        raise ValueError('Empty snapshot')
    activity=rooms[0].pop('activity',[])
    history=rooms[0].pop('history',None)
    profiles=rooms[0].pop('profiles',{})
    return (json.dumps(rooms,separators=(',',':')).encode(),
            json.dumps(history).encode() if isinstance(history,list) else None,profiles,activity)


class Hub:
    def __init__(self):
        self.condition=threading.Condition()
        self.profiles={}
        self.version=0
        self.activity=deque(maxlen=40)
        self.data=self.history=None
        self.baseline=0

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
                            data,history,profiles,activity=split_snapshot(line)
                            delay=2
                            with self.condition:
                                if first:
                                    self.activity.clear()
                                    self.baseline=self.version+1
                                    first=False
                                self.profiles=profiles
                                self.data,self.history=data,history
                                self.version+=1
                                self.activity.extend((self.version,event) for event in activity)
                                self.condition.notify_all()
            except (OSError,EOFError,ValueError,TypeError,AttributeError):
                with self.condition:
                    self.data=self.history=None
                time.sleep(delay)
                delay=min(60,delay*2)


hub=Hub()
streams=threading.BoundedSemaphore(128)


class API(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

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

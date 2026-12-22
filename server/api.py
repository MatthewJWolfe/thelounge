"""Loopback only. Serialize refreshes, never serve stale presence on failure."""
import json, socket, time
from http.server import HTTPServer, BaseHTTPRequestHandler

class API(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        if self.path not in ('/api/channels','/api/channels?clients=1'):
            self.send_error(404)
            return
        if time.monotonic()>=self.server.expires:
            self.server.data=None
            self.server.history=None
            try:
                with socket.socket(socket.AF_UNIX) as s:
                    s.settimeout(9)
                    s.connect('/run/lounge-reader.sock')
                    with s.makefile('rb') as stream:
                        data=stream.read(4194304)
                rooms=json.loads(data)
                if isinstance(rooms,list) and rooms:
                    history=rooms[0].pop('history',None)
                    if isinstance(history,list):
                        self.server.history=json.dumps(history).encode()
                    self.server.data=json.dumps(rooms).encode()
            except (OSError,ValueError):
                pass
            self.server.expires=time.monotonic()+8
        payload=self.server.history if '?' in self.path else self.server.data
        body=payload or b'{}'
        self.send_response(200 if payload else 503)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

HTTPServer.request_queue_size=64
server=HTTPServer(('127.0.0.1',17482),API)
server.expires=0
server.serve_forever()

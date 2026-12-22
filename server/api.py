"""Loopback only. Serialize refreshes, never serve stale presence on failure."""
import json, socket, time
from http.server import HTTPServer, BaseHTTPRequestHandler

class API(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        if self.path!='/api/channels':
            self.send_error(404)
            return
        if time.monotonic()>=self.server.expires:
            self.server.data=None
            try:
                with socket.socket(socket.AF_UNIX) as s:
                    s.settimeout(9)
                    s.connect('/run/lounge-reader.sock')
                    with s.makefile('rb') as stream:
                        data=stream.read(524288)
                if isinstance(json.loads(data),list):
                    self.server.data=data
            except (OSError,ValueError):
                pass
            self.server.expires=time.monotonic()+8
        body=self.server.data or b'{}'
        self.send_response(200 if self.server.data else 503)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

HTTPServer.request_queue_size=64
server=HTTPServer(('127.0.0.1',17482),API)
server.expires=0
server.serve_forever()

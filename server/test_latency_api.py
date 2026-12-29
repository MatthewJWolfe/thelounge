"""Offline HTTP and local socket boundary checks for Connection Info."""
import asyncio
from email.message import Message
from io import BytesIO
import json
import struct
import unittest
from unittest.mock import Mock, patch

import api
import latency
import live

SESSION = 'a' * 32
HOST = 'thelounge.to'
PATH = '/api/channels?ping=1'


class RequestTests(unittest.TestCase):
    def request(self, token=SESSION, path=PATH, **headers):
        req = api.API.__new__(api.API)
        req.headers = Message()
        for k,v in {'Host':HOST, 'Origin':'https://'+HOST, 'Content-Type':'text/plain',
                    'Content-Length':str(len(token)), **headers}.items():
            req.headers[k] = v
        req.path = path
        req.connection = Mock()
        req.rfile = BytesIO(token.encode())
        req.reply = json.loads
        req.send_error = lambda code:code
        return req.do_POST()

    @patch('api.client_latency',return_value=12.4)
    def test_only_same_origin_posts_with_exact_session_token(self, measure):
        self.assertEqual(self.request(path=PATH+'&ip=9'),404)
        self.assertEqual(self.request(token='1.2.3.4'),400)
        self.assertEqual(self.request(token='x'*32),400)
        self.assertEqual(self.request(**{'Transfer-Encoding':'chunked'}),400)
        self.assertEqual(self.request(**{'Content-Type':'application/json'}),400)
        self.assertEqual(self.request(Origin='https://other.example'),403)
        self.assertEqual(self.request(**{'Sec-Fetch-Site':'cross-site'}),403)
        measure.assert_not_called()
        self.assertEqual(self.request(),{'ms':12.4})
        measure.assert_called_once_with(SESSION)

    @patch('api.socket.socket')
    def test_only_current_sessions_without_native_ping_and_only_numeric_replies(self, connect):
        eligible = set()
        roster = [{'details':[{'session':SESSION,'ping':None},{'session':'b'*32,'ping':0}]}]
        api.split_snapshot(json.dumps(roster),eligible)
        self.assertEqual(eligible,{SESSION})
        sock = connect.return_value.__enter__.return_value
        stream = sock.makefile.return_value.__enter__.return_value
        with patch.object(api.hub,'pingable',eligible):
            self.assertEqual(self.request('b'*32),{'ms':None})
            self.assertEqual(self.request('c'*32),{'ms':None})
            connect.assert_not_called()
            for result, expected in [(b'0',0),(b'17.6',17.6),(b'null',None),
                                     (b'"1.2.3.4"',None),(b'bad',None),(b'-1',None)]:
                stream.readline.return_value = result
                self.assertEqual(self.request(),{'ms':expected})
            sock.sendall.assert_called_with(SESSION.encode())
            sock.connect.side_effect = ConnectionRefusedError
            self.assertEqual(self.request(),{'ms':None})

    @patch('live.socket.socket')
    def test_local_reader_removes_departed_sessions_and_recovers(self, connect):
        source = live.LatencyRoster()
        source.targets = {SESSION:'192.0.2.1','b'*32:'192.0.2.2'}
        source.publish({SESSION})
        self.assertEqual(json.loads(connect.return_value.sendall.call_args.args[0]),{SESSION:'192.0.2.1'})
        connect.return_value.sendall.side_effect = BrokenPipeError
        source.publish(set())
        self.assertIsNone(source.stream)
        connect.return_value.sendall.side_effect = None
        source.publish(set())
        connect.return_value.sendall.assert_called_with(b'{}\n')
        source.close()


class BoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_trusted_reader_sets_targets_and_only_viewer_triggers_measurement(self):
        worker = latency.Worker()
        worker.meter.sample = Mock(return_value=13)
        def channel(uid):
            reader, writer = asyncio.StreamReader(), Mock()
            writer.get_extra_info.return_value.getsockopt.return_value = struct.pack('3i',7,uid,1)
            async def drain():
                pass
            writer.drain = drain
            return reader,writer
        async def view(payload):
            reader,writer = channel(997)
            reader.feed_data(payload)
            reader.feed_eof()
            await worker.handle(reader,writer)
            return writer.write
        frame = json.dumps({SESSION:'93.184.216.34'}).encode()+b'\n'
        (await view(frame)).assert_not_called()
        self.assertFalse(worker.meter.targets)
        reader,writer = channel(0)
        reader.feed_data(frame)
        task = asyncio.create_task(worker.handle(reader,writer))
        for _ in range(10):
            if worker.meter.targets:
                break
            await asyncio.sleep(0)
        self.assertIn(SESSION,worker.meter.targets)
        worker.meter.sample.assert_not_called()
        response = await view(SESSION.encode())
        self.assertEqual(json.loads(response.call_args.args[0]),13)
        reader.feed_eof()
        await task
        self.assertFalse(worker.meter.targets)
        self.assertIsNone(json.loads((await view(SESSION.encode())).call_args.args[0]))
        worker.meter.sample.assert_called_once()

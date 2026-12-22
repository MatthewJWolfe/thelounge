import socket
import unittest
from join_events import JoinChannel,watch

VOICE=b'notifycliententerview clid=3 client_type=0 reasonid=0\n\r'
QUERY=b'notifycliententerview clid=4 client_type=1 reasonid=0\n\r'
OK=b'error id=0 msg=ok\n\r'


class Stream:
    def __init__(self,*parts):
        self.parts=list(parts)
        self.sent=[]
    def sendall(self,data):
        self.sent.append(data)
    def settimeout(self,seconds):
        pass
    def recv(self,n):
        if not self.parts:
            return b''
        part=self.parts.pop(0)
        if isinstance(part,Exception):
            raise part
        return part


class JoinTests(unittest.TestCase):
    def test_fragmented_and_concurrent(self):
        raw=Stream(b'clid=5\n\r'+VOICE[:11],VOICE[11:]+OK+VOICE[:10],VOICE[10:])
        ch=JoinChannel(raw)
        self.assertEqual(ch.recv(65536),b'clid=5\n')
        self.assertEqual(ch.recv(65536),OK[:-1])
        ch.wait(self.fail)
        self.assertFalse(ch.pending)
        ch.wait(self.fail)
        self.assertFalse(ch.pending)

    def test_idle_and_nonvoice(self):
        raw=Stream(QUERY+b'notifyclientleftview clid=2\n\r',socket.timeout(),VOICE+VOICE)
        ch=JoinChannel(raw)
        sent=[]
        ch.wait(sent.append)
        self.assertEqual(sent,['whoami'])
        with self.assertRaises(EOFError):
            ch.wait(self.fail)

    def test_subscribe_then_catch_up(self):
        calls=[]
        class Query:
            ch=Stream(QUERY,VOICE)
            def connect(self):
                self.ssh=self
            def run(self,cmd):
                calls.append(cmd)
            def close(self):
                calls.append('close')
        with self.assertRaises(EOFError):
            watch(Query(),lambda:calls.append('scan'))
        self.assertEqual(calls,['servernotifyregister event=server','scan','scan','close'])

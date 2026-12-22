import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import query_pace
import live
from join_events import JoinChannel
from api import Hub


class PacingTests(unittest.TestCase):
    def test_competing_senders_share_one_limit(self):
        self.assertGreater(query_pace.INTERVAL*9, 3)
        barrier=threading.Barrier(4)
        times=[]
        def worker():
            barrier.wait()
            for _ in range(3):
                query_pace.paced(lambda:times.append(time.monotonic()))
        with patch.object(query_pace,'INTERVAL',0.02),ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _:worker(),range(4)))
        self.assertEqual(len(times),12)
        self.assertTrue(all(b-a>=.019 for a,b in zip(times,times[1:])))

    def test_failed_send_still_uses_its_slot(self):
        with patch('query_pace.time.sleep') as delay:
            with self.assertRaises(TimeoutError):
                query_pace.paced(lambda: (_ for _ in ()).throw(TimeoutError()))
            delay.assert_called_once_with(query_pace.INTERVAL)

    def test_both_command_paths_are_paced(self):
        class Stream:
            def settimeout(self,t): pass
            def sendall(self,data): pass
            def recv(self,n): return b'error id=0 msg=ok\n'
        with patch('query_pace.time.sleep') as delay:
            live.Feed(Stream()).run('clientlist')
            JoinChannel(Stream()).sendall(b'whoami\n')
            self.assertEqual(delay.call_count,2)

    def test_repeated_reader_failures_back_off(self):
        class Stop(Exception): pass
        delays=[]
        def sleep(seconds):
            delays.append(seconds)
            if len(delays)==7: raise Stop
        with patch('api.socket.socket',side_effect=ConnectionRefusedError),patch('api.time.sleep',sleep):
            with self.assertRaises(Stop): Hub().read()
        self.assertEqual(delays,[2,4,8,16,32,60,60])

    def test_full_refresh_does_not_burst_per_user(self):
        requests=[]
        class Roster:
            step=0
            def wait(self,deadline):
                if self.step==3: raise EOFError
                self.step+=1
                self.dirty=False
            def run(self,cmd):
                requests.append(cmd)
                if cmd.startswith('channellist'): return [dict(cid='1',channel_name='Lobby')]
                if cmd=='serverinfo': return [{}]
                if cmd.startswith('clientlist'):
                    return [dict(client_type='0',client_database_id=str(i),clid=str(i),cid='1',
                           client_nickname='Test'+str(i)) for i in range(25)]
                if cmd.startswith('clientinfo'):return [dict(client_database_id=cmd.split('=')[1])]
                return []
        with patch('live.time.monotonic',side_effect=[1,17,34]),patch('live.history',return_value=[]),patch('live.profiles',return_value={}),patch('roster.descriptions',return_value={}),patch('builtins.print'):
            with self.assertRaises(EOFError):live.serve(Roster())
        self.assertEqual([r for r in requests if r.startswith('clientinfo')],['clientinfo clid=0','clientinfo clid=1','clientinfo clid=2'])

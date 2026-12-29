import json
import unittest
from api import split_snapshot
from live import changed,Feed,signature,serve,serialize_snapshot
from unittest.mock import patch

class LiveTest(unittest.TestCase):
    def test_events(self):
        for line in [b'notifycliententerview client_type=0 clid=22',
                     b'notifyclientleftview reasonid=3 clid=7',
                     b'notifyclientmoved ctid=9 clid=8|clid=7',
                     b'notifyclientupdated clid=7 client_input_muted=1',
                     b'notifychanneledited cid=6']:
            self.assertTrue(changed(line,{b'7'}))
        self.assertFalse(changed(b'notifycliententerview clid=8 client_type=1',{b'7'}))
        self.assertFalse(changed(b'notifyclientleftview clid=8',{b'7'}))

    def test_stream_private(self):
        data,h,profiles,events=split_snapshot(b'[{"name":"Lobby","profiles":{"ref":{"peers":["private"]}},"history":[{"nickname":"offline"}]}]')
        self.assertEqual(events,[])
        self.assertNotIn(b'offline',data)
        self.assertNotIn(b'private',data)
        self.assertNotIn(b'private',h)
        self.assertIn('ref',profiles)
        self.assertEqual(json.loads(h),[dict(nickname='offline')])

    def test_country_changes_refresh_the_live_session(self):
        row=dict(clid='1',client_database_id='1',cid='1',client_nickname='A')
        us=signature([dict(row,client_country='US')])
        self.assertEqual(us,signature([dict(row,client_country='us')]))
        self.assertNotEqual(us,signature([dict(row,client_country='CA')]))
        self.assertNotEqual(us,signature([row]))
        self.assertEqual(signature([row]),signature([dict(row,client_country='ZZ')]))

    def test_ranked_references_respect_snapshot_newline_budget(self):
        player=dict(ranked=[[9,1,0],[10,0,2]],rankedCount=2,timeline={'days':[]})
        profiles=dict(live=player,offline=player,unranked=dict(ranked=[],rankedCount=2))
        rooms=[dict(name='Café',profiles=profiles,history=[{'profile':'offline'}],
                    activity=[[1,'connected']]),dict(name='Lobby')]
        original=json.dumps(rooms,separators=(',',':'))
        size=len(original.encode())+1
        with patch('api.LIMIT',size):
            self.assertEqual(serialize_snapshot(rooms),original)
        with patch('api.LIMIT',size-1):
            line=serialize_snapshot(rooms)
            self.assertLessEqual(len(line.encode())+1,size-1)
            expected=json.loads(original)
            for ref in ('live','offline'):
                expected[0]['profiles'][ref]['ranked']=None
            self.assertEqual(json.loads(line),expected)
        self.assertEqual(serialize_snapshot(rooms),original)

    def test_interleaved(self):
        class Wire:
            parts=[b'notifyclientent', b'erview client_type=0 clid=17\n\rfoo=yes\n\rerror id=0 msg=ok\n\r']
            def settimeout(self,t):pass
            def sendall(self,b):pass
            def recv(self,n):return self.parts.pop(0)
        feed=Feed(Wire())
        self.assertEqual(feed.run('whoami'),[{'foo':'yes'}])
        self.assertTrue(feed.dirty)

    def test_end_to_end_presence(self):
        snapshots=[]
        class Fake:
            step=-1
            def wait(self,deadline):
                self.step+=1
                if self.step==6:raise EOFError()
                self.dirty=self.step in (1,2,5)
            def run(self,cmd):
                if cmd.startswith('servernotify'):return []
                if cmd=='servergrouplist':return [dict(type='1',sgid='10',name='Member')]
                if cmd=='channelgrouplist':return [dict(type='1',cgid='5',name='Channel Admin')]
                if cmd=='serverinfo':return [{}]
                if cmd.startswith('channellist'):
                    return [dict(cid=str(i),channel_name=str(i)) for i in (1,2)]
                if cmd.startswith('clientinfo'):return [dict(client_database_id='4')]
                if self.step in (0,5):return []
                return [dict(client_type='0',clid='15',client_database_id='4',cid='1' if self.step==1 else '2',
                    client_nickname='Tester',client_servergroups='10',client_channel_group_id='5' if self.step==1 else '8',client_input_muted=str(int(self.step>=3)),
                    client_output_muted=str(int(self.step>=4)))]
        with patch('roster.descriptions',return_value={}),patch('live.history',return_value=[]),patch('builtins.print',side_effect=lambda x,**kw:snapshots.append(json.loads(x))):
            with self.assertRaises(EOFError):serve(Fake())
        self.assertEqual([[d['state'] for r in rooms for d in r['details']] for rooms in snapshots],
                         [[],['active'],['active'],['muted'],['deafened'],[]])
        messages=[[entry[1] for entry in rooms[0]['activity']] for rooms in snapshots]
        self.assertEqual(messages[0],[])
        self.assertEqual(messages[1],['“Tester” connected to “1”.'])
        self.assertEqual(messages[2],['“Tester” moved from “1” to “2”.'])
        self.assertEqual(messages[3],['“Tester” muted.'])
        self.assertEqual(messages[4],['“Tester” deafened.'])
        self.assertIn('disconnected',messages[5][0])
        self.assertEqual(snapshots[1][0]['users'],['Tester'])
        self.assertEqual(snapshots[2][1]['users'],['Tester'])
        self.assertEqual([b['name'] for b in snapshots[1][0]['details'][0]['badges']],['Channel Admin','Member'])
        self.assertEqual([b['name'] for b in snapshots[2][1]['details'][0]['badges']],['Member'])

    def test_live_sessions_without_profiles(self):
        snapshots=[]
        class Fake:
            step=-1
            def wait(self,deadline):
                self.step+=1
                if self.step==6:raise EOFError()
                self.dirty=False
                if self.step==5:
                    self.on_notify(b'notifyclientleftview clid=32')
                    self.dirty=True
            def run(self,cmd):
                if cmd.startswith('servernotify') or cmd.endswith('grouplist'):return []
                if cmd=='serverinfo':return [{}]
                if cmd.startswith('channellist'):
                    return [dict(cid='1',channel_name='Lobby'),dict(cid='2',channel_name='Den')]
                if cmd.startswith('clientinfo'):
                    return [dict(client_database_id='74001',connection_ping='12' if cmd.endswith('31') else '95',
                                 connection_server2client_packetloss_total='0' if cmd.endswith('31') else '0.015',
                                 connection_client2server_packetloss_total='0.002',
                                 connection_client_ip='192.0.2.1')]
                assert cmd.startswith('clientlist ') and '-country' in cmd.split()
                first=dict(client_type='0',clid='31',client_database_id='74001',cid='1',client_country='ca',
                           client_nickname='Same',client_lastconnected='100',client_unique_identifier='private')
                second=dict(first,clid='32',client_nickname='Renamed' if self.step else 'Same',client_country='US' if self.step<2 else '',
                            cid='2' if self.step else '1',client_lastconnected='101' if self.step>=2 else '100')
                return [first] if self.step==3 else [first,second]
        def capture(line,**kw):
            data,_,profiles,events=split_snapshot(line)
            self.assertFalse(profiles)
            for private in (b'clid',b'client_database_id',b'"74001"',b'private',b'192.0.2.1',b'client_lastconnected',b'client_country'):
                self.assertNotIn(private,data)
            rooms=json.loads(data)
            for room in rooms:
                for detail in room['details']:
                    self.assertNotIn('profile',detail)
                    self.assertNotIn(detail['session'],str(events))
            snapshots.append(rooms)
        with patch('roster.descriptions',return_value={}),patch('live.history',return_value=[]), \
             patch('live.profiles',side_effect=OSError),patch('builtins.print',side_effect=capture):
            with self.assertRaises(EOFError):serve(Fake())
        a,b=snapshots[0][0]['details']
        self.assertEqual((a['country'],b['country']),('CA','US'))
        self.assertRegex(b['session'],r'^[0-9a-f]{32}$')
        self.assertNotEqual(a['session'],b['session'])
        self.assertTrue(all(s[0]['details'][0]['session']==a['session'] for s in snapshots))
        moved=snapshots[1][1]['details'][0]
        self.assertEqual(moved['session'],b['session'])
        self.assertEqual(moved['country'],'US')
        self.assertEqual(moved['ping'],95)
        self.assertEqual(moved['loss'],[1.5,0.2])
        self.assertEqual(a['loss'],[0,0.2])
        # Reused handle, observed absence, then a leave/rejoin between sweeps.
        self.assertEqual(len(snapshots),6)
        self.assertNotIn('country',snapshots[2][1]['details'][0])
        self.assertIsNone(snapshots[2][1]['details'][0]['ping'])
        self.assertEqual(snapshots[2][1]['details'][0]['loss'],[None,None])
        self.assertEqual(len({s[1]['details'][0]['session'] for s in snapshots if s[1]['users']}),4)

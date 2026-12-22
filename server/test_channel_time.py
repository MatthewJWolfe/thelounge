import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import channel_time as ct
from roster import Sessions
from profiles import profiles,public_profile


class ChannelTimeTest(unittest.TestCase):
    def test_moves_overlaps_and_reentry(self):
        state=ct.empty(100)
        def event(at,line):
            active=ct.apply_event(state['active'],line)
            ct.transition(state,active,at,at-state['asOf'])
        event(100,b'notifycliententerview clid=10 client_type=0 client_database_id=1 ctid=5')
        event(102,b'notifycliententerview clid=11 client_type=0 client_database_id=2 ctid=5')
        event(105,b'notifycliententerview clid=12 client_type=0 client_database_id=3 ctid=5')
        event(110,b'notifyclientmoved ctid=7 clid=10|clid=11')
        event(115,b'notifyclientmoved ctid=5 clid=10')
        event(116,b'notifyclientmoved ctid=5 clid=10')
        event(120,b'notifyclientleftview clid=10')
        self.assertEqual(state['rooms']['1'],{'5':[2,15],'7':[1,5]})
        self.assertEqual(state['together']['1'],18)
        self.assertEqual(state['pairs']['1'],{'2':13,'3':10})
        p=public_profile(state,'2',{'5':'Lobby','7':'Den'},{'5'},{'1':'A','3':'B'},False)
        self.assertEqual(p['admins'],['Lobby'])
        self.assertEqual(p['peers'],[dict(nickname='A',seconds=13),dict(nickname='B',seconds=5)])
        self.assertEqual(set(p['peers'][0]),{'nickname','seconds'})

    def test_query_and_duplicate_connections(self):
        self.assertEqual(ct.apply_event({},b'notifycliententerview clid=3 client_type=1'),{})
        state=ct.empty(0)
        ct.transition(state,{'1':['a','4'],'2':['a','4'],'3':['b','4']},0,0)
        ct.advance(state,10)
        self.assertEqual(state['rooms']['a']['4'],[1,10])
        self.assertEqual(state['pairs'],{'a':{'b':10}})

    def test_checkpoint_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.json'
            with patch('channel_time.time.monotonic',side_effect=[10,15,110,114]):
                first=ct.Tracker(p)
                active={'1':['2','3']}
                first.commit(active)
                first.commit(active)
                second=ct.Tracker(p)
                second.commit(active)
                second.commit({})
            self.assertEqual(second.state['rooms']['2']['3'],[1,9])

    def test_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'test.db'
            con=sqlite3.connect(db)
            con.executescript("""
            CREATE TABLE clients(server_id,client_id,client_nickname,client_totalconnections);
            INSERT INTO clients VALUES (1,8,'Peer',3);
            CREATE TABLE groups_channel(server_id,group_id,name);
            INSERT INTO groups_channel VALUES(1,5,'Channel Admin'),(1,6,'Guest');
            CREATE TABLE group_channel_to_client(server_id,group_id,id1,id2);
            INSERT INTO group_channel_to_client VALUES(1,5,7,20),(1,6,7,21),(1,5,8,21);
            """)
            con.close()
            p=Path(d)/'state'
            state=ct.empty(10)
            ct.transition(state,{'1':['7','21'],'2':['8','21']},10,0)
            p.write_text(json.dumps(state))
            people=[dict(clid=str(i),client_type='0',client_database_id=str(i+6),cid='21') for i in [1,2]]
            rooms=[dict(cid='20',channel_name=r'My\sRoom'),dict(cid='21',channel_name='Other')]
            refs={}
            sessions=Sessions()
            def read(t):
                sessions.assign(people)
                with patch('profiles.time.time',return_value=t):
                    result=profiles(people,rooms,refs,p,db)
                return result[people[0]['profile']]
            info=read(21)
            old=people[0]['profile']
            self.assertEqual(info['admins'],['My Room'])
            self.assertEqual(info['peers'],[dict(nickname='Peer',seconds=11)])
            self.assertEqual(info['rooms'][0]['seconds'],11)
            self.assertNotIn('client_database_id',str(info))
            self.assertTrue(read(200)['stale'])
            self.assertEqual(people[0]['profile'],old)
            self.assertNotEqual(people[0]['session'],old)
            sessions.notify(b'notifyclientleftview clid=1')
            read(22)
            self.assertNotEqual(people[0]['profile'],old)
            old=people[0]['profile']
            profiles([],rooms,refs,p,db)
            read(25)
            self.assertNotEqual(old,people[0]['profile'])

    def test_offline_list_references(self):
        # Same nickname on three identities. Only the verified link gets the merged totals.
        import history
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            db=root/'test.db'
            con=sqlite3.connect(db)
            con.executescript("""
            CREATE TABLE clients(server_id,client_id,client_nickname,client_totalconnections);
            INSERT INTO clients VALUES(1,7,'Same',1),(1,8,'Same',2);
            CREATE TABLE groups_channel(server_id,group_id,name);
            INSERT INTO groups_channel VALUES(1,5,'Channel Admin');
            CREATE TABLE group_channel_to_client(server_id,group_id,id1,id2);
            INSERT INTO group_channel_to_client VALUES(1,5,7,20);
            """)
            con.close()
            p=root/'state'
            state=ct.empty(10)
            ct.transition(state,{'1':['7','20'],'2':['8','20']},10,0)
            ct.transition(state,{},32,22)
            p.write_text(json.dumps(state))
            rooms=[dict(cid='20',channel_name='Lobby')]
            person=dict(clid='1',client_type='0',client_database_id='7',cid='20')
            refs,listing={},{}
            profiles([person],rooms,refs,p,db,list_refs=listing)
            first=listing.copy()
            details=profiles([],rooms,refs,p,db,list_refs=listing)
            self.assertEqual(listing,first)
            self.assertNotIn(person['profile'],details)
            self.assertNotEqual(listing['7'],listing['8'])
            self.assertEqual(details[listing['7']]['admins'],['Lobby'])
            self.assertEqual(details[listing['8']]['admins'],[])
            self.assertEqual(details[listing['7']]['peers'],[dict(nickname='Same',seconds=22)])
            self.assertEqual(details[listing['7']]['rooms'][0]['seconds'],22)
            archive=root/'legacy.json'
            links=root/'links.json'
            old=dict(nickname='Same',connections=6,measured=0,seconds=None,
                     online=False,firstConnected=1,lastSeen=2,loginOnly=True)
            archive.write_text(json.dumps({'known':old,'unmatched':old}))
            links.write_text(json.dumps({'verified':'known'}))
            with patch.object(history,'ARCHIVE',archive),patch.object(history,'LINKS',links):
                entries=history.combined([(8,'Same',2,10,10,'other'),(7,'Same',1,10,10,'verified')],{},{},listing)
            self.assertEqual([r['connections'] for r in entries],[2,7,6])
            self.assertEqual(entries[0]['profile'],listing['8'])
            self.assertEqual(entries[1]['profile'],listing['7'])
            self.assertNotIn('profile',entries[2])
            self.assertNotIn('verified',str(entries))
            self.assertNotIn('unmatched',str(entries))

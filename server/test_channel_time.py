import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import channel_time as ct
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
            def read(t):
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
            profiles([],rooms,refs,p,db)
            read(25)
            self.assertNotEqual(old,people[0]['profile'])

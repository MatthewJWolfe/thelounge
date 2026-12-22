import unittest
from roster import public

class RosterTest(unittest.TestCase):
    def test_minimum_public_data(self):
        rooms=[dict(cid='4',channel_name=r'Game\sNight',channel_topic='private')]
        clients=[dict(cid='4',client_type='1',client_nickname='query'),
                 dict(cid='4',client_type='0',client_nickname=r'A\pB',client_database_id='99')]
        self.assertEqual(public(rooms,clients),[dict(name='Game Night',users=['A|B'],heading=False,parent=-1,default=False,icon='')])

    def test_tree(self):
        rows=public([dict(cid='9',channel_name='[cspacer1]___'),
                     dict(cid='5',pid='9',channel_name='Lobby',channel_flag_default='1')],[])
        self.assertTrue(rows[0]['heading'])
        self.assertEqual(rows[0]['name'],'')
        self.assertEqual(rows[1]['parent'],0)
        self.assertTrue(rows[1]['default'])

    def test_empty(self):
        self.assertEqual(public([dict(cid='2',channel_name='Lobby')],[])[0]['users'],[])

    def test_race(self):
        with self.assertRaises(ValueError):
            public([], [dict(cid='2',client_type='0',client_nickname='A')])

if __name__=='__main__':
    unittest.main()

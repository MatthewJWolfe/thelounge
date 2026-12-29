import unittest
from roster import server_stats, public, status, clean, metrics

class RosterTest(unittest.TestCase):
    def test_minimum_public_data(self):
        rooms=[dict(cid='4',channel_name=r'Game\sNight',channel_topic='private')]
        clients=[dict(cid='4',client_type='1',client_nickname='query'),
                 dict(cid='4',client_type='0',client_nickname=r'A\pB',client_database_id='99')]
        self.assertEqual(public(rooms,clients),[dict(name='Game Night',users=['A|B'],heading=False,parent=-1,default=False,icon='',details=[metrics({})],description='')])

    def test_status(self):
        r=dict(client_input_muted='0',client_output_muted='0')
        self.assertEqual(status(r),'active')
        for key,expected in [('client_input_muted','muted'),('client_output_muted','deafened'),('client_away','away')]:
            r[key]='1'
            self.assertEqual(status(r),expected)
        self.assertEqual(status({'client_outputonly_muted':'1'}),'deafened')

    def test_privacy(self):
        image='[img]https://example.org/foo.png[/img]'
        text=clean('192.0.2.1 Pass: example '+image)
        self.assertNotIn('192.0',text)
        self.assertNotIn('Pass',text)
        self.assertIn(image,text)
        m=metrics({'connection_client_ip':'192.0.2.1','client_idle_time':'5000','virtualserver_total_ping':'11'})
        self.assertIsNone(m['ping'])
        self.assertNotIn('average',m)
        self.assertEqual(m['loss'],[None,None])
        self.assertNotIn('192.0',str(m))

    def test_country_uses_only_recognized_server_codes(self):
        for value in ('US','ca','Gb','NA','xk'):
            self.assertEqual(metrics(dict(client_country=value))['country'],value.upper())
        for bad in (None,False,'','ZZ','XX','AA','A1','EU','USA','US ','Uſ','<img>','192.0.2.1'):
            self.assertNotIn('country',metrics(dict(client_country=bad,connection_client_ip='192.0.2.1')))

    def test_network_stats_from_the_selected_session(self):
        m=metrics(dict(connection_ping='12.7',connection_server2client_packetloss_total='0.0125',
                       connection_client2server_packetloss_total='0',connection_packets_sent_total='52',
                       connection_packets_received_total='31',virtualserver_total_ping='125'))
        self.assertEqual(m['ping'],12.7)
        self.assertEqual(m['loss'],[1.25,0])
        self.assertEqual(m['traffic'][0],[52,31])
        for bad in ('nan','inf','-1','unknown',None):
            m=metrics(dict(connection_ping=bad,connection_server2client_packetloss_total=bad,
                           connection_client2server_packetloss_total='1.2'))
            self.assertIsNone(m['ping'])
            self.assertEqual(m['loss'],[None,None])

    def test_tree(self):
        rows=public([dict(cid='9',channel_name='[cspacer1]___'),
                     dict(cid='5',pid='9',channel_name='Lobby',channel_flag_default='1')],[])
        self.assertTrue(rows[0]['heading'])
        self.assertEqual(rows[0]['name'],'')
        self.assertEqual(rows[1]['parent'],0)
        self.assertTrue(rows[1]['default'])

    def test_server(self):
        stats=server_stats(dict(connection_bytes_received_total='21',connection_bytes_sent_total='54',
                                virtualserver_total_packetloss_total='0.2',virtualserver_version='private',
                                virtualserver_password='private',virtualserver_total_ping='10.5'))
        self.assertEqual(stats['traffic'][1],[21,54])
        self.assertEqual(stats['ping'],10.5)
        self.assertEqual(stats['loss'],0.2)
        self.assertNotIn('private',str(stats))

    def test_empty(self):
        self.assertEqual(public([dict(cid='2',channel_name='Lobby')],[])[0]['users'],[])

    def test_race(self):
        with self.assertRaises(ValueError):
            public([], [dict(cid='2',client_type='0',client_nickname='A')])

if __name__=='__main__':
    unittest.main()

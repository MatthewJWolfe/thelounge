import unittest
from unittest.mock import patch
import group_badges as badges
from live import signature


class BadgeTest(unittest.TestCase):
    def setUp(self):
        self.groups=badges.catalog([
            dict(type='1',sgid='6',name='Server\\sAdmin',iconid='500',sortid='10'),
            dict(type='1',sgid='8',name='Guest',iconid='0'),
            dict(type='1',sgid='10',name='Member',iconid='0',sortid='30'),
            dict(type='0',sgid='20',name='Template',iconid='600')
        ],[dict(type='1',cgid='5',name='Channel\\sAdmin',iconid='0')],[])

    def test_order_and_guest(self):
        user=dict(client_servergroups='10,6,6,20',client_channel_group_id='5')
        row=badges.for_client(user,self.groups)
        self.assertEqual([b['name'] for b in row],['Channel Admin','Server Admin','Member'])
        self.assertEqual([b['art'] for b in row],['100','500','member'])
        self.assertTrue(all(set(b)=={'scope','name','art'} for b in row))
        self.assertFalse(badges.for_client(dict(client_servergroups='8',client_channel_group_id='8'),self.groups))

    def test_custom_priority(self):
        with patch('group_badges.icon',return_value='custom') as read:
            groups=badges.catalog([dict(type='1',sgid='9',iconid='-1',name='Mod')],[],[])
            read.assert_called_once_with({'channel_icon_id':4294967295})
            self.assertEqual(badges.for_client(dict(client_servergroups='9'),groups)[0]['png'],'custom')

    def test_live_change(self):
        row=dict(clid='1',client_database_id='5',cid='4',client_nickname='A')
        for key in ['client_servergroups','client_channel_group_id']:
            self.assertNotEqual(signature([row]),signature([dict(row,**{key:'5'})]))

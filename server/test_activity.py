import io
import json
import unittest
from unittest.mock import patch

from activity import Activity
from api import Hub, API, split_snapshot
import roster


def voice(sid='1', cid='1', name='Bea', **kw):
    return dict(clid=sid, cid=cid, client_type='0', client_database_id='9000'+sid,
                client_nickname=name, **kw)


class ActivityTest(unittest.TestCase):
    def setUp(self):
        self.feed = Activity()
        self.rooms = [dict(cid=str(i+1), channel_name=name) for i, name in enumerate(('Default', 'Lounge', 'AFK'))]

    def update(self, *clients, descs=None):
        rows = roster.public(self.rooms, clients, descs)
        return [line for _, line in self.feed.update(clients, self.rooms, rows)]

    def test_first_load_quiet_and_refresh_ignores_counters(self):
        self.assertEqual(self.update(voice()), [])
        self.assertEqual(self.update(voice(client_idle_time='900', connection_ping='99', profile='new')), [])

    def test_fast_join_move_leave_and_query_privacy(self):
        self.update()
        self.feed.notify(b'notifycliententerview client_type=1 clid=90 client_nickname=hidden')
        self.feed.notify(br'notifycliententerview clid=1 ctid=1 client_type=0 client_nickname=New\sUser client_database_id=90001')
        self.feed.notify(b'notifyclientmoved ctid=2 clid=1')
        self.feed.notify(b'notifyclientmoved ctid=3 clid=1')
        self.feed.notify(b'notifyclientleftview clid=1 reasonid=5 invokerid=90 invokername=hidden reasonmsg=private')
        self.feed.notify(b'notifyclientleftview clid=90')
        lines = self.update()
        self.assertEqual(len(lines), 4)
        self.assertIn('“New User” connected to “Default”', lines[0])
        self.assertIn('from “Default” to “Lounge”', lines[1])
        self.assertIn('from “Lounge” to “AFK”', lines[2])
        self.assertIn('kicked from the server', lines[3])
        self.assertNotRegex(str(lines), 'hidden|private|90001')
        self.assertEqual(self.update(), [])

    def test_bulk_move_and_channel_kick(self):
        people = [voice(), voice('2', name='Zed'), voice('3',name='Max')]
        self.update(*people)
        self.feed.notify(b'notifyclientmoved ctid=2 reasonid=1 invokerid=3 clid=1|clid=2')
        self.feed.notify(b'notifyclientmoved ctid=1 reasonid=4 invokerid=3 clid=1 reasonmsg=secret')
        people[1]['cid'] = '2'
        lines = self.update(*people)
        self.assertEqual(len(lines), 3)
        self.assertIn('“Bea” was moved from “Default” to “Lounge” by “Max”', lines[0])
        self.assertIn('“Zed” was moved', lines[1])
        self.assertIn('kicked from “Lounge” by “Max”', lines[2])
        self.assertNotIn('secret', lines[2])

    def test_reconciliation_and_id_reuse(self):
        self.update(voice())
        other = voice(name='Other')
        other['client_database_id'] = '8888'
        lines = self.update(other)
        self.assertEqual(len(lines), 2)
        self.assertIn('“Bea” disconnected', lines[0])
        self.assertIn('“Other” connected', lines[1])

    def test_status_nickname_and_badges(self):
        self.update(voice())
        admin = dict(scope='channel', name='Channel Admin')
        mod = dict(scope='server', name='Mod')
        lines = self.update(voice(name='B', client_input_muted='1', badges=[mod,admin]))
        self.assertEqual(len(lines), 4)
        self.assertIn('changed nickname to “B”', lines[0])
        self.assertIn('“B” muted.', lines)
        self.assertIn('“B” joined the server group “Mod”.', lines)
        self.assertIn('“B” joined the channel group “Channel Admin” in “Default”.', lines)
        lines = self.update(voice(name='B',cid='2',client_output_muted='1',badges=[mod]))
        self.assertEqual(len(lines), 2)
        self.assertIn('“B” deafened.', lines)
        self.assertIn('“B” undeafened (unmuted).', self.update(voice(name='B',cid='2')))
        self.assertIn('“B” went away.', self.update(voice(name='B',cid='2',client_away='1')))
        self.assertIn('“B” returned from away.', self.update(voice(name='B',cid='2')))

    def test_rename_does_not_move_occupants_or_echo_description(self):
        self.update(voice())
        self.rooms[0]['channel_name'] = 'Home'
        self.rooms.pop()
        self.rooms.append(dict(cid='10',channel_name='Garden'))
        lines = self.update(voice(), descs={'1':'private image URL'})
        self.assertEqual(len(lines), 4)
        self.assertRegex(lines[0], '“Default” was renamed to “Home”')
        self.assertIn('The description for “Home” changed.', lines)
        self.assertNotRegex(str(lines), 'private|moved')

    def test_only_live_subscribers_receive_events(self):
        data, history, profiles, events = split_snapshot(b'[{"name":"Lobby","activity":[[123,"a move"]]}]')
        self.assertNotIn(b'a move',data)
        hub = Hub()
        hub.data, hub.version, hub.running = data, 4, True
        hub.activity.extend([(2,[120,'old']), (4,events[0])])
        self.assertEqual(hub.get()[3], [])
        self.assertEqual(hub.get(2)[3], events)
        self.assertEqual(hub.get(3)[3], events)
        with patch.object(hub.condition,'wait_for'):
            self.assertEqual(hub.get(4)[3], [])

    def test_sse_frame(self):
        stream = API.__new__(API)
        stream.wfile = io.BytesIO()
        lines = [[123,'“Bea” muted.']]
        with patch('api.hub.get',side_effect=[(1,b'[]',None,[]),(2,b'[]',None,lines),(2,None,None,[])]), \
                patch.object(stream,'connection',create=True), patch.object(stream,'send_response'), \
                patch.object(stream,'send_header'), patch.object(stream,'end_headers'):
            stream.events()
        frames = stream.wfile.getvalue().split(b'\n\n')
        self.assertEqual(frames[1:3],[b'data: []']*2)
        self.assertEqual(frames[3], b'event: activity\ndata: '+json.dumps(lines).encode())


if __name__ == '__main__':
    unittest.main()

import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

import bot_stats
from bot_jobs import Jobs, seconds
from bot_commands import Lounge, HELP
from lounge_bot import Bot
from roll import escape, unescape, Request


def voice(sid, name, room=8):
    return dict(clid=str(sid), cid=str(room), client_type='0', client_database_id=str(sid+10),
                client_unique_identifier=escape(f'uid/{sid}'), client_nickname=escape(name),
                client_away='0', client_lastconnected='100')


def text(reply):
    return unescape(reply[2].split(' msg=',1)[1])


class Chat(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'pending.json'
        self.now = 130
        self.clients = [voice(1,'Ada'), voice(2,'Bob B'), voice(3,'Cal'), voice(4,'Nobody',9)]
        self.bot = Bot(lambda: 0)
        self.bot.primary = Mock(id=99, room=1)
        self.bot.rooms = {1:self.bot.primary, 8:Mock(id=98, room=8)}
        self.bot.active = {'1':['11','8']}
        self.bot.primary.run.return_value = self.clients + [dict(client_type='1')]
        self.chat = Lounge(self.bot, lambda: 0, self.path, lambda: self.now)
        self.bot.lounge = self.bot.commands.handler = self.chat

    def call(self, cmd, sid=1, mode=2):
        c = self.clients[sid-1]
        name, _, args = cmd.partition(' ')
        return self.chat.handle(Request(mode, {1:sid,2:8,3:1}[mode],sid,f'uid/{sid}',
                                        unescape(c['client_nickname']),name,args))

    def test_all_commands_discoverable_and_private(self):
        self.assertEqual(len(HELP), 29)
        index = self.call('help')
        self.assertEqual(index[:2],(1,1))
        for cmd in HELP:
            self.assertIn('!'+cmd, text(index))
            self.assertIn('!'+cmd, text(self.call('help '+cmd)))

    def test_help_lines_in_one_private_query(self):
        index = self.call('help', mode=3)
        self.assertEqual(index[:2], (1,1))
        self.assertEqual(index[2].count(r'\n'), 7)
        self.assertEqual(len(index[2].splitlines()), 1)
        self.assertEqual([line.split()[0] for line in text(index).splitlines()],
                         ['Games', 'Drafts', 'Ratings', 'Rolls', 'Stats', 'Server', 'Personal', 'Try'])
        self.assertEqual(text(self.call('help teams')), HELP['teams'])
        self.assertEqual(text(self.call('help unknown')), text(index))
        ordinary = Request(2,8,1,'uid','Ada','tell','').private('one\ntwo\\nthree')
        self.assertEqual(text(ordinary), r'one two\nthree')

    def test_wire_input_and_private_delivery(self):
        primary = self.bot.primary
        self.bot.notify(primary, b'notifytextmessage targetmode=1 invokerid=1 invokername=Ada '
                        rb'invokeruid=uid\/1 msg=!PiCk', True)
        primary.run.assert_not_called()
        self.bot.dispatch()
        self.assertIn('targetmode=1 target=1 msg=Picked',primary.run.call_args.args[0])
        self.assertEqual(self.call('help',mode=3)[:2],(1,1))

    def test_wrong_uid_and_cross_room_are_ignored(self):
        self.assertIsNone(self.call('pick',4))
        self.clients[0]['client_unique_identifier'] = 'someoneelse'
        self.assertIsNone(self.call('remind 5m private'))
        self.assertFalse(self.path.exists())

    def test_teams_balance_and_scope(self):
        teams = text(self.call('teams 2'))
        self.assertEqual(teams,'Team 1 • Bob B, Ada | Team 2 • Cal')
        self.assertEqual(text(self.call('captains')),'Captains • Bob B and Cal')
        self.assertIn('2 to 3',text(self.call('teams 4')))
        self.assertIn('2 to 3',text(self.call('teams -1')))
        self.assertEqual(text(self.call('pick')), 'Picked • Ada')
        self.assertNotIn('Nobody',text(self.call('rolloff')))

    def test_server_games_include_other_channels(self):
        self.assertEqual(text(self.call('teams 2',mode=3)),
                         'Team 1 • Bob B, Nobody | Team 2 • Cal, Ada')
        self.assertIn('Nobody',text(self.call('rolloff',mode=3)))
        self.assertNotIn('Nobody',text(self.call('rolloff',mode=1)))
        self.chat.draw = iter([3,0,1,0]).__next__
        self.assertEqual(text(self.call('pick',mode=3)), 'Picked • Nobody')
        self.assertEqual(text(self.call('captains',mode=3)), 'Captains • Cal and Nobody')

    def test_server_games_skip_unavailable_and_count_each_identity_once(self):
        self.bot.primary.run.return_value.append(dict(voice(1,'Clone',9),clid='55'))
        self.chat.away[2] = 'uid/2'
        self.clients[2]['client_away'] = '1'
        self.bot.names[9] = 'AFK'
        self.assertEqual(text(self.call('rolloff',mode=3)), 'Rolloff • Ada 0')
        self.assertIn('on the server',text(self.call('teams',mode=3)))
        self.bot.names[9] = 'General'
        self.assertEqual(text(self.call('captains',mode=3)), 'Captains • Nobody and Ada')
        self.assertEqual(text(self.call('rolloff',mode=3)), 'Rolloff • Nobody 0 | Ada 0')

    def test_server_ready_crosses_rooms_and_accepts_private_votes(self):
        self.assertIn('No server', text(self.call('ready',mode=1)))
        self.assertIn('1/3 ready', text(self.call('ready')))
        self.assertIn('1/4 ready', text(self.call('ready',mode=3)))
        self.assertIn('2/4 ready', text(self.call('ready',4,3)))
        self.clients[3]['cid'] = '10'
        self.assertIn('2/4 ready', text(self.call('ready',4,3)))
        vote = self.call('ready',2,1)
        self.assertEqual(vote[:2],(1,2))
        self.assertIn('3/4 ready',text(vote))
        result = self.call('ready',3,1)
        self.assertEqual(result[:2],(3,1))
        self.assertEqual(text(result), 'All 4 ready!')
        self.assertIn('2/3 ready', text(self.call('ready',2)))
        self.assertIn('No server', text(self.call('ready',mode=1)))

    def test_server_ready_timeout_posts_only_to_server(self):
        self.call('ready',mode=3)
        self.now += 61
        self.assertIn('No server',text(self.call('ready',4,1)))
        self.bot.send = Mock()
        self.chat.tick()
        reply = self.bot.send.call_args.args[0]
        self.assertEqual(reply[:2],(3,1))
        self.assertIn('1/4',text(reply))

    def test_server_commands_route_to_server_chat(self):
        primary = self.bot.primary
        self.bot.notify(primary, b'notifytextmessage targetmode=3 invokerid=1 invokername=Ada '
                        rb'invokeruid=uid\/1 msg=!rolloff', True)
        self.bot.dispatch()
        reply = unescape(primary.run.call_args.args[0])
        self.assertIn('targetmode=3 target=1',reply)
        self.assertIn('Nobody 0',reply)

    def test_rolloff_and_presence(self):
        self.chat.draw = iter([1,100,0]).__next__
        self.assertEqual(text(self.call('rolloff')),'Rolloff • Bob B 100 | Ada 1 | Cal 0')
        self.chat.draw = lambda:0
        self.call('afk',2)
        self.clients[2]['client_away']='1'
        self.assertIn('At least two',text(self.call('teams')))
        self.assertIn('!back',text(self.call('pick',2)))
        self.assertNotIn('Bob B',text(self.call('rolloff')))
        self.call('back',2)
        self.assertIn('Bob B',text(self.call('rolloff')))
        self.call('afk',2)
        self.bot.prune()
        self.assertFalse(self.chat.away)
        self.bot.names[8]='AFK'
        self.assertIn('outside AFK',text(self.call('pick')))

    def test_ready_counts_once_and_handles_departures(self):
        self.assertIn('1/3 ready', text(self.call('ready')))
        self.assertIn('1/3 ready', text(self.call('ready')))
        self.clients[2]['cid']='9'
        self.assertEqual('All 2 ready!', text(self.call('ready',2)))
        self.assertFalse(self.chat.checks)
        self.call('ready')
        self.now += 61
        self.chat.tick()
        self.assertIn('1/2',unescape(self.bot.rooms[8].run.call_args.args[0]))

    def test_countdown(self):
        self.assertIn('4s',text(self.call('countdown 4')))
        self.assertIn('already',text(self.call('countdown')))
        self.bot.send = Mock()
        for self.now in [130,131,131,132,133,134,135]:
            self.chat.tick()
        self.assertEqual([text(c.args[0]) for c in self.bot.send.call_args_list],['3','2','1','GO!'])
        self.assertFalse(self.chat.countdowns)
        self.assertIn('60',text(self.call('countdown 61')))

    def test_server_info(self):
        self.bot.primary.run.return_value = [dict(virtualserver_clientsonline='12',
                virtualserver_queryclientsonline='9', virtualserver_maxclients='25',
                virtualserver_uptime='90061', virtualserver_total_ping='14.6667')]
        self.assertIn('3/25',text(self.call('server')))
        self.assertIn('Toronto',text(self.call('server')))
        self.assertIn('1d 1h 1m 1s',text(self.call('uptime')))
        self.assertIn('server average ping 14.7 ms',text(self.call('ping')))

    def test_limits_and_cancel(self):
        self.assertEqual(seconds('30d'),2592000)
        for bad in ['-4','3.0h','1w','0','31d','1'*1000]:
            self.assertRaises(bot_stats.Usage,seconds,bad)
        for i in range(5):
            self.call('remind 5m tea')
        self.assertIn('full',text(self.call('remind 5m tea')))
        self.assertIn('0 pending',text(self.call('remind cancel',2)))
        self.assertIn('5 pending',text(self.call('remind cancel')))
        self.assertEqual(json.loads(self.path.read_text()),[])

    def test_timer_and_reminder_survive_restart(self):
        self.assertEqual(self.call('timer 5 tea')[:2],(2,8))
        self.assertEqual(self.call('remind 1m break')[:2],(1,1))
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        self.chat.jobs = Jobs(self.path)
        self.bot.send = Mock(return_value=True)
        self.chat.tick()
        self.bot.send.assert_not_called()
        self.now += 5
        self.chat.tick()
        self.assertEqual(self.bot.send.call_args.args[0][:2],(2,8))
        self.now += 55
        self.clients[0]['clid']='44'
        self.chat.tick()
        self.assertEqual(self.bot.send.call_args.args[0][:2],(1,44))
        self.assertFalse(self.chat.jobs.items)

    def test_timer_does_not_follow_room_change(self):
        self.call('timer 5m pizza')
        self.clients[0]['cid']='9'
        self.now += 300
        self.bot.send = Mock(return_value=True)
        self.chat.tick()
        self.assertEqual(self.bot.send.call_args.args[0][:2],(1,1))

    def join(self, client):
        client['client_lastconnected'] = str(self.now)
        self.bot.primary.run.return_value.append(client)
        fields = ' '.join(f'{key}={value}' for key, value in client.items())
        event = f'notifycliententerview ctid={client["cid"]} {fields}'
        self.bot.notify(self.bot.primary, event.encode(), True)

    def test_tell_online_is_private_and_escaped_without_history(self):
        with patch('bot_stats.sqlite3.connect', side_effect=AssertionError('unexpected history lookup')):
            result = self.call(r'tell "bOB B" [b]hi|bye\send',mode=1)
        self.assertEqual(result[:2],(1,1))
        self.assertNotIn('bye',text(result))
        self.bot.send = Mock(return_value=True)
        self.chat.tick()
        self.bot.send.assert_called_once()
        sent=self.bot.send.call_args.args[0]
        self.assertEqual(sent[:2],(1,2))
        self.assertNotIn('|',sent[2])
        self.assertNotIn('[',sent[2])
        self.assertIn(r'hi|bye\send', text(sent))
        self.assertEqual(len(sent[2].split()),4)
        self.assertEqual(Jobs(self.path).items,[])

    def test_tell_duplicate_nickname_waits_for_first_exact_voice_join(self):
        history = [dict(nickname='bob',uid='old'), dict(nickname='BOB',uid='other')]
        with patch('bot_stats.records', return_value=history) as records:
            self.assertIn('More than one',text(self.call('seen Bob')))
            records.reset_mock()
            result = self.call('tell Bob hello',mode=3)
            records.assert_not_called()
        self.assertEqual(result[:2], (1,1))
        self.assertNotIn('hello',text(result))
        self.chat.jobs = Jobs(self.path)
        self.bot.send = Mock(return_value=True)
        self.chat.tick()  # Bob B is already online.
        self.join(dict(voice(5,'Bob'),client_type='1'))
        self.chat.tick()
        self.bot.send.assert_not_called()
        self.join(voice(6,'bOB',9))
        self.chat.tick()
        self.bot.send.assert_called_once()
        sent = self.bot.send.call_args.args[0]
        self.assertEqual(sent[:2], (1,6))
        self.assertIn('hello',text(sent))
        self.assertEqual(Jobs(self.path).items,[])
        self.join(voice(7,'Bob'))
        self.chat.tick()
        self.bot.send.assert_called_once()

    def test_tell_first_join_wins_even_if_they_leave_before_delivery(self):
        self.call(r'tell "Team | A/B" hello')
        self.bot.send = Mock(return_value=True)
        first = voice(5,'TEAM | a/b')
        self.join(first)
        self.bot.primary.run.return_value.remove(first)
        self.bot.notify(self.bot.primary,b'notifyclientleftview clid=5',True)
        self.join(voice(6,'Team | A/B'))
        self.chat.tick()
        self.bot.send.assert_not_called()
        self.join(dict(voice(5,'Renamed'),clid='7'))
        self.chat.tick()
        self.bot.send.assert_called_once()
        self.assertEqual(self.bot.send.call_args.args[0][:2], (1,7))

    def test_tell_failed_delivery_stays_with_first_identity_after_restart(self):
        self.call('tell Newcomer hello')
        self.bot.send = Mock(side_effect=[False,True])
        self.chat.tick()
        self.bot.send.assert_not_called()
        # Some join notifications have only IDs. Use the live roster.
        first = dict(voice(5,'newcomer'),client_lastconnected=str(self.now))
        self.bot.primary.run.return_value.append(first)
        self.bot.notify(self.bot.primary,b'notifycliententerview client_type=0 clid=5 client_database_id=15 ctid=8',True)
        self.chat.tick()
        self.bot.send.assert_called_once()
        self.assertEqual(self.bot.send.call_args.args[0][:2], (1,5))
        self.chat.jobs = Jobs(self.path)
        self.bot.primary.run.return_value.remove(first)
        self.join(voice(6,'Newcomer'))
        self.now += 100
        self.chat.tick()
        self.bot.send.assert_called_once()
        self.join(dict(voice(5,'Renamed'),clid='7'))
        self.chat.tick()
        self.assertEqual(self.bot.send.call_args.args[0][:2], (1,7))
        self.assertEqual(Jobs(self.path).items,[])

    def test_tell_legacy_queue_still_delivers_only_by_identity(self):
        legacy = dict(owner='uid/1',uid='uid/2',kind='tell',due=self.now,expires=self.now+600,
                      mode=1,target=0,text='Message for Bob B')
        self.path.write_text(json.dumps([legacy]))
        self.chat.jobs = Jobs(self.path)
        self.bot.send = Mock(return_value=True)
        self.clients[1]['client_unique_identifier'] = 'someoneelse'
        self.chat.tick()
        self.bot.send.assert_not_called()
        self.join(dict(voice(2,'Renamed'),clid='22'))
        self.chat.tick()
        self.bot.send.assert_called_once()
        self.assertEqual(self.bot.send.call_args.args[0][:2], (1,22))
        self.assertEqual(Jobs(self.path).items,[])

    def test_tell_self_and_cancel(self):
        self.assertIn('!remind',text(self.call('tell aDA test')))
        self.call('tell Later hello')
        self.assertIn('0 pending',text(self.call('tell cancel',2)))
        self.assertIn('1 pending',text(self.call('tell cancel')))
        self.assertEqual(Jobs(self.path).items,[])

    def test_tell_ignore_rename_and_reserve_partial_join_by_database_id(self):
        self.call('tell Alex hello')
        self.bot.send = Mock(return_value=True)
        other = voice(5, 'Alexis')
        self.join(other)
        other['client_nickname'] = 'Alex'
        self.chat.tick()
        self.bot.send.assert_not_called()
        self.bot.notify(self.bot.primary, b'notifycliententerview client_type=0 clid=6 '
                        b'client_database_id=16 ctid=8 client_nickname=Alex', True)
        self.chat.jobs = Jobs(self.path)
        self.join(voice(7, 'Alex'))
        self.chat.tick()
        self.bot.send.assert_not_called()
        self.join(dict(voice(6, 'Returned'), clid='8'))
        self.chat.tick()
        self.bot.send.assert_called_once()
        self.assertEqual(self.bot.send.call_args.args[0][:2], (1,8))

    def test_tell_missed_joins_use_earliest_connection_and_expire_after_seven_days(self):
        self.call('tell Alex hello')
        self.call('tell Alex goodbye')
        self.call('tell Later expired')
        self.bot.send = Mock(return_value=True)
        self.chat.jobs = Jobs(self.path)
        self.bot.primary.run.return_value.extend([
            dict(voice(5,'Alex'), client_lastconnected='132'),
            dict(voice(6,'ALEX'), client_lastconnected='131')])
        self.now += 3
        self.chat.tick()
        self.now += 1
        self.chat.tick()
        self.now += 7*86400
        self.join(voice(7,'Later'))
        self.chat.tick()
        self.assertEqual([c.args[0][:2] for c in self.bot.send.call_args_list], [(1,6),(1,6)])
        self.assertEqual(Jobs(self.path).items,[])

    def test_tell_inbox_limit_is_per_nickname(self):
        for sid, nick in [(1,'Later'),(2,'LATER')]:
            for i in range(5):
                self.call(f'tell {nick} hello {i}', sid)
        self.assertIn('inbox is full', text(self.call('tell later extra',3)))
        self.call('tell Another hello',3)
        self.assertEqual(len(Jobs(self.path).items),11)

    def test_offline_message_doesnt_block_alarm_or_live_forever(self):
        self.call('remind 1s test',2)
        self.call('timer 5s')
        self.bot.primary.run.return_value.pop(1)
        self.bot.send = Mock(return_value=True)
        self.now += 2
        self.chat.tick()
        self.now += 3
        self.chat.tick()
        self.assertIn('Time',text(self.bot.send.call_args.args[0]))
        self.now += 8*86400
        self.chat.tick()
        self.assertEqual(self.chat.jobs.items,[])

    def test_history_linkage_offline_and_duo(self):
        db = self.root / 'db'
        conn = sqlite3.connect(db)
        conn.executescript("""
            CREATE TABLE clients(server_id,client_id,client_nickname,client_totalconnections,
                client_lastconnected,client_unique_id);
            CREATE TABLE client_properties(server_id,id,ident,value);
            INSERT INTO clients VALUES (1,11,'Ada',3,100,'uid/1'),(1,12,'Bob B',2,101,'uid/2');
            INSERT INTO client_properties VALUES (1,11,'client_created',1);
        """)
        conn.close()
        archive=dict(nickname='Old',connections=7,measured=1,seconds=30,lastSeen=80,
                     firstConnected=5,loginOnly=True,online=False)
        for module, name, obj in [
                (bot_stats.history,'STATE',dict(events={'11':dict(count=1,seconds=60)})),
                (bot_stats.history,'ARCHIVE',{'old': archive,'legacy':dict(archive,nickname='Offline')}),
                (bot_stats.history,'LINKS',{'uid/1':'old'}),
                (bot_stats.channel_time,'STATE',dict(asOf=130,start=5,active={},pairs={'11':{'12':77}}))]:
            path = self.root / (name+module.__name__)
            path.write_text(json.dumps(obj))
            self.enterContext(patch.object(module, name, path))
        with patch('bot_stats.roster.DB',str(db)):
            reply = self.call('stats')
            self.assertEqual(reply[:2],(1,1))
            self.assertIn('10 connections • connected time 2m (3 of 10 timed)',text(reply))
            self.assertIn('online now',text(self.call('seen Bob B')))
            self.assertIn('last login',text(self.call('seen Offline')))
            self.assertIn('1m 17s',text(self.call('duo Bob B')))
            self.assertIn('current server',text(self.call('duo Offline')))
            self.assertIn('other than yourself',text(self.call('duo Ada')))

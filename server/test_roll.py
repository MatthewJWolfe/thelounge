import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from roll import Commands, MAXIMUM, USAGE, escape, parse, roll, unescape
from lounge_bot import Bot, Session, bot_name


def event(msg, mode=2, sender=17, name='Ada'):
    return (f'notifytextmessage targetmode={mode} msg={escape(msg)} target=1 '
            f'invokerid={sender} invokername={escape(name)} invokeruid=private').encode()


class Rolls(unittest.TestCase):
    def test_both_bounds_and_rejection(self):
        self.assertEqual(roll(100, lambda: 0), 0)
        self.assertEqual(roll(100, lambda: 100), 100)
        self.assertEqual(roll(100, iter([127, 101, 22]).__next__), 22)
        self.assertEqual(roll(0, lambda: 127), 0)
        self.assertEqual(roll(MAXIMUM, lambda: MAXIMUM), MAXIMUM)
        self.assertRaises(OSError, roll, 100, lambda: 101)

    def test_even_representation(self):
        for limit in [1, 6, 20, 100]:
            accepted = []
            for raw in range(256):
                values = iter([raw])
                try:
                    accepted.append(roll(limit, values.__next__))
                except StopIteration:
                    pass
            self.assertEqual(set(accepted), set(range(limit+1)))
            self.assertEqual(len(set(accepted.count(k) for k in range(limit+1))), 1)

    def test_parsing(self):
        for message, expected in [('!roll',100), ('!roll 100',100),(' !RoLL  06 ',6),('!roll 0',-1),
                                  ('!roll 00',-1),('!roll 1',1),('!roll '+str(MAXIMUM),MAXIMUM),
                                  ('!roll -1',-1),('!roll 2.5',-1),('!roll 1 3',-1),('!roll 1e5',-1),
                                  ('!roll '+str(1<<63),-1),('!roll '+'9'*10000,-1),
                                  ('!roller',None),('ordinary chat',None),('a !roll 5',None),('',None)]:
            self.assertEqual(parse(message),expected)

    def test_positive_rolls_are_uniform(self):
        for command, limit in [('!roll',100), ('!roll 100',100), ('!roll 6',6), ('!roll 1',1)]:
            # Exhaust all byte values and count only first draws accepted by the sampler.
            scores = []
            for raw in range(256):
                c = Commands(iter([raw]).__next__)
                c.notify(event(command), 8)
                try:
                    reply = c.next_reply()
                except StopIteration:
                    continue
                message = unescape(reply[2].split(' msg=', 1)[1])
                self.assertTrue(message.endswith(f' (1-{limit})'), message)
                scores.append(int(message.split()[2]))
            self.assertEqual(set(scores), set(range(1, limit+1)), command)
            self.assertEqual(len({scores.count(n) for n in set(scores)}), 1, command)

    def test_roll_zero_is_rejected_without_drawing(self):
        draw = Mock(return_value=0)
        c = Commands(draw)
        c.notify(event('!roll 0'), 8)
        self.assertTrue(unescape(c.next_reply()[2]).endswith(USAGE))
        draw.assert_not_called()

    def test_roll_can_reach_largest_supported_value(self):
        c = Commands(lambda: MAXIMUM - 1)
        c.notify(event(f'!roll {MAXIMUM}'), 8)
        self.assertTrue(unescape(c.next_reply()[2]).endswith(f' rolled {MAXIMUM} (1-{MAXIMUM})'))

    def test_channel_and_server_routing(self):
        bot = Bot(lambda:99)
        bot.primary = SimpleNamespace(id=31,room=1,run=Mock())
        room = SimpleNamespace(id=32,room=8,run=Mock())
        bot.rooms = {1:bot.primary,8:room}
        bot.notify(room,event('!roll 100'),False)
        bot.notify(bot.primary,event('!roll 100',3,18),True)
        bot.dispatch()
        bot.dispatch()
        room.run.assert_called_once_with(r'sendtextmessage targetmode=2 target=8 msg=Ada\srolled\s100\s(1-100)')
        bot.primary.run.assert_called_once_with(r'sendtextmessage targetmode=3 target=1 msg=Ada\srolled\s100\s(1-100)')
        bot.notify(room,event('!roll 1',1),False)
        bot.notify(room,event('!roll 1',3),False)
        bot.notify(room,event('!roll 1',2,32),False)
        self.assertIsNone(bot.commands.next_reply())

    def test_untrusted_name_and_arguments(self):
        c = Commands(lambda:0)
        c.notify(event('!roll 12', name='[b] A|B\\C\n/D'),10)
        text=c.next_reply()[2]
        self.assertNotIn('|', text)
        self.assertNotIn('\n', text)
        self.assertNotIn('[', text)
        self.assertEqual(len(text.split()),4)
        self.assertTrue(unescape(text).endswith(' rolled 1 (1-12)'))
        c.notify(event('!roll 100|clientmove clid=123',sender=2),10)
        self.assertTrue(unescape(c.next_reply()[2]).endswith(USAGE))

    def test_cooldown_and_expiry(self):
        c=Commands(lambda:5,clock=lambda:now)
        now=0
        for _ in range(30):
            c.notify(event('!roll'),8)
        self.assertEqual(len(c.queue),1)
        now=2
        c.notify(event('!roll'),8)
        self.assertEqual(len(c.queue),2)
        for i in range(30):
            c.notify(event('!roll',sender=i+30),8)
        self.assertEqual(len(c.queue),8)
        now=20
        self.assertIsNone(c.next_reply())
        c.notify(event('!roll'),8)
        self.assertEqual(c.next_reply()[1],8)

    def test_unavailable_seed(self):
        c=Commands(Mock(side_effect=OSError()))
        c.notify(event('!roll 100'),8)
        self.assertIn('unavailable',c.next_reply()[2])

    @patch('lounge_bot.Session')
    def test_room_join_move_and_leave(self, factory):
        bot=Bot(lambda:1)
        primary=bot.primary=SimpleNamespace(id=10,room=1)
        bot.rooms={1:primary}
        factory.side_effect=lambda room:SimpleNamespace(id=100+room,room=room,listen=Mock(),close=Mock())
        bot.notify(primary,b'notifycliententerview clid=77 client_type=0 client_database_id=21 ctid=8',True)
        bot.notify(primary,b'notifycliententerview clid=99 client_type=1 ctid=7',True)
        bot.reconcile(0)
        self.assertEqual(set(bot.rooms),{1,8})
        bot.reconcile(1)
        bot.notify(primary,b'notifyclientmoved clid=77 ctid=12',True)
        bot.reconcile(2)
        bot.reconcile(15)
        self.assertEqual(set(bot.rooms),{1,12})
        bot.notify(primary,b'notifyclientleftview clid=77',True)
        bot.reconcile(30)
        self.assertEqual(set(bot.rooms),{1})


class ListenerNames(unittest.TestCase):
    def test_channel_names(self):
        self.assertEqual(bot_name('General'), 'General bot')
        self.assertEqual(bot_name('Fat Guard'), 'Fat Guard bot')
        self.assertEqual(bot_name('2014-2026'), '2014-2026 bot')
        self.assertEqual(bot_name('There is always a lighthouse'), 'There is always…lighthouse bot')
        self.assertLessEqual(len(bot_name('x'*40, ' #123')), 30)

    def test_primary_keeps_its_name_when_default_channel_changes(self):
        bot = Bot(lambda: 1)
        primary = bot.primary = Session.__new__(Session)
        primary.room = 1
        primary.run = Mock(side_effect=[[dict(cid='1', channel_name='Default')], [],
                                        [dict(cid='1', channel_name='Lobby')]])
        bot.rooms[1] = primary
        bot.refresh_names()
        bot.refresh_names()
        updates = [c.args[0] for c in primary.run.call_args_list if c.args[0].startswith('clientupdate')]
        self.assertEqual(updates, ['clientupdate client_nickname='+escape('lounge bot')])
        self.assertEqual(bot.names[1], 'Lobby')

    def test_follows_renames_without_changing_other_rooms(self):
        bot = Bot(lambda: 1)
        listener = Session.__new__(Session)
        listener.room = 8
        listener.run = Mock()
        bot.primary = Mock()
        bot.rooms[8] = listener
        bot.primary.run.return_value = [dict(cid='8',channel_name=escape('A | B'))]
        bot.refresh_names()
        listener.run.assert_called_once_with('clientupdate client_nickname='+escape('A | B bot'))
        bot.notify(bot.primary, b'notifychanneledited cid=8 channel_name=New', True)
        self.assertTrue(bot.names_dirty)
        bot.primary.run.return_value = [dict(cid='8',channel_name='New')]
        bot.refresh_names()
        bot.refresh_names()
        self.assertEqual(listener.run.call_count, 2)
        self.assertEqual(listener.run.call_args.args[0], 'clientupdate client_nickname='+escape('New bot'))

    def test_duplicate_name_fallback(self):
        session = Session.__new__(Session)
        session.room = 6
        session.run = Mock(side_effect=[RuntimeError(), []])
        session.rename('Hangout')
        self.assertEqual(session.run.call_args.args[0], 'clientupdate client_nickname='+escape('Hangout #6 bot'))

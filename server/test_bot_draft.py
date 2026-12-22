"""Synthetic TeamSpeak clients and an isolated on-disk match database."""
from concurrent.futures import ThreadPoolExecutor
import sqlite3
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import bot_draft
from bot_commands import Lounge
from lounge_bot import Bot
from roll import Request, escape, unescape
from test_bot_commands import voice, text


class DraftTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'pending.json'
        self.now = 1700000000
        self.clients = [voice(i, name) for i,name in enumerate(
            ('Ada','Bob B','Cal','Dee','Eve','Fin','Gus','Hal'), 1)]
        self.bot = Bot(lambda:0)
        self.bot.primary = Mock(room=1, id=99)
        self.bot.primary.run.return_value = self.clients
        self.restart()

    def restart(self):
        self.chat = Lounge(self.bot, lambda:0, self.path, lambda:self.now)
        self.bot.lounge = self.bot.commands.handler = self.chat

    def call(self, message, sid=1, mode=2, uid=None):
        c = next(c for c in self.clients if c.get('clid') == str(sid))
        cmd, _, args = message.partition(' ')
        req = Request(mode, {1:sid, 2:int(c['cid']), 3:1}[mode], sid,
                      uid or unescape(c['client_unique_identifier']),
                      unescape(c['client_nickname']), cmd, args)
        return self.chat.handle(req)

    def say(self, *args, **kwargs):
        return text(self.call(*args, **kwargs))

    def test_turn_order_membership_and_recovery(self):
        self.assertIn('Ada picks',self.say('draft Rocket League | Ada | Bob B'))
        self.assertIn('already active',self.say('draft CS2'))
        self.assertIn('whose turn',self.say('pick #1',2))
        self.assertIn('whose turn',self.say('pick #1',3))
        self.assertIn('Finish picking',self.say('result A'))
        self.assertIn('unavailable',self.say('pick #20'))
        self.assertIn('Bob B picks',self.say('pick #1'))
        self.restart()
        self.assertIn('already picked',self.say('pick #1',2))
        self.assertIn('Bob B picks',self.say('pick Dee',2))
        self.assertIn('Ada picks',self.say('pick #3',2))
        self.assertIn('Ada picks',self.say('pick #4'))
        locked = self.say('pick #5')
        self.assertIn('A • Ada 1000, Cal 1000, Fin 1000, Gus 1000',locked)
        self.assertIn('B • Bob B 1000, Dee 1000, Eve 1000, Hal 1000',locked)
        self.assertIn('Teams locked',locked)
        self.assertIn('locked',self.say('pick #6',2))
        self.assertIn('Only the two',self.say('result A',3))
        self.assertIn('!confirm 1',self.say('result 13-9',2))
        self.assertIn('unranked',self.say('elo Rocket League'))
        self.assertIn('other captain',self.say('confirm 1',2))
        self.assertIn('Only the two',self.say('confirm 1',3))
        self.assertIn('pending',self.say('result B',1))
        self.assertIn('match #1',self.say('confirm 2',1))
        self.assertIn('Teams locked',self.say('dispute #1',1))
        self.assertIn('No report',self.say('confirm 1',2))
        self.assertIn('!confirm 1',self.say('result 9-13',1))
        self.restart()
        response = self.call('confirm 1',2)
        self.assertEqual(response[:2],(2,8))
        self.assertIn('Team B won (9-13)',text(response))
        self.assertIn('B (+16) • Bob B 1016',text(response))
        self.assertIn('A (-16) • Ada 984',text(response))
        self.assertIn('No active',self.say('confirm 1',2))
        self.assertIn('984 Elo • 0W 1L 0D',self.say('elo ROCKET   LEAGUE',3))
        self.assertIn('1016 Elo • 1W 0L 0D',self.say('elo Rocket League',8))
        self.assertIn('1000 Elo • unranked',self.say('elo CS2'))
        self.assertIn('Rocket League',self.say('games'))
        self.assertIn('9-13',self.say('matches rocket league'))
        self.assertIn('Cal 984',self.say('match 1'))
        self.assertIn('#1 Bob B',self.say('leaderboard Rocket League'))
        for cmd in ('games','matches Rocket League','elo Rocket League','leaderboard Rocket League','match 1'):
            reply = self.call(cmd,3,3)
            self.assertEqual(reply[:2],(1,3))
            self.assertNotIn('uid/',text(reply))

    def test_scope_away_exclusions_dedup_and_private_server_vote(self):
        self.clients[2]['cid']='9'
        self.clients[3]['cid']='10'
        self.clients[4]['client_away']='1'
        self.clients[5]['cid']='24'
        self.bot.names[24]='AFK'
        self.say('afk',7)
        self.clients[7]['client_unique_identifier']=escape('uid/1')
        self.clients.append(dict(client_type='1'))
        self.assertIn('channel or server chat',self.say('draft CS2',1,1))
        room = self.say('draft Halo')
        self.assertIn('Teams locked',room)
        server = self.say('captains CS2',1,3)
        self.assertIn('#1 Cal',server)
        self.assertIn('#2 Dee',server)
        for nick in ('Eve','Fin','Gus','Hal'):
            self.assertNotIn(nick,server)
        self.assertIn('Halo',self.say('match'))
        self.assertIn('CS2',self.say('match',1,1))
        self.assertEqual(self.call('pick #1',1,1)[:2],(3,1))
        self.assertEqual(self.call('result draw',2,3)[:2],(3,1))
        self.assertEqual(self.call('confirm 2',1,1)[:2],(3,1))
        self.assertIn('1D',self.say('elo CS2',4))
        self.assertIn('Halo',self.say('match'))

    def test_identity_persists_and_cannot_be_impersonated(self):
        del self.clients[4:]
        self.say('draft CS2')
        self.clients[0]['clid']='55'
        self.clients[0]['client_nickname']='Renamed'
        self.clients[3]['client_nickname']='Ada'
        self.assertIn('whose turn',self.say('pick Cal',4))
        self.assertIsNone(self.call('pick Cal',4,uid='uid/1'))
        self.assertIn('Teams locked',self.say('pick Cal',55))
        self.say('result B',55)
        self.assertIn('Only the two',self.say('confirm 1',4))
        self.say('confirm 1',2)
        self.assertIn('984 Elo',self.say('elo CS2',55))
        self.assertIn('1016 Elo',self.say('elo CS2',4))
        self.assertIn('Renamed 984',self.say('draft cs2',55))

    def test_automatic_rosters_cannot_overlap_in_the_same_game(self):
        self.clients[0]['client_nickname']=escape('[T] Ada')
        self.assertIn('picks', self.say('draft Dota 2 | [T] Ada | Bob B'))
        self.assertIn('already in', self.say('draft dota   2',1,3))
        self.assertIn('cancelled', self.say('cancel 1'))
        self.assertIn('picks', self.say('draft dota 2',1,3))

    def test_full_server_keeps_every_pick_in_one_reply(self):
        self.clients[:] = [voice(i, '猫'*28+str(i)) for i in range(1,26)]
        reply=self.say('draft ' + '語'*32,1,3)
        self.assertIn('#23',reply)
        self.assertIn('!pick #1',reply)
        self.assertLess(len(reply.encode()),960)

    def test_captains_and_numbers_on_ambiguous_names(self):
        self.clients[3]['client_nickname']='CAL'
        self.assertIn('unique',self.say('draft Chess | Ada | Cal'))
        self.assertIn('different',self.say('draft Chess | Ada | ada'))
        self.assertIn('Ada picks',self.say('draft Chess | Ada | Bob B'))
        self.assertIn('unique',self.say('pick Cal'))
        self.assertIn('Bob B picks',self.say('pick #2'))

    def test_cancellation_expiry_and_stale_confirmation(self):
        self.say('draft A',3)
        self.assertIn('Finish picking',self.say('cancel 1',4))
        self.assertIn('cancelled',self.say('cancel 1',3))
        self.assertIn('#2',self.say('draft B'))
        self.now += bot_draft.PICK_TIMEOUT + 1
        del self.clients[2:]
        self.assertIn('#3',self.say('draft C'))
        self.assertIn('!confirm 3',self.say('cancel 3'))
        self.assertIn('match #3',self.say('confirm 1',2))
        self.assertIn('other captain',self.say('confirm 3'))
        self.assertIn('cancelled',self.say('confirm 3',2))
        self.assertIn('No confirmed games',self.say('games'))
        self.say('draft C')
        self.say('result A')
        self.now += bot_draft.MATCH_TIMEOUT + 1
        self.assertIn('No active',self.say('confirm 4',2))
        self.assertIn('No confirmed games',self.say('games'))

    def test_untrusted_names_game_and_results(self):
        del self.clients[3:]
        self.assertIn('Use a game name',self.say('draft [url]not-a-game'))
        self.clients[2]['client_nickname']=escape('foo|bar')
        self.assertIn('Use a game name',self.say('draft '+'Z'*100))
        reply = self.call("draft Tom's Game")
        self.assertNotIn('|',reply[2])
        self.assertNotIn('\n',reply[2])
        self.assertIn('foo|bar',text(reply))
        for bad in ('-2','A 25','B|delete','999999-0','winner',''):
            self.assertIn('A captain reports',self.say('result '+bad))
        self.assertIn('!confirm',self.say('result 1-1'))
        self.assertIn('Draw (1-1)',self.say('confirm 1',2))
        self.assertIn('1D',self.say("elo Tom's Game",3))

    def test_failed_write_preserves_pending_report_then_concurrent_approvals(self):
        del self.clients[2:]
        self.say('draft Dota 2')
        self.say('result A')
        with patch('bot_elo.detail',side_effect=sqlite3.OperationalError('test')):
            self.assertIn('unavailable',self.say('confirm 1',2))
        self.assertIn('unranked',self.say('elo Dota 2'))
        self.assertIn('!confirm 1',self.say('match'))
        with ThreadPoolExecutor(2) as pool:
            replies=list(pool.map(lambda _:self.say('confirm 1',2),range(2)))
        self.assertEqual(sum('Team A won' in r for r in replies),1)
        self.assertEqual(sum('No active' in r for r in replies),1)
        self.assertIn('1016 Elo • 1W',self.say('elo Dota 2'))

    def test_query_to_reply(self):
        session = self.bot.primary
        line = ('notifytextmessage targetmode=3 invokerid=1 invokername=Ada invokeruid='
                +escape('uid/1')+' msg='+escape('!draft CS2 | Ada | Bob B'))
        self.bot.notify(session,line.encode(),True)
        session.run.assert_not_called()
        self.bot.dispatch()
        sent = session.run.call_args.args[0]
        self.assertTrue(sent.startswith('sendtextmessage targetmode=3 target=1 msg='))
        self.assertIn('Ada picks',unescape(sent))
        self.assertNotIn('uid/',unescape(sent))

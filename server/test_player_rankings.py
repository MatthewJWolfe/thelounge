from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import bot_elo
import channel_time
import history
import player_rankings
from profiles import profiles
from rankings import snapshot
from timeline import Timelines


class PlayerRankings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / 'private #1.sqlite3'
        for module, field, value in [(player_rankings, 'SOURCE', self.source),
                                     (history, 'ARCHIVE', self.root / 'legacy.json'),
                                     (history, 'LINKS', self.root / 'links.json')]:
            replacement = patch.object(module, field, value)
            replacement.start()
            self.addCleanup(replacement.stop)
        self.addCleanup(player_rankings._slots.cache_clear)

    def init(self):
        self.db = sqlite3.connect(self.source)
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        bot_elo.init(self.db)
        self.db.execute('CREATE TABLE drafts (state TEXT)')
        self.db.execute("INSERT INTO drafts VALUES ('PRIVATE unconfirmed proposal')")
        self.db.commit()

    def record(self, mid, game='CS2', teams=None, played=None):
        if teams is None:
            teams = [[('PRIVATE/1', 'Former name')], [('PRIVATE/2', 'Same')]]
        bot_elo.record(self.db, mid, game.casefold(), game, teams, 'A', played or mid,
                       teams[0][0][0], teams[1][0][0])

    def profile(self):
        p = {'one': {'rooms': ['Lobby']}}
        history.combined([(1, 'Same', 1, 10, 5, 'PRIVATE/1')], {}, {}, {'1': 'one'}, profiles=p)
        self.assertEqual(p['one']['rooms'], ['Lobby'])
        if p['one']['ranked'] is None:
            self.assertIsNone(p['one']['rankedCount'])
        else:
            self.assertEqual(p['one']['rankedCount'], len(p['one']['ranked']))
        return p['one']['ranked']

    def test_current_uid_binds_session_and_list_despite_duplicate_names_and_renames(self):
        self.init()
        self.record(7, played=20)
        self.record(3, 'Rocket League', [[('PRIVATE/2', 'Same'), ('PRIVATE/3', 'Other')],
                                         [('PRIVATE/4', 'Captain'), ('PRIVATE/1', 'Same')]], played=30)
        self.db.commit()
        db = self.root / 'voice.db'
        with closing(sqlite3.connect(db)) as con:
            con.executescript("""
                CREATE TABLE clients(server_id,client_id,client_nickname,client_totalconnections,
                                     client_lastconnected,client_unique_id);
                INSERT INTO clients VALUES (1,1,'Same',2,12,'PRIVATE/1'),
                    (1,2,'Same',3,12,'PRIVATE/2'),(1,5,'Same',1,5,'PRIVATE/5');
                CREATE TABLE client_properties(server_id,id,ident,value);
                CREATE TABLE groups_channel(server_id,group_id,name);
                CREATE TABLE group_channel_to_client(server_id,group_id,id1,id2);
            """)
        state = self.root / 'state.json'
        state.write_text(json.dumps(channel_time.empty(10)))
        live = [dict(clid='42', cid='9', client_type='0', client_database_id='1',
                     client_lastconnected='12')]
        refs, listing = {}, {}
        with patch.object(history, 'totals', return_value={}):
            p = profiles(live, [], refs, state, db, list_refs=listing)
            rows = history.history(db, live, listing, profiles=p)
            expected = [[7, 0, 0], [3, 1, 1]]
            self.assertEqual(p[live[0]['profile']]['ranked'], expected)
            self.assertEqual(p[listing['1']]['ranked'], expected)
            self.assertEqual(p[listing['2']]['ranked'], [[7, 1, 0], [3, 0, 0]])
            self.assertEqual(p[listing['5']]['ranked'], [])
            self.assertEqual({profile['rankedCount'] for profile in p.values()}, {2})
            self.assertNotIn('PRIVATE', json.dumps([p, rows]))
            self.assertNotIn('ranked', json.dumps(rows))
            offline = profiles([], [], refs, state, db, list_refs=listing)
            history.history(db, [], listing, profiles=offline)
            self.assertEqual(offline[listing['1']]['ranked'], expected)
            self.assertNotIn(live[0]['profile'], offline)
        matches = {m['id']: m for g in snapshot(self.source)['games'] for m in g['matches']}
        players = [matches[mid]['teams'][side][pos] for mid, side, pos in expected]
        self.assertEqual([(p['nickname'], p['after']) for p in players],
                         [('Former name', 1016), ('Same', 984)])

    def test_only_current_identity_receives_matches_when_legacy_history_is_merged(self):
        self.init()
        self.record(1)
        self.db.commit()
        old = dict(nickname='Same', firstConnected=1, lastSeen=5, measured=0, seconds=None,
                   connections=4, online=False, loginOnly=True)
        history.ARCHIVE.write_text(json.dumps({'PRIVATE/legacy': old, 'PRIVATE/2': old}))
        history.LINKS.write_text(json.dumps({'PRIVATE/1': 'PRIVATE/legacy'}))
        p = {'one': {}}
        with patch('timeline.totals', return_value={}), patch('timeline.LEGACY_DAYS', self.root / 'days'):
            rows = history.combined([(1, 'Same', 1, 9, 6, 'PRIVATE/1')], {}, {}, {'1': 'one'},
                                    timelines=Timelines(), profiles=p, now=1800000000)
        self.assertEqual(rows[0]['connections'], 5)
        self.assertEqual(p['one']['ranked'], [[1, 0, 0]])
        self.assertEqual(p[rows[1]['profile']]['ranked'], [])
        self.assertEqual(p[rows[1]['profile']]['rankedCount'], 1)
        self.assertNotIn('PRIVATE', json.dumps([p, rows]))

    def test_absent_or_rolled_back_first_database_is_empty_and_never_created_by_reader(self):
        self.assertEqual(self.profile(), [])
        self.assertFalse(self.source.exists())
        with closing(sqlite3.connect(self.source)) as db:
            db.execute('BEGIN IMMEDIATE')
            bot_elo.init(db)
            db.rollback()
        self.assertEqual(self.profile(), [])

    def test_only_committed_results_and_cache_reuse_until_a_write(self):
        self.init()
        self.record(1)
        self.assertEqual(self.profile(), [])
        self.db.commit()
        before = self.source.read_bytes()
        with patch('player_rankings.sqlite3.connect', wraps=sqlite3.connect) as connect:
            self.assertEqual(self.profile(), [[1, 0, 0]])
            self.assertEqual(self.profile(), [[1, 0, 0]])
            self.assertEqual(connect.call_count, 1)
            self.assertTrue(connect.call_args.args[0].endswith('?mode=ro'))
        self.assertEqual(self.source.read_bytes(), before)
        self.record(2)
        self.db.commit()
        self.assertEqual(self.profile(), [[1, 0, 0], [2, 0, 0]])

    def test_busy_or_malformed_database_is_unavailable_and_retried(self):
        self.init()
        self.record(1)
        self.db.commit()
        self.db.execute('BEGIN EXCLUSIVE')
        self.assertIsNone(self.profile())
        self.db.rollback()
        self.assertEqual(self.profile(), [[1, 0, 0]])
        self.db.execute("UPDATE elo_players SET position='PRIVATE'")
        self.db.commit()
        self.assertIsNone(self.profile())
        self.db.close()
        self.source.write_bytes(b'Not SQLite')
        self.assertIsNone(self.profile())

    def test_non_viewer_calls_do_not_access_ranked_storage(self):
        with patch.object(player_rankings, 'attach') as attach:
            history.combined([(1, 'Same', 1, 10, 5, 'PRIVATE/1')], {}, {})
        attach.assert_not_called()

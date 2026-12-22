import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import bot_elo
from rankings import export


class PublicRankings(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / 'private #1.sqlite3'
        self.target = self.root / 'public' / 'index.json'
        self.target.parent.mkdir()

    def init(self):
        self.db = sqlite3.connect(self.source)
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        bot_elo.init(self.db)
        self.db.execute('CREATE TABLE drafts (state TEXT)')
        self.db.execute("INSERT INTO drafts VALUES ('UNCONFIRMED PRIVATE REPORT')")
        self.db.commit()

    def record(self, mid, title='CS2', result='A', score=None, size=2, played=None):
        teams = [[(f'PRIVATE-{side}-{i}', f'{side} {i}') for i in range(size)] for side in 'AB']
        bot_elo.record(self.db, mid, title.casefold(), title, teams, result,
                       mid if played is None else played, teams[1][0][0], teams[0][0][0], score)

    def publish(self):
        export(self.source, self.target)
        return json.loads(self.target.read_bytes())['games']

    def test_first_run_pending_only_and_identical_data(self):
        self.assertEqual(self.publish(), [])
        self.assertFalse(self.source.exists())
        original = self.target.stat()
        self.assertEqual(original.st_mode & 0o777, 0o644)
        self.init()
        before = self.source.read_bytes()
        self.assertFalse(export(self.source, self.target))
        self.assertEqual(self.source.read_bytes(), before)
        self.assertEqual(original.st_ino, self.target.stat().st_ino)
        self.assertEqual(self.publish(), [])

    def test_first_draft_rolled_back_before_schema_creation(self):
        with sqlite3.connect(self.source) as db:
            db.execute('BEGIN IMMEDIATE')
            bot_elo.init(db)
            db.rollback()
        db.close()
        self.assertEqual(self.publish(), [])

    def test_rank_ties_approved_fields_and_immutable_history(self):
        self.init()
        self.record(3, 'cs2', score='13-9')
        self.record(7, 'Rocket League', 'draw', '2-2')
        self.record(11, 'CS2', 'B')
        self.db.commit()
        cs, rl = self.publish()
        self.assertNotIn('PRIVATE', self.target.read_text())
        self.assertEqual(set(cs), {'game', 'title', 'leaders', 'matches'})
        self.assertEqual((cs['game'], cs['title'], rl['title']), ('cs2', 'CS2', 'Rocket League'))
        self.assertEqual([p['rank'] for p in cs['leaders']], [1, 1, 3, 3])
        self.assertEqual(cs['leaders'][0], dict(rank=1, nickname='B 0', rating=1001,
                                                wins=1, losses=1, draws=0))
        self.assertEqual(rl['leaders'][0]['draws'], 1)
        latest, first = cs['matches']
        self.assertEqual(latest['id'], 11)
        self.assertIsNone(latest['score'])
        self.assertEqual(latest['teams'][0][0]['before'], 1016)
        self.assertEqual(first, dict(id=3, played=3, result='A', score='13-9', teams=[
            [dict(nickname=f'{s} {i}', before=1000, change=d, after=1000+d) for i in range(2)]
            for s, d in [('A', 16), ('B', -16)]]))

    def test_all_games_players_and_matches_beyond_chat_limits(self):
        self.init()
        for mid in range(1, 24):
            self.record(mid, f'Game {mid}')
        for mid in range(24, 33):
            self.record(mid, 'Full room', size=12, played=50)
        self.db.commit()
        games = self.publish()
        self.assertEqual(len(games), 24)
        self.assertEqual(len(games[0]['leaders']), 24)
        self.assertEqual([m['id'] for m in games[0]['matches']], list(range(32, 23, -1)))
        self.assertEqual(games[0]['matches'][0]['teams'][0][10]['nickname'], 'A 10')

    def test_uncommitted_rows_are_invisible_and_updates_are_atomic(self):
        self.init()
        self.publish()
        self.record(1)
        self.assertFalse(export(self.source, self.target))
        self.db.commit()
        with self.target.open('rb') as old:
            self.assertTrue(export(self.source, self.target))
            self.assertEqual(json.load(old), {'games': []})
            self.assertEqual(self.publish()[0]['title'], 'CS2')

    def test_read_or_replace_failure_leaves_previous_snapshot_intact(self):
        self.init()
        self.publish()
        before = self.target.read_bytes()
        self.record(1)
        self.db.commit()
        with patch.object(Path, 'replace', side_effect=OSError('test')):
            with self.assertRaises(OSError):
                export(self.source, self.target)
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])
        self.assertEqual(self.target.read_bytes(), before)
        self.db.execute('DROP TABLE elo_matches')
        self.db.commit()
        with self.assertRaises(sqlite3.DatabaseError):
            export(self.source, self.target)
        self.assertEqual(self.target.read_bytes(), before)

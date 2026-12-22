import sqlite3
import unittest

import bot_elo as elo


TEAMS = [[('uid-a', 'Ada'), ('uid-b', 'Ben')], [('uid-c', 'Cal'), ('uid-d', 'Dee')]]


class Elo(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        elo.init(self.db)

    def result(self, match_id=1, result='A', **overrides):
        args = dict(game='cs2', title='CS2', teams=TEAMS, now=100 + match_id,
                    reported_by='uid-a', confirmed_by='uid-c')
        args.update(overrides)
        return elo.record(self.db, match_id, result=result, **args)

    def test_full_result_and_leaderboard(self):
        self.assertIsNone(elo.get(self.db, 'cs2', 'uid-a'))
        self.assertIsNone(elo.detail(self.db, 1))
        self.assertEqual(self.result(score='13-9'), 16)
        board = elo.leaders(self.db, 'cs2')
        self.assertEqual([r['rank'] for r in board], [1, 1, 3, 3])
        self.assertEqual(elo.leaders(self.db, 'cs2', 1), board[:1])
        self.assertEqual(elo.get(self.db, 'cs2', 'uid-d'),
                         dict(nickname='Dee', rank=3, rating=984, wins=0, losses=1, draws=0))
        summary = dict(id=1, title='CS2', played=101, result='A', score='13-9', delta=16,
                       captain_a='Ada', captain_b='Cal', team=None)
        self.assertEqual(elo.recent(self.db, 'cs2'), [summary])
        self.assertEqual(elo.recent(self.db, 'cs2', 'uid-b'), [dict(summary, team='A')])
        self.assertEqual(elo.recent(self.db, 'cs2', 'uid-d'), [dict(summary, team='B')])
        self.assertEqual(elo.recent(self.db, 'cs2', 'unknown'), [])
        teams = [[dict(nickname=name, before=1000, change=d, after=1000+d) for _, name in team]
                 for team, d in zip(TEAMS, (16, -16))]
        self.assertEqual(elo.detail(self.db, 1), dict(summary, teams=teams))

    def test_per_game_ratings_and_immutable_snapshots(self):
        self.result()
        self.assertEqual(self.result(2, 'B', game='rl', title='Rocket League'), -16)
        teams = [[('uid-a', 'Renamed'), ('uid-b', 'Ben')], TEAMS[1]]
        self.assertEqual(self.result(3, 'B', teams=teams, reported_by='uid-c', confirmed_by='uid-a'), -17)
        self.assertEqual(elo.get(self.db, 'cs2', 'uid-a'),
                         dict(nickname='Renamed', rank=3, rating=999, wins=1, losses=1, draws=0))
        self.assertEqual(elo.get(self.db, 'rl', 'uid-a')['rating'], 984)
        self.assertEqual(elo.detail(self.db, 1)['captain_a'], 'Ada')
        self.assertEqual(elo.detail(self.db, 3)['teams'][0][0]['before'], 1016)
        self.assertEqual(elo.games(self.db), ['CS2', 'Rocket League'])
        self.assertEqual(elo.games(self.db, 1), ['CS2'])
        self.assertEqual([r['id'] for r in elo.recent(self.db, 'cs2')], [3, 1])
        self.assertIsNone(elo.recent(self.db, 'cs2', limit=1)[0]['score'])

    def test_draw_and_uneven_team_means(self):
        teams = [TEAMS[0], TEAMS[1][:1]]
        self.assertEqual(self.result(teams=teams), 16)
        self.assertEqual(self.result(2, 'draw', teams=teams, score='1-1'), -1)
        self.assertEqual(elo.get(self.db, 'cs2', 'uid-c')['draws'], 1)
        self.assertEqual(elo.get(self.db, 'cs2', 'uid-c')['rating'], 985)

    def test_second_confirmation_cannot_change_a_result(self):
        self.result()
        self.db.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            self.result(result='B')
        self.assertEqual(elo.get(self.db, 'cs2', 'uid-a')['rating'], 1016)
        self.assertEqual(elo.detail(self.db, 1)['result'], 'A')

    def test_invalid_roster_approvals_or_score_do_not_write(self):
        for bad in [dict(teams=[TEAMS[0], [TEAMS[1][0], TEAMS[0][1]]]),
                    dict(confirmed_by='uid-a'), dict(reported_by='uid-b'),
                    dict(result='B', score='2-0'), dict(score='1-1'), dict(score='13:9')]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.result(**bad)
        self.assertEqual(elo.games(self.db), [])
        self.assertEqual(elo.leaders(self.db, 'cs2'), [])

    def test_outer_transaction_controls_all_writes(self):
        self.db.execute('BEGIN IMMEDIATE')
        self.result()
        elo.init(self.db)
        self.db.rollback()
        self.assertIsNone(elo.detail(self.db, 1))
        self.assertEqual(elo.leaders(self.db, 'cs2'), [])

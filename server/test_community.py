import json
import unittest
from unittest.mock import patch

from api import community_history, Hub


class CommunityHistoryTest(unittest.TestCase):
    def setUp(self):
        def profile(days, total, timed):
            return dict(timeline=dict(days=days, total=total, timed=timed, today='2026-01-05'))
        self.profiles = {
            'first': profile([['2025-12-28', 1, 10], ['2025-12-31', 2, 100],
                              ['2026-01-01', 0, 60], ['2026-01-05', 1, 10]], 400, 4),
            'other': profile([['2025-12-31', 1, 40], ['2026-01-01', 1, 15]], 2, 2),
            'undated': profile([], 2000, 0)
        }
        self.rows = json.dumps([dict(profile=k, nickname='same') for k in self.profiles])
        self.profiles['live-alias'] = self.profiles['first']

    def test_starts_seconds_and_unique_presence(self):
        raw = community_history(self.rows, self.profiles)
        for private in ('first', 'other', 'same', 'undated', 'live-alias', 'profile'):
            self.assertNotIn(private, raw.decode())
        result = json.loads(raw)
        self.assertEqual((result['timed'], result['total']), (6, 2402))
        self.assertEqual(result['days'], [['2025-12-28', 1, 10], ['2025-12-31', 3, 140],
                                          ['2026-01-01', 1, 75], ['2026-01-05', 1, 10]])
        users = result['users']
        self.assertEqual(users['day']['bars']['2026-01-01'], 2)
        self.assertEqual(users['day']['pages'], {'0': 2, '1': 1})
        self.assertEqual(users['week']['bars'], {'2025-12-22': 1, '2025-12-29': 2, '2026-01-05': 1})
        for period in ('month', 'year'):
            self.assertEqual(list(users[period]['bars'].values()), [2, 2])
            self.assertEqual(users[period]['pages'], {'0': 2})

    def test_empty_and_incomplete(self):
        self.assertIsNone(community_history(None, {}))
        self.assertIsNone(community_history(self.rows, {}))
        self.assertEqual(json.loads(community_history(b'[]', {}))['days'], [])

    def test_shared_snapshot_cache(self):
        hub = Hub()
        hub.data, hub.history, hub.profiles = b'[]', self.rows, self.profiles
        with patch('api.community_history', wraps=community_history) as aggregate:
            self.assertEqual(hub.community(), hub.community())
            self.assertEqual(aggregate.call_count, 1)
            hub.version += 1
            hub.community()
            self.assertEqual(aggregate.call_count, 2)
            hub.data = None
            self.assertIsNone(hub.community())

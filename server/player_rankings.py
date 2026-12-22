"""Join private TeamSpeak identities to slots in the public confirmed-match feed."""
from collections import defaultdict
from contextlib import closing
from functools import lru_cache
import sqlite3

from rankings import SOURCE


@lru_cache(maxsize=1)
def _slots(source, revision):
    # The bot uses rollback journaling. Its database file changes on every commit.
    # Only cache complete reads, so a writer lock never poisons the next refresh.
    slots = defaultdict(list)
    with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro',
                                 uri=True, timeout=0.1)) as db:
        db.execute('BEGIN')
        # A rejected first draft can leave a file with no schema.
        if not db.execute('SELECT 1 FROM sqlite_master LIMIT 1').fetchone():
            return 0, {}
        # The public game list is exported separately, possibly a few seconds later.
        count = db.execute('SELECT count(*) FROM elo_matches').fetchone()[0]
        for uid, mid, team, position in db.execute("""
                SELECT p.uid, m.id, p.team, p.position
                FROM elo_matches m JOIN elo_players p ON p.match_id=m.id
                ORDER BY m.played, m.id"""):
            if (not isinstance(mid, int) or mid <= 0 or not isinstance(position, int)
                    or position < 0 or team not in ('A', 'B')):
                raise ValueError('Invalid roster slot')
            slots[uid].append([mid, 0 if team == 'A' else 1, position])
    return count, slots


def attach(profiles, pairs):
    """Only numeric positions leave the reader. Live aliases share the list profile."""
    try:
        stat = SOURCE.stat()
        revision = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
        count, slots = _slots(SOURCE, revision)
    except FileNotFoundError:
        count, slots = 0, {}  # The bot creates the database on its first ranked command.
    except (OSError, sqlite3.Error, ValueError):
        count, slots = None, None  # Preserve the rest of the profile and retry on the next update.

    for profile in profiles.values():
        profile['rankedCount'] = count
        profile['ranked'] = [] if count is not None and profile.get('archiveOnly') else None
    if slots is not None:
        for uid, row in pairs:
            profile = profiles.get(row.get('profile'))
            if profile is not None and uid:
                profile['ranked'] = slots.get(uid, [])

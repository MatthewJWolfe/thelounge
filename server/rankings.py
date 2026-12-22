"""Publish only confirmed, displayable rankings. The viewer never opens the bot DB."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile

import bot_elo

SOURCE = Path('/var/lib/lounge-bot/matches.sqlite3')
TARGET = Path('/opt/lounge-web/dist/rankings/index.json')
LEADER_FIELDS = ('rank', 'nickname', 'rating', 'wins', 'losses', 'draws')


def snapshot(source):
    try:
        source.stat()
    except FileNotFoundError:
        return {'games': []}
    games = {}
    teams = {}
    with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        # Standings and rosters must reflect the same commit even during confirmation.
        db.execute('BEGIN')
        # A rejected first draft can roll back schema creation, leaving an empty DB.
        if not db.execute('SELECT 1 FROM sqlite_master LIMIT 1').fetchone():
            return {'games': []}
        for row in db.execute("""SELECT id,game,title,played,result,score FROM elo_matches
                                 ORDER BY played DESC,id DESC"""):
            key = row['game']
            if key not in games:
                # Keep the latest spelling of each game and the bot's tie handling.
                leaders = [{field: p[field] for field in LEADER_FIELDS}
                           for p in bot_elo.leaders(db, key, limit=-1)]
                games[key] = dict(game=key, title=row['title'], leaders=leaders, matches=[])
            teams[row['id']] = [[], []]
            games[key]['matches'].append(dict(id=row['id'], played=row['played'],
                result=row['result'], score=row['score'], teams=teams[row['id']]))

        # One ordered pass for all rosters. Position zero is the captain.
        for row in db.execute("""SELECT match_id,team,position,nickname,before,change,after
                                 FROM elo_players ORDER BY match_id,team,position"""):
            side = teams[row['match_id']][('A', 'B').index(row['team'])]
            if row['position'] != len(side):
                raise ValueError('Incomplete roster')
            side.append(dict(nickname=row['nickname'], before=row['before'],
                             change=row['change'], after=row['after']))
        if any(not a or not b for a, b in teams.values()):
            raise ValueError('Missing team')
    return {'games': list(games.values())}


def export(source: Path, target: Path):
    data = json.dumps(snapshot(source), ensure_ascii=False, allow_nan=False,
                      separators=(',', ':')).encode()
    try:
        if target.read_bytes() == data:
            return False
    except FileNotFoundError:
        pass
    # Keep the old snapshot available through failures and concurrent HTTP reads.
    with NamedTemporaryFile(dir=target.parent, prefix='.rankings-', delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), 0o644)
            os.fsync(stream.fileno())
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    return True


if __name__ == '__main__':
    export(SOURCE, TARGET)

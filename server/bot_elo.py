"""Game-specific Elo and match history. The caller owns the SQLite transaction."""
import re

START = 1000
K = 32


def init(db):
    # executescript would commit the caller's pending changes.
    db.execute("""CREATE TABLE IF NOT EXISTS elo_matches (
        id INTEGER PRIMARY KEY CHECK (id > 0),
        game TEXT NOT NULL, title TEXT NOT NULL, played REAL NOT NULL,
        result TEXT NOT NULL CHECK (result IN ('A','B','draw')), delta INTEGER NOT NULL, score TEXT,
        reported_by TEXT NOT NULL, confirmed_by TEXT NOT NULL)""")
    db.execute("""CREATE INDEX IF NOT EXISTS elo_history
        ON elo_matches(game, played DESC, id DESC)""")
    db.execute("""CREATE TABLE IF NOT EXISTS elo_players (
        match_id INTEGER NOT NULL REFERENCES elo_matches(id), uid TEXT NOT NULL,
        team TEXT NOT NULL CHECK (team IN ('A','B')), position INTEGER NOT NULL,
        nickname TEXT NOT NULL, before INTEGER NOT NULL, change INTEGER NOT NULL, after INTEGER NOT NULL,
        PRIMARY KEY(match_id, uid), UNIQUE(match_id, team, position))""")
    db.execute("""CREATE TABLE IF NOT EXISTS elo_ratings (
        game TEXT NOT NULL, uid TEXT NOT NULL, nickname TEXT NOT NULL,
        rating INTEGER NOT NULL, wins INTEGER NOT NULL, losses INTEGER NOT NULL, draws INTEGER NOT NULL,
        PRIMARY KEY(game, uid))""")


def record(db, match_id, game, title, teams, result, now, reported_by, confirmed_by, score=None):
    """Store an approved result once. Position zero is each team's captain."""
    if (not isinstance(match_id, int) or match_id <= 0 or not game or not title
            or len(teams) != 2 or not all(teams) or abs(len(teams[0]) - len(teams[1])) > 1
            or result not in ('A', 'B', 'draw')):
        raise ValueError('Invalid match')
    if reported_by == confirmed_by or {reported_by, confirmed_by} != {team[0][0] for team in teams}:
        raise ValueError('Both captains must approve the result')
    if score is not None:
        if not re.fullmatch(r'[0-9]+-[0-9]+', score):
            raise ValueError('Invalid score')
        left, right = map(int, score.split('-'))
        if result != ('draw' if left == right else 'A' if left > right else 'B'):
            raise ValueError('Score and result disagree')
    ratings = {}
    for team in teams:
        for uid, _ in team:
            if not uid or uid in ratings:
                raise ValueError('Each player needs a distinct identity')
            row = db.execute('SELECT rating FROM elo_ratings WHERE game=? AND uid=?', (game, uid)).fetchone()
            ratings[uid] = row['rating'] if row else START
    a, b = (sum(ratings[uid] for uid, _ in team) / len(team) for team in teams)
    expected = 1 / (1 + 10 ** ((b - a) / 400))
    delta = round(K * ({'A': 1, 'B': 0, 'draw': .5}[result] - expected))
    # The primary key rejects repeat confirmations before any rating is updated.
    db.execute("""INSERT INTO elo_matches
        (id,game,title,played,result,delta,reported_by,confirmed_by,score) VALUES (?,?,?,?,?,?,?,?,?)""",
        (match_id, game, title, now, result, delta, reported_by, confirmed_by, score))
    for side, team, change in [('A', teams[0], delta), ('B', teams[1], -delta)]:
        for position, (uid, nickname) in enumerate(team):
            before = ratings[uid]
            after = before + change
            db.execute("""INSERT INTO elo_players
                (match_id,uid,team,position,nickname,before,change,after) VALUES (?,?,?,?,?,?,?,?)""",
                (match_id, uid, side, position, nickname, before, change, after))
            db.execute("""INSERT INTO elo_ratings
                (game,uid,nickname,rating,wins,losses,draws) VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(game,uid) DO UPDATE SET
                nickname=excluded.nickname, rating=excluded.rating, wins=wins+excluded.wins,
                losses=losses+excluded.losses, draws=draws+excluded.draws""",
                (game, uid, nickname, after, side == result, result not in (side, 'draw'), result == 'draw'))
    return delta


_LADDER = """SELECT rating,wins,losses,draws,nickname,rank FROM (
    SELECT *, RANK() OVER (ORDER BY rating DESC) AS rank FROM elo_ratings WHERE game=?)"""


def get(db, game, uid):
    row = db.execute(_LADDER + ' WHERE uid=?', (game, uid)).fetchone()
    return dict(row) if row else None


def leaders(db, game, limit=10):
    sql = _LADDER + ' ORDER BY rating DESC, nickname COLLATE NOCASE, uid LIMIT ?'
    return [dict(r) for r in db.execute(sql, (game, limit))]


def games(db, limit=20):
    return [r['title'] for r in db.execute("""SELECT title FROM (
        SELECT title,played,id,ROW_NUMBER() OVER (PARTITION BY game ORDER BY played DESC,id DESC) AS n
        FROM elo_matches) WHERE n=1 ORDER BY played DESC,id DESC LIMIT ?""", (limit,))]


_MATCH = """SELECT m.id,m.title,m.played,m.result,m.delta,m.score,
    a.nickname AS captain_a,b.nickname AS captain_b,p.team
    FROM elo_matches m
    JOIN elo_players a ON a.match_id=m.id AND a.team='A' AND a.position=0
    JOIN elo_players b ON b.match_id=m.id AND b.team='B' AND b.position=0
    LEFT JOIN elo_players p ON p.match_id=m.id AND p.uid=?"""


def recent(db, game, uid=None, limit=5):
    sql = _MATCH + """ WHERE m.game=? AND (? IS NULL OR p.uid IS NOT NULL)
        ORDER BY m.played DESC,m.id DESC LIMIT ?"""
    return [dict(r) for r in db.execute(sql, (uid, game, uid, limit))]


def detail(db, match_id):
    row = db.execute(_MATCH + ' WHERE m.id=?', (None, match_id)).fetchone()
    if not row:
        return None
    sql = """SELECT nickname,before,change,after FROM elo_players
        WHERE match_id=? AND team=? ORDER BY position"""
    teams = [[dict(r) for r in db.execute(sql, (match_id, side))] for side in ('A', 'B')]
    return dict(row, teams=teams)

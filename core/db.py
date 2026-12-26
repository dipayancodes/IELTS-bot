"""Tiny async SQLite wrapper. One file (data/bot.db), created automatically."""
from __future__ import annotations

from pathlib import Path

import aiosqlite

PATH = Path(__file__).resolve().parent.parent / "data" / "bot.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv(guild_id INTEGER, k TEXT, v TEXT, PRIMARY KEY(guild_id,k));
CREATE TABLE IF NOT EXISTS xp(guild_id INTEGER, user_id INTEGER, xp INTEGER DEFAULT 0, msgs INTEGER DEFAULT 0,
  voice_secs INTEGER DEFAULT 0, PRIMARY KEY(guild_id,user_id));
CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, user_id INTEGER,
  mod_id INTEGER, action TEXT, reason TEXT, created INTEGER, duration INTEGER, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS classes(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, kind TEXT, title TEXT,
  teacher_id INTEGER, channel_id INTEGER, start_ts INTEGER, duration INTEGER, description TEXT, event_id INTEGER,
  n30 INTEGER DEFAULT 0, n0 INTEGER DEFAULT 0, cancelled INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS streaks(guild_id INTEGER, user_id INTEGER, last_day TEXT, current INTEGER DEFAULT 0,
  best INTEGER DEFAULT 0, total INTEGER DEFAULT 0, PRIMARY KEY(guild_id,user_id));
CREATE TABLE IF NOT EXISTS homework(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, user_id INTEGER,
  task TEXT, msg_id INTEGER, status TEXT DEFAULT 'pending', band TEXT, marker_id INTEGER, created INTEGER);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, user_id INTEGER,
  thread_id INTEGER, subject TEXT, status TEXT DEFAULT 'open', claimed_by INTEGER, created INTEGER, closed INTEGER,
  closed_by INTEGER);
CREATE TABLE IF NOT EXISTS applications(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, user_id INTEGER,
  position TEXT, msg_id INTEGER, status TEXT DEFAULT 'pending', decided_by INTEGER, created INTEGER);
CREATE TABLE IF NOT EXISTS scoreclaims(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, user_id INTEGER,
  overall REAL, msg_id INTEGER, status TEXT DEFAULT 'pending', decided_by INTEGER, created INTEGER);
CREATE TABLE IF NOT EXISTS giveaways(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, channel_id INTEGER,
  msg_id INTEGER, prize TEXT, host_id INTEGER, winners INTEGER DEFAULT 1, end_ts INTEGER, min_level INTEGER DEFAULT 0,
  status TEXT DEFAULT 'running', winner_ids TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS giveaway_entries(giveaway_id INTEGER, user_id INTEGER, PRIMARY KEY(giveaway_id,user_id));
CREATE TABLE IF NOT EXISTS suggestions(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, user_id INTEGER,
  text TEXT, msg_id INTEGER, status TEXT DEFAULT 'open', note TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS suggestion_votes(suggestion_id INTEGER, user_id INTEGER, vote INTEGER,
  PRIMARY KEY(suggestion_id,user_id));
CREATE TABLE IF NOT EXISTS buddies(guild_id INTEGER, user_id INTEGER, kind TEXT, target REAL, test_date TEXT,
  availability TEXT, focus TEXT, about TEXT, msg_id INTEGER, created INTEGER, PRIMARY KEY(guild_id,user_id,kind));
CREATE TABLE IF NOT EXISTS xp_week(guild_id INTEGER, user_id INTEGER, week TEXT, xp INTEGER DEFAULT 0,
  PRIMARY KEY(guild_id,user_id,week));
CREATE TABLE IF NOT EXISTS challenge_done(guild_id INTEGER, user_id INTEGER, week TEXT, PRIMARY KEY(guild_id,user_id,week));
CREATE TABLE IF NOT EXISTS ai_usage(guild_id INTEGER, user_id INTEGER, day TEXT, kind TEXT, n INTEGER DEFAULT 0,
  PRIMARY KEY(guild_id,user_id,day,kind));
CREATE TABLE IF NOT EXISTS temp_rooms(channel_id INTEGER PRIMARY KEY, guild_id INTEGER, owner_id INTEGER, kind TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS profiles(guild_id INTEGER, user_id INTEGER, exam TEXT, target TEXT, weak TEXT, timing TEXT,
  test_date TEXT, td_sent INTEGER DEFAULT -1, updated INTEGER, PRIMARY KEY(guild_id,user_id));
CREATE TABLE IF NOT EXISTS progress(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, user_id INTEGER, kind TEXT,
  l REAL, r REAL, w REAL, s REAL, overall REAL, note TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS invites(guild_id INTEGER, user_id INTEGER, inviter_id INTEGER, code TEXT, joined INTEGER,
  counted INTEGER DEFAULT 0, PRIMARY KEY(guild_id,user_id));
CREATE TABLE IF NOT EXISTS class_extra(class_id INTEGER PRIMARY KEY, capacity INTEGER DEFAULT 0, msg_id INTEGER,
  dm_sent INTEGER DEFAULT 0, xp_done INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS class_rsvp(class_id INTEGER, user_id INTEGER, waitlist INTEGER DEFAULT 0, created INTEGER,
  PRIMARY KEY(class_id,user_id));
CREATE TABLE IF NOT EXISTS class_attend(class_id INTEGER, user_id INTEGER, secs INTEGER DEFAULT 0, PRIMARY KEY(class_id,user_id));

CREATE TABLE IF NOT EXISTS vocab(user_id INTEGER, word TEXT, meaning TEXT, box INTEGER DEFAULT 0, due INTEGER, created INTEGER, PRIMARY KEY(user_id, word));
CREATE TABLE IF NOT EXISTS quiz_q(msg_id INTEGER PRIMARY KEY, guild_id INTEGER, idx INTEGER, day TEXT);
CREATE TABLE IF NOT EXISTS quiz_ans(msg_id INTEGER, user_id INTEGER, choice INTEGER, correct INTEGER, PRIMARY KEY(msg_id, user_id));
CREATE TABLE IF NOT EXISTS resources(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, title TEXT, url TEXT, tags TEXT, added_by INTEGER, created INTEGER);
CREATE TABLE IF NOT EXISTS mod_notes(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, user_id INTEGER, mod_id INTEGER, note TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS sched_posts(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, channel_id INTEGER, author_id INTEGER, text TEXT, due INTEGER, done INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS thanks(guild_id INTEGER, giver INTEGER, receiver INTEGER, created INTEGER);
CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, user_id INTEGER, channel_id INTEGER, text TEXT, due INTEGER, done INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS member_log(guild_id INTEGER, user_id INTEGER, kind TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS ticket_rating(ticket_id INTEGER PRIMARY KEY, guild_id INTEGER, user_id INTEGER, rating INTEGER, created INTEGER);
CREATE TABLE IF NOT EXISTS listening_items(id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, title TEXT, section INTEGER,
  filename TEXT, questions TEXT, answers TEXT, transcript TEXT, source TEXT, added_by INTEGER, created INTEGER,
  used_day TEXT, ans_done INTEGER DEFAULT 0);
"""


class DB:
    def __init__(self, path: Path = PATH) -> None:
        self.path = Path(path)
        self.conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = await aiosqlite.connect(self.path)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA journal_mode=WAL")
        await self.conn.executescript(SCHEMA)
        await self.conn.commit()

    async def close(self) -> None:
        if self.conn:
            await self.conn.close()

    async def run(self, sql: str, *args) -> int:
        cur = await self.conn.execute(sql, args)
        await self.conn.commit()
        return cur.lastrowid

    async def one(self, sql: str, *args):
        async with self.conn.execute(sql, args) as cur:
            return await cur.fetchone()

    async def all(self, sql: str, *args):
        async with self.conn.execute(sql, args) as cur:
            return await cur.fetchall()

    async def get(self, guild_id: int, key: str, default: str | None = None) -> str | None:
        row = await self.one("SELECT v FROM kv WHERE guild_id=? AND k=?", guild_id, key)
        return row["v"] if row else default

    async def put(self, guild_id: int, key: str, value: str) -> None:
        await self.run("INSERT INTO kv(guild_id,k,v) VALUES(?,?,?) "
                       "ON CONFLICT(guild_id,k) DO UPDATE SET v=excluded.v", guild_id, key, value)

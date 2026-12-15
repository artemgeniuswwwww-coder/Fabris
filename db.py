"""Хранилище: PostgreSQL, если задан DATABASE_URL, иначе локальный SQLite."""
import os
import sqlite3

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users(
        chat_id BIGINT, user_id BIGINT, name TEXT, username TEXT,
        msgs BIGINT DEFAULT 0, rep BIGINT DEFAULT 0, coins BIGINT DEFAULT 100,
        warns BIGINT DEFAULT 0, last_bonus BIGINT DEFAULT 0, last_farm BIGINT DEFAULT 0,
        last_rep BIGINT DEFAULT 0, PRIMARY KEY(chat_id, user_id))""",
    """CREATE TABLE IF NOT EXISTS settings(
        chat_id BIGINT PRIMARY KEY, welcome TEXT, rules TEXT,
        antispam BIGINT DEFAULT 1, antilink BIGINT DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS marriages(
        chat_id BIGINT, a BIGINT, b BIGINT, since BIGINT, PRIMARY KEY(chat_id, a))""",
    """CREATE TABLE IF NOT EXISTS notes(
        chat_id BIGINT, name TEXT, body TEXT, PRIMARY KEY(chat_id, name))""",
    """CREATE TABLE IF NOT EXISTS info(
        chat_id BIGINT, user_id BIGINT, first_seen BIGINT, last_seen BIGINT,
        about TEXT, plus BIGINT DEFAULT 0, PRIMARY KEY(chat_id, user_id))""",
    """CREATE TABLE IF NOT EXISTS activity(
        chat_id BIGINT, user_id BIGINT, day BIGINT, total BIGINT, PRIMARY KEY(chat_id, user_id, day))""",
    """CREATE TABLE IF NOT EXISTS awards(
        chat_id BIGINT, user_id BIGINT, title TEXT, PRIMARY KEY(chat_id, user_id, title))""",
    """CREATE TABLE IF NOT EXISTS clubs(
        chat_id BIGINT, name TEXT, user_id BIGINT, PRIMARY KEY(chat_id, name, user_id))""",
    """CREATE TABLE IF NOT EXISTS bookmarks(
        chat_id BIGINT, user_id BIGINT, name TEXT, url TEXT, PRIMARY KEY(chat_id, user_id, name))""",
    """CREATE TABLE IF NOT EXISTS ranks(
        chat_id BIGINT, user_id BIGINT, level BIGINT, PRIMARY KEY(chat_id, user_id))""",
    """CREATE TABLE IF NOT EXISTS access(
        chat_id BIGINT, cmd TEXT, level BIGINT, PRIMARY KEY(chat_id, cmd))""",
    """CREATE TABLE IF NOT EXISTS triggers(
        chat_id BIGINT, phrase TEXT, action TEXT, seconds BIGINT, PRIMARY KEY(chat_id, phrase))""",
    """CREATE TABLE IF NOT EXISTS custom_rp(
        chat_id BIGINT, name TEXT, emoji TEXT, verb TEXT, PRIMARY KEY(chat_id, name))""",
]


class DB:
    def __init__(self, url=None, path="bot.db"):
        self.url = url if url is not None else os.getenv("DATABASE_URL")
        self.path = path
        self.connect()
        for statement in SCHEMA:
            self.run(statement)

    def connect(self):
        if self.url:
            import psycopg
            self.conn = psycopg.connect(self.url, autocommit=True)
        else:
            self.conn = sqlite3.connect(self.path, isolation_level=None)

    def run(self, sql, args=()):
        if self.url:
            sql = sql.replace("?", "%s")
            # бесплатные базы рвут простаивающие соединения
            if self.conn.closed or self.conn.broken:
                self.connect()
        cur = self.conn.cursor()
        try:
            cur.execute(sql, args)
        except Exception:
            if not self.url or not (self.conn.closed or self.conn.broken):
                raise
            self.connect()
            cur = self.conn.cursor()
            cur.execute(sql, args)
        return cur.fetchall() if cur.description else []

    def one(self, sql, args=()):
        rows = self.run(sql, args)
        return rows[0] if rows else None

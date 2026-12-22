"""One transaction per tool. Strictly local SQLite or durable pooled Postgres."""

import os, sqlite3
from contextlib import contextmanager, closing
from fastapi import HTTPException
import psycopg
from psycopg_pool import ConnectionPool

url = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
deployed = bool(os.getenv("VERCEL"))
db = os.getenv("TWIGGY_DB", "twiggy.db")
pool = (
    ConnectionPool(
        url,
        min_size=0,
        max_size=4,
        timeout=6,
        open=False,
        kwargs={"prepare_threshold": None, "connect_timeout": 5},
        check=ConnectionPool.check_connection,
    )
    if url
    else None
)
blob = not pool and bool(os.getenv("BLOB_READ_WRITE_TOKEN"))
if not pool and not deployed and not blob:
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript("""create table if not exists users(id integer primary key,email text unique,pw text,state text);
     create table if not exists sessions(token text primary key,uid integer,expiry real);""")


class PG:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=()):
        return self.conn.execute(sql.replace("?", "%s"), params)


@contextmanager
def transaction(write=True):
    if pool:
        pool.open()
        with pool.connection() as conn:
            yield PG(conn)
    elif deployed:
        raise HTTPException(503, "Database not configured")
    else:
        with closing(sqlite3.connect(db)) as conn, conn:
            if write:
                conn.execute("begin immediate")
            yield conn


integrity = (sqlite3.IntegrityError, psycopg.IntegrityError)
errors = (sqlite3.Error, psycopg.Error)

"""The Database class (PyMySQL), as in the module lesson. Each request borrows one connection
from a small pool and gives it back at the end (app/connection_pool.py)."""
from contextlib import contextmanager

import pymysql
from flask import current_app, g

from app.connection_pool import ConnectionPool


# All times in UTC, and READ COMMITTED instead of MySQL's default REPEATABLE READ. The default
# also locks the gaps between rows, so when a class pressed Submit together the transactions
# blocked each other and MySQL cancelled some of them as deadlocks (docs/results/README.md).
SESSION_SETTINGS = ("SET SESSION time_zone = '+00:00',"
                    " SESSION transaction_isolation = 'READ-COMMITTED'")


def _pool(app):
    """The app's pool, made on first use. Each app (and so each test) has its own."""
    pool = app.extensions.get("db_pool")
    if pool is None:        # setdefault: if two threads get here together, both use the same one
        pool = app.extensions.setdefault("db_pool", ConnectionPool(
            lambda: _open_connection(app.config), app.config["DB_POOL_SIZE"]))
    return pool


def _open_connection(cfg):
    return pymysql.connect(
        host=cfg["MYSQL_HOST"],
        port=cfg["MYSQL_PORT"],
        user=cfg["MYSQL_USER"],
        password=cfg["MYSQL_PASSWORD"],
        database=cfg["MYSQL_DATABASE"],
        cursorclass=pymysql.cursors.DictCursor,   # rows come back as dicts
        autocommit=False,
        charset="utf8mb4",
        init_command=SESSION_SETTINGS,
    )


def close_pool(app):
    """Close the app's free connections (the tests do this before the next test starts)."""
    pool = app.extensions.pop("db_pool", None)
    if pool is not None:
        pool.close()


class Database:
    def __init__(self):
        self.__pool = _pool(current_app)
        self.__connection = self.__pool.take()
        self.__depth    = 0   # how many transaction() blocks are open right now

    def fetch_one(self, sql, params=()):
        with self.__connection.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()

    def fetch_all(self, sql, params=()):
        with self.__connection.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    def execute(self, sql, params=()):
        """INSERT / UPDATE / DELETE. Returns the new row id for INSERTs. Does NOT commit."""
        with self.__connection.cursor() as cur:
            cur.execute(sql, params)
            return cur.lastrowid

    @contextmanager
    def transaction(self):
        """Everything inside commits together, or rolls back together on an error.

        A transaction() opened inside another one joins it: only the outermost block
        commits. That lets a change and its audit_log row be saved together.
        """
        self.__depth += 1
        try:
            yield self
            if self.__depth == 1:
                self.__connection.commit()
        except Exception:
            if self.__depth == 1:
                self.__connection.rollback()
            raise
        finally:
            self.__depth -= 1

    def close(self):
        """Give the connection back. Anything that was never committed is thrown away."""
        connection, self.__connection = self.__connection, None
        if connection is not None:
            self.__pool.give_back(connection)


def get_db():
    """One connection per request, reused by every model."""
    if "db" not in g:
        g.db = Database()
    return g.db


def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()

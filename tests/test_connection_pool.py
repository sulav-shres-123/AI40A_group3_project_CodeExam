"""The PyMySQL connection pool: connections are reused, and nothing leaks between requests."""
import threading

import pymysql
import pytest

from app.connection_pool import ConnectionPool
from app.database import Database, get_db
from app.models.user import User
from tests.conftest import STUDENT

COUNT = "SELECT COUNT(*) AS n FROM users"
RENAME = "UPDATE users SET name = 'Unsaved' WHERE email = %s"


def server_id(db):
    """MySQL's own number for this connection."""
    return db.fetch_one("SELECT CONNECTION_ID() AS id")["id"]


def test_the_next_request_reuses_the_connection(app):
    with app.app_context():
        first = server_id(get_db())
    with app.app_context():
        assert server_id(get_db()) == first


def test_two_requests_at_once_never_share_a_connection(app):
    with app.app_context():
        one, two = Database(), Database()
        try:
            assert server_id(one) != server_id(two)
        finally:
            one.close()
            two.close()


def test_unsaved_changes_are_gone_when_the_connection_is_reused(app):
    with app.app_context():
        first = server_id(get_db())
        get_db().execute(RENAME, (STUDENT["email"],))       # no transaction(), so never saved
    with app.app_context():
        assert server_id(get_db()) == first
        assert User.find_by_email(STUDENT["email"]).name == STUDENT["name"]


def test_a_reused_connection_sees_what_others_saved_since(app):
    with app.app_context():
        before = get_db().fetch_one(COUNT)["n"]
        other = Database()
        with other.transaction():
            other.execute("INSERT INTO users (name, email, password_hash, role)"
                          " VALUES ('New', 'new@test.local', 'x', 'student')")
        other.close()
    with app.app_context():
        assert get_db().fetch_one(COUNT)["n"] == before + 1


def test_a_connection_mysql_has_closed_is_replaced(app):
    """MySQL restarted, or closed a connection that was idle for hours."""
    with app.app_context():
        first = server_id(get_db())
    with app.app_context():
        killer = pymysql.connect(host=app.config["MYSQL_HOST"], port=app.config["MYSQL_PORT"],
                                 user=app.config["MYSQL_USER"],
                                 password=app.config["MYSQL_PASSWORD"])
        with killer.cursor() as cur:
            cur.execute(f"KILL {int(first)}")
        killer.close()
        assert server_id(get_db()) != first                 # no error for the visitor


def test_a_page_error_still_gives_the_connection_back(app):
    with pytest.raises(RuntimeError):
        with app.app_context():
            get_db()
            raise RuntimeError("the page crashed")
    assert app.extensions["db_pool"].free_count == 1


def test_a_closed_database_object_cannot_be_used_again(app):
    with app.app_context():
        db = Database()
        db.close()
        db.close()                                          # harmless twice
        with pytest.raises(AttributeError):
            db.fetch_one("SELECT 1")
    assert app.extensions["db_pool"].free_count == 1        # and it went back only once


class FakeConnection:
    def __init__(self):
        self.closed = False

    def ping(self, reconnect):
        assert reconnect is False

    def rollback(self):
        pass

    def close(self):
        self.closed = True


def test_only_the_wanted_number_of_free_connections_is_kept():
    pool = ConnectionPool(FakeConnection, size=2)
    taken = [pool.take() for _ in range(5)]                 # never waits, even above the size
    for connection in taken:
        pool.give_back(connection)
    assert pool.free_count == 2
    assert [connection.closed for connection in taken] == [False, False, True, True, True]
    pool.close()
    assert all(connection.closed for connection in taken)


def test_size_zero_turns_pooling_off():
    pool = ConnectionPool(FakeConnection, size=0)
    connection = pool.take()
    pool.give_back(connection)
    assert connection.closed and pool.free_count == 0


def test_many_threads_never_hold_the_same_connection():
    pool, in_use, clashes, lock = ConnectionPool(FakeConnection, size=8), set(), [], threading.Lock()

    def visitor():
        for _ in range(300):
            connection = pool.take()
            with lock:
                if id(connection) in in_use:
                    clashes.append(connection)
                in_use.add(id(connection))
            with lock:
                in_use.discard(id(connection))
            pool.give_back(connection)

    threads = [threading.Thread(target=visitor) for _ in range(16)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert clashes == []

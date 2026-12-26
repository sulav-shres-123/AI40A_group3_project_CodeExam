"""A small pool of open MySQL connections, written with PyMySQL only.

Opening a connection means a network handshake and a password check, which costs far more than
most of our queries (docs/results/README.md). So a request borrows an open connection and gives
it back at the end, and the next request uses the same one.

The rules that make this safe:
- a connection belongs to one request at a time; take() removes it from the pool
- it is rolled back before it goes back, so no request can see another's unsaved changes
- it is checked before it is reused, so a MySQL restart doesn't break the next page
- the pool never makes a request wait: if no connection is free, it opens a new one. The web
  server has a fixed number of threads, and that is what limits how many can be open at once
"""
import threading

import pymysql


class ConnectionPool:
    def __init__(self, open_connection, size):
        self.__open = open_connection       # called with no arguments when a new one is needed
        self.__size = size                  # how many free ones to keep; 0 = no pooling
        self.__free = []                    # last in, first out: the most recently used
        self.__lock = threading.Lock()

    def take(self):
        """An open connection for the caller alone: a free one that still works, or a new one."""
        while True:
            with self.__lock:
                connection = self.__free.pop() if self.__free else None
            if connection is None:
                return self.__open()
            try:
                connection.ping(reconnect=False)
                return connection
            except (pymysql.err.Error, OSError):
                self.__discard(connection)      # MySQL closed it; try the next one

    def give_back(self, connection):
        """Undo anything unsaved, then keep the connection for the next request."""
        try:
            connection.rollback()
        except (pymysql.err.Error, OSError):
            self.__discard(connection)
            return
        with self.__lock:
            if len(self.__free) < self.__size:
                self.__free.append(connection)
                return
        self.__discard(connection)              # enough free ones already

    def close(self):
        """Close every free connection."""
        with self.__lock:
            free, self.__free = self.__free, []
        for connection in free:
            self.__discard(connection)

    @property
    def free_count(self):
        with self.__lock:
            return len(self.__free)

    @staticmethod
    def __discard(connection):
        try:
            connection.close()
        except (pymysql.err.Error, OSError):
            pass                                # it was already broken

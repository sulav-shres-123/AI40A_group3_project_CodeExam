"""A small per-user rate limiter (US-15: "Run" may not flood the Judge0 sandbox).

Each user may do `limit` actions in any rolling window of `window` seconds. The record is
kept in memory, in the Flask app, so it resets when the server restarts. That is enough
for one server process, which is how CodeExam runs; several processes would each count
separately.

    limiter = RateLimiter(limit=10, window=60)
    wait = limiter.hit(user_id)     # 0 = allowed (and counted); > 0 = refused, wait this long
"""
import math
import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, limit, window=60.0, clock=time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock              # tests pass a fake clock
        self._hits = defaultdict(deque)  # user id -> times of their recent actions
        self._lock = threading.Lock()

    def hit(self, key):
        """Count one action for `key` if allowed. Returns 0 when allowed, or the whole
        number of seconds to wait before the next action is allowed."""
        now = self.clock()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= self.window:
                hits.popleft()          # forget actions older than the window
            if len(hits) >= self.limit:
                return max(1, math.ceil(self.window - (now - hits[0])))
            hits.append(now)
            return 0


def limiter_for(app, name, limit, window=60.0):
    """The app's limiter called `name`, made on first use. Kept in app.extensions so each
    app (and so each test) has its own."""
    limiters = app.extensions.setdefault("rate_limiters", {})
    if name not in limiters:
        limiters[name] = RateLimiter(limit, window)
    limiters[name].limit = limit        # follow the current config setting
    return limiters[name]

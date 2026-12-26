"""A small rate limiter: "Run" may not flood the Judge0 sandbox (US-15), and nobody may keep
guessing passwords at the login page (US-01).

Each key (a user id, or an address and email) may do `limit` actions in any rolling window of `window` seconds. The record is
kept in memory, in the Flask app, so it resets when the server restarts. That is enough
for one server process, which is how CodeExam runs; several processes would each count
separately.

    limiter = RateLimiter(limit=10, window=60)
    wait = limiter.hit(user_id)     # 0 = allowed (and counted); > 0 = refused, wait this long
    wait = limiter.wait(user_id)    # the same answer without counting an action
"""
import math
import threading
import time
from collections import defaultdict, deque


MAX_KEYS = 10_000       # above this, forget keys with nothing recent (they cost memory)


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
            if len(self._hits) > MAX_KEYS:
                self._forget_old_keys(now)
            return 0

    def wait(self, key):
        """Seconds until `key` may act again (0 = now), without counting anything."""
        now = self.clock()
        with self._lock:
            recent = [when for when in self._hits.get(key, ()) if now - when < self.window]
            if len(recent) < self.limit:
                return 0
            return max(1, math.ceil(self.window - (now - recent[0])))

    def forget(self, key):
        """Start `key` again from nothing (a successful login clears its failures)."""
        with self._lock:
            self._hits.pop(key, None)

    def _forget_old_keys(self, now):
        for key in [key for key, hits in self._hits.items()
                    if not hits or now - hits[-1] >= self.window]:
            del self._hits[key]


def limiter_for(app, name, limit, window=60.0):
    """The app's limiter called `name`, made on first use. Kept in app.extensions so each
    app (and so each test) has its own."""
    limiters = app.extensions.setdefault("rate_limiters", {})
    if name not in limiters:
        limiters[name] = RateLimiter(limit, window)
    limiters[name].limit = limit        # follow the current config setting
    return limiters[name]

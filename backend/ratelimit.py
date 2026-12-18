"""Login rate limit: too many failed logins lock that username+IP for a while.

By default in memory (one server process; a restart forgets everything). If RATELIMIT_DB is set to a file path, the counters live in a
small SQLite file instead, so a restart does not unlock an attacker and several worker processes on one machine share the same limits.
(Several MACHINES would still need Redis or a shared database.)
"""
import os
import sqlite3
import threading
import time

MAX_FAILS = 5
WINDOW_SECONDS = 300      # failures are counted over 5 minutes
LOCK_SECONDS = 300        # then locked for 5 minutes

_lock = threading.Lock()
_fails = {}               # key -> list of failure timestamps
_locked_until = {}        # key -> unix time


def _key(username, ip):
    return f"{(username or '').lower()}|{ip}"


def _db():
    path = os.environ.get("RATELIMIT_DB")
    if not path:
        return None
    c = sqlite3.connect(path, timeout=5, isolation_level=None)
    c.execute("CREATE TABLE IF NOT EXISTS rl_fails (k TEXT NOT NULL, t REAL NOT NULL)")
    c.execute("CREATE INDEX IF NOT EXISTS rl_fails_k ON rl_fails (k)")
    c.execute("CREATE TABLE IF NOT EXISTS rl_locks (k TEXT PRIMARY KEY, until REAL NOT NULL)")
    return c


def check(username, ip):
    """Return seconds left if locked, else 0."""
    k = _key(username, ip)
    c = _db()
    if c:
        try:
            r = c.execute("SELECT until FROM rl_locks WHERE k=?", (k,)).fetchone()
            left = (r[0] - time.time()) if r else 0
            if left > 0:
                return int(left) + 1
            if r:
                c.execute("DELETE FROM rl_locks WHERE k=?", (k,))
            return 0
        finally:
            c.close()
    with _lock:
        left = _locked_until.get(k, 0) - time.time()
        if left > 0:
            return int(left) + 1
        _locked_until.pop(k, None)
        return 0


def fail(username, ip, max_fails=MAX_FAILS):
    k = _key(username, ip)
    now = time.time()
    c = _db()
    if c:
        try:
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM rl_fails WHERE k=? AND t<?", (k, now - WINDOW_SECONDS))
            c.execute("INSERT INTO rl_fails VALUES (?,?)", (k, now))
            n = c.execute("SELECT count(*) FROM rl_fails WHERE k=?", (k,)).fetchone()[0]
            if n >= max_fails:
                c.execute("INSERT OR REPLACE INTO rl_locks VALUES (?,?)", (k, now + LOCK_SECONDS))
                c.execute("DELETE FROM rl_fails WHERE k=?", (k,))
            c.execute("COMMIT")
        finally:
            c.close()
        return
    with _lock:
        recent = [t for t in _fails.get(k, []) if now - t < WINDOW_SECONDS] + [now]
        _fails[k] = recent
        if len(recent) >= max_fails:
            _locked_until[k] = now + LOCK_SECONDS
            _fails[k] = []


def success(username, ip):
    k = _key(username, ip)
    c = _db()
    if c:
        try:
            c.execute("DELETE FROM rl_fails WHERE k=?", (k,)); c.execute("DELETE FROM rl_locks WHERE k=?", (k,))
        finally:
            c.close()
        return
    with _lock:
        _fails.pop(k, None)
        _locked_until.pop(k, None)


def reset():
    c = _db()
    if c:
        try:
            c.execute("DELETE FROM rl_fails"); c.execute("DELETE FROM rl_locks")
        finally:
            c.close()
    with _lock:
        _fails.clear()
        _locked_until.clear()

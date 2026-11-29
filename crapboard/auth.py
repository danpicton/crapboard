"""Shared browser authentication, independent of the HTTPS entry point."""

import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse


SESSION_SECONDS = 30 * 24 * 60 * 60
COOKIE_NAME = "__Host-crapboard"


def _passphrase_hash(passphrase, salt):
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, 600_000)


def _valid_origin(value):
    parsed = urlparse(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.password is not None
            or parsed.path or parsed.params or parsed.query or parsed.fragment
            or value != f"https://{parsed.netloc}"):
        raise ValueError("Allowed origins must be HTTPS addresses without paths")
    try:
        parsed.port
    except ValueError as error:
        raise ValueError("Allowed origin has an invalid port") from error
    return f"https://{parsed.netloc.lower()}"


class BrowserAuth:
    """One shared passphrase, persisted sessions, and two independent browser origins."""

    def __init__(self, data_dir, secret_file, origins, *, clock=time.time):
        self.origins = frozenset(_valid_origin(origin) for origin in origins)
        if not self.origins:
            raise ValueError("At least one allowed HTTPS origin is required")
        self.host_origins = {urlparse(origin).netloc.lower(): origin for origin in self.origins}
        if len(self.host_origins) != len(self.origins):
            raise ValueError("Allowed origins must have distinct hostnames")
        path = Path(secret_file).expanduser().resolve()
        if not path.is_file():
            raise ValueError("Auth secret file does not exist")
        passphrase = path.read_text(encoding="utf-8").rstrip("\r\n")
        if len(passphrase) < 12:
            raise ValueError("Auth passphrase must contain at least 12 characters")
        self.clock = clock
        self.lock = threading.RLock()
        self.failed_attempts = 0
        self.next_attempt = 0.0
        self.database_path = Path(data_dir) / "browser-auth.sqlite3"
        with self.lock, closing(sqlite3.connect(self.database_path)) as database, database:
            database.execute("CREATE TABLE IF NOT EXISTS metadata "
                             "(key TEXT PRIMARY KEY, value BLOB NOT NULL)")
            database.execute("CREATE TABLE IF NOT EXISTS sessions "
                             "(token_hash TEXT PRIMARY KEY, origin TEXT NOT NULL, "
                             "csrf TEXT NOT NULL, expires INTEGER NOT NULL)")
            row = database.execute("SELECT value FROM metadata WHERE key = 'salt'").fetchone()
            salt = row[0] if row else secrets.token_bytes(32)
            verifier = _passphrase_hash(passphrase, salt)
            old = database.execute("SELECT value FROM metadata WHERE key = 'verifier'").fetchone()
            if old is None or not hmac.compare_digest(old[0], verifier):
                database.execute("DELETE FROM sessions")
            database.execute("INSERT OR REPLACE INTO metadata VALUES ('salt', ?)", (salt,))
            database.execute("INSERT OR REPLACE INTO metadata VALUES ('verifier', ?)", (verifier,))
        self.salt = salt
        self.verifier = verifier

    def origin_for_host(self, host):
        return self.host_origins.get(host.lower())

    def source_matches(self, headers, origin):
        source = headers.get("Origin")
        if source is not None:
            return source == origin
        referer = headers.get("Referer")
        if not referer:
            return False
        parsed = urlparse(referer)
        return f"{parsed.scheme}://{parsed.netloc}" == origin

    def sign_in(self, passphrase, origin):
        now = self.clock()
        with self.lock:
            if now < self.next_attempt:
                return None, max(1, int(self.next_attempt - now) + 1)
            valid = hmac.compare_digest(_passphrase_hash(passphrase, self.salt), self.verifier)
            if not valid:
                self.failed_attempts += 1
                if self.failed_attempts >= 3:
                    self.next_attempt = now + min(30, 2 ** (self.failed_attempts - 3))
                return None, 0
            self.failed_attempts = 0
            self.next_attempt = 0.0
            token = secrets.token_urlsafe(32)
            csrf = secrets.token_urlsafe(32)
            with closing(sqlite3.connect(self.database_path)) as database, database:
                database.execute("DELETE FROM sessions WHERE expires <= ?", (int(now),))
                database.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)",
                                 (hashlib.sha256(token.encode()).hexdigest(), origin, csrf,
                                  int(now) + SESSION_SECONDS))
            return token, 0

    def session(self, token, origin):
        if not token:
            return None
        digest = hashlib.sha256(token.encode()).hexdigest()
        with self.lock, closing(sqlite3.connect(self.database_path)) as database:
            row = database.execute("SELECT csrf, expires FROM sessions "
                                   "WHERE token_hash = ? AND origin = ?", (digest, origin)).fetchone()
        if row is None or row[1] <= self.clock():
            return None
        return {"token": token, "csrf": row[0], "expires": row[1]}

    def sign_out(self, token):
        if not token:
            return
        digest = hashlib.sha256(token.encode()).hexdigest()
        with self.lock, closing(sqlite3.connect(self.database_path)) as database, database:
            database.execute("DELETE FROM sessions WHERE token_hash = ?", (digest,))

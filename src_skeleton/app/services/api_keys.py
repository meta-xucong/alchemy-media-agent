"""Revocable V3 access credentials bound to existing Veyra user IDs.

No account, password, balance, billing or generation state lives here.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Literal

V2ResponseMode = Literal["full", "compact"]
PREFIX = "alk_v3_"
LIVE_PREFIX = "alk_live_"
_TOKEN = re.compile(r"^alk_(?:v3|live)_[A-Za-z0-9_-]{43}$")
ALL_SURFACES = ("v1", "v2", "v3", "lab")
MAX_ACTIVE_KEYS = 5
KEY_DB_WAIT_SECONDS = 5
DEFAULT_LIFETIME_DAYS = None
AVAILABLE_LIFETIME_DAYS = (30, 90, 180, 365)
# Existing SQLite databases declare expires_at NOT NULL. Zero is the stable
# storage sentinel for a key that does not expire; public responses expose it
# as expires_at=null.
NEVER_EXPIRES = 0.0


class KeyAccessError(ValueError):
    def __init__(self, code: str, status: int = 401):
        super().__init__(code)
        self.code, self.status = code, status


def _iso(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat() if value is not None else None


class ApiKeyStore:
    def __init__(self, path: Path, *, clock=time.time):
        self.path, self.clock = Path(path), clock

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        connection = sqlite3.connect(self.path, timeout=KEY_DB_WAIT_SECONDS)
        try:
            connection.row_factory = sqlite3.Row
            if os.name != "nt":
                self.path.chmod(0o600)
            connection.execute("""CREATE TABLE IF NOT EXISTS access_keys (
                id TEXT PRIMARY KEY, owner_id INTEGER NOT NULL, name TEXT NOT NULL,
                digest TEXT UNIQUE NOT NULL, masked TEXT NOT NULL,
                created_at REAL NOT NULL, expires_at REAL NOT NULL,
                revoked_at REAL, revoked_by INTEGER, last_used_at REAL,
                request_count INTEGER NOT NULL DEFAULT 0,
                surfaces TEXT NOT NULL DEFAULT '[\"v3\"]',
                v2_response_mode TEXT NOT NULL DEFAULT 'full')""")
            columns = {row[1] for row in connection.execute("PRAGMA table_info(access_keys)")}
            if not {"surfaces", "v2_response_mode"} <= columns:
                # Another worker may finish migrating while we wait for the lock.
                connection.execute("BEGIN IMMEDIATE")
                columns = {row[1] for row in connection.execute("PRAGMA table_info(access_keys)")}
                if "surfaces" not in columns:
                    connection.execute("ALTER TABLE access_keys ADD COLUMN surfaces TEXT NOT NULL DEFAULT '[\"v3\"]'")
                if "v2_response_mode" not in columns:
                    connection.execute("ALTER TABLE access_keys ADD COLUMN v2_response_mode TEXT NOT NULL DEFAULT 'full'")
            connection.execute("CREATE INDEX IF NOT EXISTS access_keys_owner ON access_keys(owner_id)")
            connection.commit()
            with connection:
                yield connection
        finally:
            connection.close()

    def _public(self, row):
        result = {k: row[k] for k in ("id", "owner_id", "name", "masked", "request_count")}
        result.update({k: _iso(row[k]) for k in ("created_at", "revoked_at", "last_used_at")})
        result["expires_at"] = None if row["expires_at"] == NEVER_EXPIRES else _iso(row["expires_at"])
        result["status"] = "revoked" if row["revoked_at"] is not None else (
            "expired" if row["expires_at"] != NEVER_EXPIRES and row["expires_at"] <= self.clock() else "active")
        result.update(self._options(row))
        return result

    @staticmethod
    def _options(row):
        try:
            surfaces = json.loads(row["surfaces"] or "[\"v3\"]")
        except (TypeError, ValueError):
            surfaces = ["v3"]
        allowed = [item for item in surfaces if item in ALL_SURFACES]
        compact = "v2" in allowed and row["v2_response_mode"] == "compact"
        return {"surfaces": allowed, "v2_response_mode": "compact" if compact else "full"}

    def create(
        self,
        owner_id: int,
        name: str,
        surfaces: list[str] | tuple[str, ...] | None = None,
        expires_in_days: int | None = DEFAULT_LIFETIME_DAYS,
        v2_response_mode: V2ResponseMode = "compact",
    ):
        if type(owner_id) is not int or owner_id <= 0:
            raise KeyAccessError("account_required")
        if not isinstance(name, str) or len(name) > 50 or any(ord(c) < 32 for c in name):
            raise KeyAccessError("invalid_key_name", 400)
        name = name.strip() or "My API"
        selected = tuple(sorted({str(item).strip().lower() for item in (surfaces or ALL_SURFACES) if str(item).strip()}))
        if not selected or any(item not in ALL_SURFACES for item in selected):
            raise KeyAccessError("invalid_key_surfaces", 400)
        if v2_response_mode not in ("full", "compact"):
            raise KeyAccessError("invalid_v2_response_mode", 400)
        if expires_in_days is not None and (
            type(expires_in_days) is not int or expires_in_days not in AVAILABLE_LIFETIME_DAYS
        ):
            raise KeyAccessError("invalid_key_lifetime", 400)
        token = LIVE_PREFIX + secrets.token_urlsafe(32)
        key_id = "key_" + secrets.token_hex(12)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            expires_at = NEVER_EXPIRES if expires_in_days is None else now + expires_in_days * 86400
            active = db.execute("SELECT COUNT(*) FROM access_keys WHERE owner_id=? AND revoked_at IS NULL AND (expires_at=? OR expires_at>?)", (owner_id, NEVER_EXPIRES, now)).fetchone()[0]
            if active >= MAX_ACTIVE_KEYS:
                raise KeyAccessError("active_key_limit", 409)
            db.execute("""INSERT INTO access_keys
                (id,owner_id,name,digest,masked,created_at,expires_at,surfaces,v2_response_mode)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (key_id, owner_id, name, hashlib.sha256(token.encode()).hexdigest(),
                 LIVE_PREFIX + token[len(LIVE_PREFIX):len(LIVE_PREFIX)+4] + "..." + token[-4:], now, expires_at,
                 json.dumps(selected, separators=(",", ":")), v2_response_mode if "v2" in selected else "full"))
            row = db.execute("SELECT * FROM access_keys WHERE id=?", (key_id,)).fetchone()
        return {"key": self._public(row), "secret": token}

    def set_v2_response_mode(self, key_id: str, mode: V2ResponseMode, *, owner_id: int):
        if mode not in ("full", "compact"):
            raise KeyAccessError("invalid_v2_response_mode", 400)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM access_keys WHERE id=? AND owner_id=?", (key_id, owner_id)).fetchone()
            if row is None:
                raise KeyAccessError("key_not_found", 404)
            public = self._public(row)
            if public["status"] != "active" or "v2" not in public["surfaces"]:
                raise KeyAccessError("key_mode_unavailable", 409)
            db.execute("UPDATE access_keys SET v2_response_mode=? WHERE id=? AND owner_id=?", (mode, key_id, owner_id))
        return {**public, "v2_response_mode": mode}

    def _identity(self, row):
        if row is None or row["revoked_at"] is not None or (
            row["expires_at"] != NEVER_EXPIRES and row["expires_at"] <= self.clock()
        ):
            raise KeyAccessError("api_key_invalid")
        return {"id": row["id"], "owner_id": row["owner_id"], **self._options(row)}

    def resolve(self, token: str):
        if not isinstance(token, str) or not _TOKEN.fullmatch(token):
            raise KeyAccessError("api_key_invalid")
        with self._db() as db:
            row = db.execute("SELECT * FROM access_keys WHERE digest=?", (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        return self._identity(row)

    @staticmethod
    def _workbench_grants(db):
        db.execute("""CREATE TABLE IF NOT EXISTS workbench_grants (
            digest TEXT PRIMARY KEY, key_id TEXT NOT NULL, expires_at REAL NOT NULL, redeemed INTEGER NOT NULL DEFAULT 0)""")
        db.execute("CREATE INDEX IF NOT EXISTS workbench_grants_expiry ON workbench_grants(expires_at)")

    def issue_workbench_ticket(self, key_id: str) -> str:
        token = "awt_" + secrets.token_urlsafe(32)
        with self._db() as db:
            self._workbench_grants(db)
            db.execute("BEGIN IMMEDIATE")
            self._identity(db.execute("SELECT * FROM access_keys WHERE id=?", (key_id,)).fetchone())
            now = self.clock()
            db.execute("DELETE FROM workbench_grants WHERE expires_at <= ?", (now,))
            db.execute("INSERT INTO workbench_grants(digest,key_id,expires_at) VALUES(?,?,?)",
                       (hashlib.sha256(token.encode()).hexdigest(), key_id, now + 120))
        return token

    def exchange_workbench_ticket(self, ticket: str):
        if not re.fullmatch(r"awt_[A-Za-z0-9_-]{43}", ticket):
            raise KeyAccessError("workbench_access_invalid")
        token = "awb_" + secrets.token_urlsafe(32)
        with self._db() as db:
            self._workbench_grants(db)
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            row = db.execute("""SELECT access_keys.* FROM access_keys
                JOIN workbench_grants ON workbench_grants.key_id=access_keys.id
                WHERE workbench_grants.digest=? AND workbench_grants.redeemed=0
                    AND workbench_grants.expires_at>?""", (hashlib.sha256(ticket.encode()).hexdigest(), now)).fetchone()
            identity = self._identity(row)
            db.execute("""UPDATE workbench_grants SET digest=?, expires_at=?, redeemed=1
                WHERE digest=?""", (hashlib.sha256(token.encode()).hexdigest(), now + 1800,
                                    hashlib.sha256(ticket.encode()).hexdigest()))
        return token, identity

    def resolve_workbench_access(self, token: str):
        if not re.fullmatch(r"awb_[A-Za-z0-9_-]{43}", token):
            raise KeyAccessError("workbench_access_invalid")
        with self._db() as db:
            self._workbench_grants(db)
            row = db.execute("""SELECT access_keys.* FROM access_keys
                JOIN workbench_grants ON workbench_grants.key_id=access_keys.id
                WHERE workbench_grants.digest=? AND workbench_grants.redeemed=1
                    AND workbench_grants.expires_at>?""",
                             (hashlib.sha256(token.encode()).hexdigest(), self.clock())).fetchone()
        return self._identity(row)

    def record_use(self, key_id: str, *, workbench_token: str | None = None):
        # The account lookup and SQLite lock wait can outlive either credential.
        # Sample time only after admission, and count only a still-authorized use.
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            if workbench_token is not None:
                digest = hashlib.sha256(workbench_token.encode()).hexdigest()
                grant = db.execute("""SELECT 1 FROM workbench_grants
                    WHERE digest=? AND key_id=? AND redeemed=1 AND expires_at>?""",
                    (digest, key_id, now)).fetchone()
                if grant is None:
                    raise KeyAccessError("workbench_access_invalid")
            result = db.execute("""UPDATE access_keys SET last_used_at=?,request_count=request_count+1
                WHERE id=? AND revoked_at IS NULL AND (expires_at=? OR expires_at>?)""",
                (now, key_id, NEVER_EXPIRES, now))
            if result.rowcount != 1:
                raise KeyAccessError("api_key_invalid")

    def revoke(self, key_id: str, *, owner_id: int | None, actor_id: int):
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM access_keys WHERE id=?", (key_id,)).fetchone()
            if row is None or (owner_id is not None and row["owner_id"] != owner_id):
                raise KeyAccessError("key_not_found", 404)
            db.execute("UPDATE access_keys SET revoked_at=COALESCE(revoked_at,?),revoked_by=COALESCE(revoked_by,?) WHERE id=?", (self.clock(),actor_id,key_id))
            row = db.execute("SELECT * FROM access_keys WHERE id=?", (key_id,)).fetchone()
        return self._public(row)

    def list(self, *, owner_id: int | None, query: str = "", offset: int = 0, limit: int = 20):
        predicates, params = [], []
        if owner_id is not None:
            predicates.append("owner_id=?"); params.append(owner_id)
        if query:
            predicates.append("(name LIKE ? ESCAPE '\\' OR CAST(owner_id AS TEXT)=?)")
            escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            params.extend(["%"+escaped+"%",query])
        where = " WHERE " + " AND ".join(predicates) if predicates else ""
        now = self.clock()
        with self._db() as db:
            totals = db.execute("SELECT COUNT(*) total, COALESCE(SUM(CASE WHEN revoked_at IS NULL AND (expires_at=? OR expires_at>?) THEN 1 ELSE 0 END),0) active, COALESCE(SUM(request_count),0) requests FROM access_keys"+where, [NEVER_EXPIRES,now,*params]).fetchone()
            rows = db.execute("SELECT * FROM access_keys"+where+" ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?", [*params,limit,offset]).fetchall()
        return {"items": [self._public(row) for row in rows], "total": totals["total"],
            "summary": dict(totals), "offset": offset, "limit": limit,
            "has_more": offset+len(rows)<totals["total"], "max_active_keys": MAX_ACTIVE_KEYS,
            "default_lifetime_days": DEFAULT_LIFETIME_DAYS,
            "available_lifetime_days": list(AVAILABLE_LIFETIME_DAYS)}

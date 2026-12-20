from __future__ import annotations

import hashlib
import hmac
import inspect
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ...services.veyra_auth import VeyraAuthError


POINTS_PER_IMAGE = Decimal("0.02")
_IDENTIFIER = r"[A-Za-z0-9_-]{1,128}"
_CLAIM_CODE = r"[A-Za-z0-9_-]{43}"
NODE_REWARD_CLAIM_TTL_SECONDS = 600
NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}
NODE_REWARD_READ_HEADERS = {**NO_STORE, "Vary": "Authorization"}
ALCHEMY_BRIDGE_NODE_STATUS = "https://bridge.aiself.vip/bridge/node/v2/status"


async def _read_bridge_node_binding(authorization: str) -> tuple[NodeBindingStatusRequest, int]:
    try:
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False,
                                     timeout=httpx.Timeout(5.0, connect=2.0)) as client:
            response = await client.get(ALCHEMY_BRIDGE_NODE_STATUS,
                                        headers={"Authorization": authorization})
        if response.status_code in {401, 403, 404}:
            raise HTTPException(403, detail={"code": "node_reward_binding_required"},
                                headers=NODE_REWARD_READ_HEADERS)
        response.raise_for_status()
        value = response.json()
        node = value["node"]
        binding = value["account_binding"]
        identity = NodeBindingStatusRequest(
            pool_id=node["pool_id"], node_id=node["node_id"],
            executor_instance=node["executor_instance"],
        )
        owner = binding.get("account_user_id")
        if binding.get("available") is not True:
            raise ValueError("Node binding lookup unavailable")
    except (httpx.HTTPError, TypeError, ValueError, KeyError, AttributeError):
        raise HTTPException(503, detail={"code": "node_reward_binding_unavailable"},
                            headers=NODE_REWARD_READ_HEADERS) from None
    if (node.get("state") != "active" or binding.get("bound") is not True
            or type(owner) is not int or owner <= 0):
        raise HTTPException(403, detail={"code": "node_reward_binding_required"},
                            headers=NODE_REWARD_READ_HEADERS)
    return identity, owner


class CreateNodeRewardClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NodeBindingStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    pool_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]{1,128}$")
    node_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]{1,128}$")
    executor_instance: str = Field(min_length=1, max_length=128,
                                   pattern=r"^[A-Za-z0-9_-]{1,128}$")


class UnbindNodeRewardRequest(NodeBindingStatusRequest):
    binding_revision: int = Field(ge=1)


class NodeRewardStoreError(Exception):
    def __init__(self, code: str, status: int):
        self.code = code
        self.status = status
        super().__init__(code)


class NodeRewardAccountStore:
    def __init__(self, database_path: Path, *, clock=time.time):
        self.path = Path(database_path)
        self.clock = clock

    @contextmanager
    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=3.0)) as con, con:
            self._initialize(con)
            yield con

    @staticmethod
    def _initialize(con: sqlite3.Connection) -> None:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA busy_timeout=3000")
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("""
            CREATE TABLE IF NOT EXISTS node_reward_node_bindings (
                pool_id TEXT NOT NULL,
                node_id TEXT NOT NULL,
                executor_instance TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                bound_at INTEGER NOT NULL,
                baseline_images INTEGER,
                binding_revision INTEGER NOT NULL DEFAULT 1,
                redemption_floor INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (pool_id, node_id, executor_instance)
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS node_reward_binding_challenges (
                challenge_digest TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                pool_id TEXT NOT NULL,
                node_id TEXT NOT NULL,
                executor_instance TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                consumed_at INTEGER
            )
        """)
        con.execute("""
            CREATE INDEX IF NOT EXISTS node_reward_binding_challenges_user_expiry_idx
            ON node_reward_binding_challenges(user_id, expires_at)
        """)
        columns = {row["name"] for row in con.execute(
            "PRAGMA table_info(node_reward_node_bindings)")}
        if "baseline_images" not in columns:
            con.execute(
                "ALTER TABLE node_reward_node_bindings ADD COLUMN baseline_images INTEGER")
        if "binding_revision" not in columns:
            con.execute("""ALTER TABLE node_reward_node_bindings
                ADD COLUMN binding_revision INTEGER NOT NULL DEFAULT 1""")
        if "redemption_floor" not in columns:
            con.execute("""ALTER TABLE node_reward_node_bindings
                ADD COLUMN redemption_floor INTEGER NOT NULL DEFAULT 0""")
        con.execute("""
            CREATE TABLE IF NOT EXISTS node_reward_binding_history (
                history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                pool_id TEXT NOT NULL,
                node_id TEXT NOT NULL,
                executor_instance TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                bound_at INTEGER NOT NULL,
                corrected_at INTEGER NOT NULL,
                baseline_images INTEGER NOT NULL,
                final_images INTEGER NOT NULL CHECK(final_images >= 0),
                corrected_by_admin_user_id INTEGER,
                close_kind TEXT NOT NULL DEFAULT 'corrected',
                closed_revision INTEGER NOT NULL DEFAULT 0
            )
        """)
        history_columns = {row["name"] for row in con.execute(
            "PRAGMA table_info(node_reward_binding_history)")}
        if "corrected_by_admin_user_id" not in history_columns:
            con.execute("""ALTER TABLE node_reward_binding_history
                ADD COLUMN corrected_by_admin_user_id INTEGER""")
        if "close_kind" not in history_columns:
            con.execute("""ALTER TABLE node_reward_binding_history
                ADD COLUMN close_kind TEXT NOT NULL DEFAULT 'corrected'""")
        if "closed_revision" not in history_columns:
            con.execute("""ALTER TABLE node_reward_binding_history
                ADD COLUMN closed_revision INTEGER NOT NULL DEFAULT 0""")
        con.execute("""
            CREATE INDEX IF NOT EXISTS node_reward_binding_history_user_idx
            ON node_reward_binding_history(user_id, corrected_at)
        """)
        con.execute("""
            CREATE INDEX IF NOT EXISTS node_reward_node_bindings_user_idx
            ON node_reward_node_bindings(user_id, bound_at)
        """)

    def bind_node(self, user_id: int, *, pool_id: str, node_id: str,
                  executor_instance: str, baseline_images: int) -> dict:
        now = int(self.clock())
        identity = (pool_id, node_id, executor_instance)
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            existing = con.execute("""
                SELECT user_id FROM node_reward_node_bindings
                WHERE pool_id=? AND node_id=? AND executor_instance=?
            """, identity).fetchone()
            if existing is not None:
                if existing["user_id"] == user_id:
                    return {"status": "already_bound"}
                raise NodeRewardStoreError("node_already_bound", 409)
            con.execute("""
                INSERT INTO node_reward_node_bindings
                    (pool_id,node_id,executor_instance,user_id,bound_at,baseline_images)
                VALUES (?,?,?,?,?,?)
            """, (*identity, user_id, now, baseline_images))
        return {"status": "bound"}

    def create_binding_challenge(self, user_id: int, *, challenge_digest: str,
                                 ttl_seconds: int = NODE_REWARD_CLAIM_TTL_SECONDS) -> int:
        now = int(self.clock())
        expires_at = now + ttl_seconds
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("DELETE FROM node_reward_binding_challenges WHERE expires_at<=?", (now,))
            # Keep the legacy identity columns empty; the confirmed Bridge proof owns node identity.
            con.execute("""
                INSERT INTO node_reward_binding_challenges
                    (challenge_digest,user_id,pool_id,node_id,executor_instance,created_at,expires_at)
                VALUES (?,?,'','','',?,?)
            """, (challenge_digest, user_id, now, expires_at))
        return expires_at

    def pending_binding_challenge(self, user_id: int, *, challenge_digest: str) -> dict:
        now = int(self.clock())
        with self._connect() as con:
            row = con.execute("""
                SELECT user_id,expires_at,consumed_at
                FROM node_reward_binding_challenges WHERE challenge_digest=? AND user_id=?
            """, (challenge_digest, user_id)).fetchone()
        if row is None:
            raise NodeRewardStoreError("node_reward_claim_invalid", 404)
        if row["expires_at"] <= now:
            raise NodeRewardStoreError("node_reward_claim_expired", 410)
        if row["consumed_at"] is not None:
            raise NodeRewardStoreError("node_reward_claim_invalid", 409)
        return dict(row)

    def bind_node_from_challenge(self, user_id: int, *, challenge_digest: str,
                                 pool_id: str, node_id: str, executor_instance: str,
                                 baseline_images: int) -> dict:
        now = int(self.clock())
        identity = (pool_id, node_id, executor_instance)
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            challenge = con.execute("""
                SELECT expires_at,consumed_at,created_at
                FROM node_reward_binding_challenges
                WHERE challenge_digest=? AND user_id=?
            """, (challenge_digest, user_id)).fetchone()
            if challenge is None:
                raise NodeRewardStoreError("node_reward_claim_invalid", 404)
            if challenge["expires_at"] <= now:
                raise NodeRewardStoreError("node_reward_claim_expired", 410)
            if challenge["consumed_at"] is not None:
                raise NodeRewardStoreError("node_reward_claim_invalid", 409)
            prior = con.execute("""
                SELECT COALESCE(MAX(closed_revision), 0) AS revision,
                       MAX(CASE WHEN close_kind='unbound' THEN corrected_at END) AS last_unbound
                FROM node_reward_binding_history
                WHERE pool_id=? AND node_id=? AND executor_instance=?
            """, identity).fetchone()
            if prior["last_unbound"] is not None and challenge["created_at"] <= prior["last_unbound"]:
                raise NodeRewardStoreError("node_reward_claim_invalid", 409)
            existing = con.execute("""
                SELECT user_id FROM node_reward_node_bindings
                WHERE pool_id=? AND node_id=? AND executor_instance=?
            """, identity).fetchone()
            if existing is not None:
                if existing["user_id"] != user_id:
                    raise NodeRewardStoreError("node_already_bound", 409)
                con.execute("""
                    UPDATE node_reward_binding_challenges SET consumed_at=?
                    WHERE challenge_digest=? AND user_id=? AND consumed_at IS NULL
                """, (now, challenge_digest, user_id))
                return {"status": "already_bound"}
            con.execute("""
                INSERT INTO node_reward_node_bindings
                    (pool_id,node_id,executor_instance,user_id,bound_at,baseline_images,binding_revision)
                VALUES (?,?,?,?,?,?,?)
            """, (*identity, user_id, now, baseline_images, prior["revision"] + 1))
            consumed = con.execute("""
                UPDATE node_reward_binding_challenges SET consumed_at=?
                WHERE challenge_digest=? AND user_id=? AND consumed_at IS NULL
            """, (now, challenge_digest, user_id)).rowcount
            if consumed != 1:
                raise NodeRewardStoreError("node_reward_claim_invalid", 409)
        return {"status": "bound"}

    def correct_binding(self, *, pool_id: str, node_id: str, executor_instance: str,
                        expected_user_id: int, expected_revision: int,
                        new_user_id: int | None, observed_images: int,
                        corrected_by_admin_user_id: int | None) -> dict:
        identity = (pool_id, node_id, executor_instance)
        now = int(self.clock())
        close_kind = "unbound" if new_user_id is None else "corrected"
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("""
                SELECT user_id,bound_at,baseline_images,binding_revision,redemption_floor
                FROM node_reward_node_bindings
                WHERE pool_id=? AND node_id=? AND executor_instance=?
            """, identity).fetchone()
            if row is None:
                raise NodeRewardStoreError("node_reward_binding_not_found", 404)
            if (row["user_id"] != expected_user_id
                    or row["binding_revision"] != expected_revision):
                raise NodeRewardStoreError("node_reward_binding_stale", 409)
            baseline = row["baseline_images"]
            if baseline is None:
                raise NodeRewardStoreError("node_reward_baseline_unavailable", 409)
            if observed_images < baseline:
                raise NodeRewardStoreError("node_reward_metrics_regressed", 409)
            observed_images = max(observed_images, row["redemption_floor"])
            accrued = observed_images - baseline
            con.execute("""
                INSERT INTO node_reward_binding_history
                    (pool_id,node_id,executor_instance,user_id,bound_at,corrected_at,
                     baseline_images,final_images,corrected_by_admin_user_id,close_kind,closed_revision)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, (*identity, expected_user_id, row["bound_at"], now,
                  baseline, accrued, corrected_by_admin_user_id, close_kind, expected_revision))
            if new_user_id is None:
                updated = con.execute("""
                    DELETE FROM node_reward_node_bindings
                    WHERE pool_id=? AND node_id=? AND executor_instance=?
                      AND user_id=? AND binding_revision=?
                """, (*identity, expected_user_id, expected_revision)).rowcount
            else:
                updated = con.execute("""
                    UPDATE node_reward_node_bindings
                    SET user_id=?,bound_at=?,baseline_images=?,binding_revision=binding_revision+1,
                        redemption_floor=0
                    WHERE pool_id=? AND node_id=? AND executor_instance=?
                      AND user_id=? AND binding_revision=?
                """, (new_user_id, now, observed_images, *identity,
                      expected_user_id, expected_revision)).rowcount
            if updated != 1:
                raise NodeRewardStoreError("node_reward_binding_stale", 409)
        return {"status": close_kind, "revision": expected_revision + 1,
                "former_images": accrued, "reward_points": _points(accrued)}

    def initialize_baseline(self, user_id: int, *, pool_id: str, node_id: str,
                            executor_instance: str, baseline_images: int) -> int:
        identity = (pool_id, node_id, executor_instance)
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("""
                UPDATE node_reward_node_bindings SET baseline_images=?
                WHERE pool_id=? AND node_id=? AND executor_instance=? AND user_id=?
                  AND baseline_images IS NULL
            """, (baseline_images, *identity, user_id))
            row = con.execute("""
                SELECT baseline_images FROM node_reward_node_bindings
                WHERE pool_id=? AND node_id=? AND executor_instance=? AND user_id=?
            """, (*identity, user_id)).fetchone()
        if row is None:
            raise NodeRewardStoreError("node_binding_not_found", 404)
        return int(row["baseline_images"])

    @staticmethod
    def _snapshot(con, user_id: int) -> tuple[list[dict], list[dict]]:
        bindings = con.execute("""
            SELECT pool_id,node_id,executor_instance,bound_at,baseline_images,
                   binding_revision,redemption_floor
            FROM node_reward_node_bindings WHERE user_id=?
            ORDER BY bound_at DESC,pool_id,node_id,executor_instance
        """, (user_id,))
        history = con.execute("""
            SELECT pool_id,node_id,executor_instance,bound_at,corrected_at,
                   baseline_images,final_images,close_kind
            FROM node_reward_binding_history WHERE user_id=?
            ORDER BY corrected_at DESC,history_id DESC
        """, (user_id,))
        return [dict(row) for row in bindings], [dict(row) for row in history]

    def account_snapshot(self, user_id: int) -> tuple[list[dict], list[dict]]:
        with self._connect() as con:
            con.execute("BEGIN")
            return self._snapshot(con, user_id)

    def reserve_redemption(self, user_id: int, snapshot: tuple, observations: list[int]) -> None:
        """Freeze attribution before the separate wallet service credits it."""
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if self._snapshot(con, user_id) != snapshot:
                raise NodeRewardStoreError("node_reward_binding_changed", 409)
            for binding, count in zip(snapshot[0], observations, strict=True):
                con.execute("""
                    UPDATE node_reward_node_bindings SET redemption_floor=max(redemption_floor,?)
                    WHERE pool_id=? AND node_id=? AND executor_instance=?
                """, (count, binding["pool_id"], binding["node_id"], binding["executor_instance"]))

    def bound_user_id(self, *, pool_id: str, node_id: str,
                      executor_instance: str) -> int | None:
        with self._connect() as con:
            row = con.execute("""
                SELECT user_id FROM node_reward_node_bindings
                WHERE pool_id=? AND node_id=? AND executor_instance=?
            """, (pool_id, node_id, executor_instance)).fetchone()
        return int(row["user_id"]) if row is not None else None

    def list_all_bindings(self) -> list[dict]:
        with self._connect() as con:
            rows = con.execute("""
                SELECT pool_id,node_id,executor_instance,user_id,bound_at,baseline_images,
                       binding_revision
                FROM node_reward_node_bindings
                ORDER BY bound_at,pool_id,node_id,executor_instance
            """).fetchall()
        return [dict(row) for row in rows]

    def list_all_binding_history(self) -> list[dict]:
        with self._connect() as con:
            rows = con.execute("""
                SELECT pool_id,node_id,executor_instance,user_id,bound_at,corrected_at,
                       baseline_images,final_images,corrected_by_admin_user_id
                FROM node_reward_binding_history
                ORDER BY corrected_at,history_id
            """).fetchall()
        return [dict(row) for row in rows]


def _utc(value: int) -> str:
    return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")


def _points(images: int) -> str:
    return f"{(POINTS_PER_IMAGE * images):.2f}"


def _claim_digest(challenge: object) -> str:
    if not isinstance(challenge, str) or not re.fullmatch(_CLAIM_CODE, challenge):
        raise HTTPException(422, detail={"code": "node_reward_claim_invalid"}, headers=NO_STORE)
    return hashlib.sha256(challenge.encode("ascii")).hexdigest()


def _node_binding_status_message(timestamp: str, identity: tuple[str, str, str]) -> bytes:
    return "\n".join(("renderbridge-node-binding-v1", timestamp, *identity)).encode("ascii")


def _node_binding_status_key(secret: str) -> bytes:
    return hmac.new(secret.encode("ascii"), b"alchemy-node-binding-status-key-v1",
                    hashlib.sha256).digest()


def _write_same_origin(request: Request) -> None:
    if request.headers.get("x-alchemy-ui") != "node-rewards":
        raise HTTPException(403, detail={"code": "same_origin_required"}, headers=NO_STORE)
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, detail={"code": "same_origin_required"}, headers=NO_STORE)
    origin = request.headers.get("origin")
    if not origin:
        return
    try:
        supplied, actual = urlsplit(origin), urlsplit(str(request.base_url))
        matches = (
            supplied.scheme,
            supplied.hostname,
            supplied.port or (443 if supplied.scheme == "https" else 80),
        ) == (
            actual.scheme,
            actual.hostname,
            actual.port or (443 if actual.scheme == "https" else 80),
        )
    except ValueError:
        matches = False
    if not matches:
        raise HTTPException(403, detail={"code": "same_origin_required"}, headers=NO_STORE)


def install_node_reward_account_routes(
    app,
    *,
    session_user,
    account_loader,
    auth_enabled,
    reward_metrics_loader,
    reward_claim_approval_loader=None,
    node_binding_status_secret=None,
    wallet_rewards=None,
    wallet_reward_receipts=None,
    database_path: Path,
):
    router = APIRouter(prefix="/api/account/node-rewards")
    internal_router = APIRouter(prefix="/api/internal/render-bridge", include_in_schema=False)
    store = NodeRewardAccountStore(database_path)

    async def require_active_account(user_id: int, *, headers=NO_STORE):
        account = account_loader(user_id)
        if inspect.isawaitable(account):
            account = await account
        if getattr(account, "user_id", None) != user_id or getattr(account, "status", "") != "active":
            raise HTTPException(403, detail={"code": "account_inactive"}, headers=headers)

    async def current_user_id(request: Request) -> int:
        if not auth_enabled():
            raise HTTPException(503, detail={"code": "account_login_not_configured"}, headers=NO_STORE)
        value = session_user(request, request.headers.get("authorization", ""))
        if inspect.isawaitable(value):
            value = await value
        if type(value) is not int or value <= 0:
            raise HTTPException(401, detail={"code": "session_login_required"}, headers=NO_STORE)
        if account_loader is not None:
            await require_active_account(value)
        return value

    async def reward_metrics():
        raw = await reward_metrics_loader()
        if not isinstance(raw, dict) or raw.get("available") is not True:
            code = raw.get("code") if isinstance(raw, dict) else None
            raise HTTPException(503, detail={"code": "node_reward_metrics_unavailable",
                                             "source_code": code if isinstance(code, str) else None},
                                headers=NO_STORE)
        if not isinstance(raw.get("nodes"), list):
            raise HTTPException(503, detail={"code": "node_reward_metrics_unavailable"}, headers=NO_STORE)
        return raw

    @internal_router.post("/node-account-binding")
    async def local_node_account_binding(body: NodeBindingStatusRequest, request: Request):
        secret = node_binding_status_secret
        if not isinstance(secret, str) or not secret:
            raise HTTPException(503, detail={"code": "node_binding_status_unavailable"},
                                headers=NO_STORE)
        timestamps = request.headers.getlist("x-bridge-account-status-timestamp")
        signatures = request.headers.getlist("x-bridge-account-status-signature")
        if (len(timestamps) != 1 or len(signatures) != 1
                or not re.fullmatch(r"[0-9]{1,12}", timestamps[0])
                or not re.fullmatch(r"[0-9a-f]{64}", signatures[0])):
            raise HTTPException(401, detail={"code": "node_binding_status_unauthorized"},
                                headers=NO_STORE)
        timestamp = int(timestamps[0])
        if abs(int(time.time()) - timestamp) > 120:
            raise HTTPException(401, detail={"code": "node_binding_status_unauthorized"},
                                headers=NO_STORE)
        identity = (body.pool_id, body.node_id, body.executor_instance)
        try:
            expected = hmac.new(
                _node_binding_status_key(secret),
                _node_binding_status_message(timestamps[0], identity),
                hashlib.sha256,
            ).hexdigest()
        except UnicodeEncodeError:
            raise HTTPException(503, detail={"code": "node_binding_status_unavailable"},
                                headers=NO_STORE) from None
        if not hmac.compare_digest(signatures[0], expected):
            raise HTTPException(401, detail={"code": "node_binding_status_unauthorized"},
                                headers=NO_STORE)
        try:
            user_id = store.bound_user_id(pool_id=identity[0], node_id=identity[1],
                                          executor_instance=identity[2])
        except (sqlite3.Error, OSError):
            raise HTTPException(503, detail={"code": "node_reward_storage_unavailable"},
                                headers=NO_STORE) from None
        return JSONResponse({"available": True, "bound": user_id is not None,
                             "account_user_id": user_id}, headers=NO_STORE)

    def image_count(item: dict) -> int:
        metrics = item.get("metrics") if isinstance(item.get("metrics"), dict) else {}
        value = metrics.get("rewardable_images")
        if type(value) is not int or value < 0:
            raise HTTPException(503, detail={"code": "node_reward_image_count_unavailable"},
                                headers=NO_STORE)
        return value

    async def reward_summary(user_id: int, *, redeem: bool = False,
                             initialize_missing_baseline: bool = True) -> dict:
        def unavailable(code: str) -> dict:
            return {"available": False, "code": code, "totals": None, "nodes": []}

        try:
            snapshot = store.account_snapshot(user_id)
            bindings, history = snapshot
        except (sqlite3.Error, OSError):
            return unavailable("node_reward_storage_unavailable")
        history_images = sum(item["final_images"] for item in history)
        history_nodes = [{
            "pool_name": "历史节点",
            "node_id": item["node_id"],
            "executor_instance": item["executor_instance"],
            "node_state": item["close_kind"],
            "liveness": "offline",
            "last_seen_at": None,
            "current_execution": None,
            "successful_images": item["final_images"],
            "reward_points": _points(item["final_images"]),
            "bound_at": _utc(item["bound_at"]),
            "corrected_at": _utc(item["corrected_at"]),
            "binding_status": item["close_kind"],
        } for item in history]
        try:
            raw = await reward_metrics() if bindings else {"nodes": []}
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {}
            return unavailable(detail.get("code") or "node_reward_metrics_unavailable")
        node_index = {
            (item.get("pool_id"), item.get("node_id"), item.get("executor_instance")): item
            for item in raw["nodes"] if isinstance(item, dict)
        }
        nodes = []
        observations = []
        total_images = history_images
        redemption_block = "node_reward_metrics_unavailable" if raw.get("truncated") is True else None
        for binding in bindings:
            item = node_index.get((binding["pool_id"], binding["node_id"], binding["executor_instance"]))
            if item is None:
                return unavailable("node_reward_history_unavailable")
            try:
                ledger_images = image_count(item)
                baseline_images = binding["baseline_images"]
                if baseline_images is None:
                    if redeem or not initialize_missing_baseline:
                        return unavailable("node_reward_baseline_unavailable")
                    baseline_images = store.initialize_baseline(user_id,
                        pool_id=binding["pool_id"], node_id=binding["node_id"],
                        executor_instance=binding["executor_instance"],
                        baseline_images=ledger_images)
                if ledger_images < max(baseline_images, binding["redemption_floor"]):
                    redemption_block = redemption_block or "node_reward_metrics_regressed"
                images = max(0, ledger_images - baseline_images)
            except HTTPException as exc:
                detail = exc.detail if isinstance(exc.detail, dict) else {}
                return unavailable(detail.get("code") or "node_reward_metrics_unavailable")
            observations.append(ledger_images)
            total_images += images
            current = item.get("current_execution")
            nodes.append({
                "pool_name": item.get("pool_name", ""),
                "pool_id": binding["pool_id"],
                "node_id": binding["node_id"],
                "executor_instance": binding["executor_instance"],
                "node_state": item.get("node_state", "unknown"),
                "liveness": item.get("liveness", "unknown"),
                "last_seen_at": item.get("last_seen_at"),
                "current_execution": current if isinstance(current, dict) else None,
                "successful_images": images,
                "reward_points": _points(images),
                "bound_at": _utc(binding["bound_at"]),
                "binding_status": "active",
                "binding_revision": binding["binding_revision"],
            })
        nodes.extend(history_nodes)
        if redeem and redemption_block:
            return unavailable(redemption_block)
        if redeem and total_images:
            try:
                store.reserve_redemption(user_id, snapshot, observations)
            except NodeRewardStoreError as exc:
                raise HTTPException(exc.status, detail={"code": exc.code}, headers=NO_STORE) from None
            except (sqlite3.Error, OSError):
                return unavailable("node_reward_storage_unavailable")
        bound_times = [item["bound_at"] for item in bindings + history]
        return {
            "available": True,
            "tracking_since": _utc(min(bound_times)) if bound_times else None,
            "reward_points_per_image": "0.02",
            "redemption_block": redemption_block,
            "totals": {"bound_nodes": len(bindings), "successful_images": total_images,
                       "reward_points": _points(total_images)},
            "nodes": nodes,
        }

    async def summary_with_settlement(user_id: int, *, initialize_missing_baseline=True) -> dict:
        value = await reward_summary(user_id, initialize_missing_baseline=initialize_missing_baseline)
        redemption_block = value.pop("redemption_block", None)
        if value["available"]:
            value["redemption"] = {"available": False, "withdrawal_minimum_points": "10.00",
                                   "code": redemption_block or "node_reward_redemption_unavailable"}
            if wallet_rewards is not None:
                try:
                    settlement = await wallet_rewards(user_id)
                except VeyraAuthError:
                    pass
                else:
                    redeemed = settlement["redeemed_images"]
                    available = max(0, value["totals"]["successful_images"] - redeemed)
                    value["redemption"]["redeemed_points"] = _points(redeemed)
                    if not redemption_block:
                        value["redemption"].update(available=True, redeemable_points=_points(available))
                        value["redemption"].pop("code")
        return value

    @router.get("")
    async def summary(request: Request):
        user_id = await current_user_id(request)
        return JSONResponse(await summary_with_settlement(user_id), headers=NO_STORE)

    @router.get("/bridge-node", include_in_schema=False)
    async def bridge_node_summary(request: Request):
        authorization = request.headers.getlist("authorization")
        if (len(authorization) != 1
                or not re.fullmatch(r"(?i:Bearer) brg_node_[A-Za-z0-9_-]{43}", authorization[0])):
            raise HTTPException(401, detail={"code": "node_reward_credential_required"},
                                headers=NODE_REWARD_READ_HEADERS)
        if not auth_enabled() or account_loader is None:
            raise HTTPException(503, detail={"code": "account_login_not_configured"},
                                headers=NODE_REWARD_READ_HEADERS)
        identity, user_id = await _read_bridge_node_binding(authorization[0])

        def require_binding():
            try:
                owner = store.bound_user_id(pool_id=identity.pool_id, node_id=identity.node_id,
                                            executor_instance=identity.executor_instance)
            except (sqlite3.Error, OSError):
                raise HTTPException(503, detail={"code": "node_reward_storage_unavailable"},
                                    headers=NODE_REWARD_READ_HEADERS) from None
            if owner != user_id:
                raise HTTPException(403, detail={"code": "node_reward_binding_required"},
                                    headers=NODE_REWARD_READ_HEADERS)

        require_binding()
        await require_active_account(user_id, headers=NODE_REWARD_READ_HEADERS)
        value = await summary_with_settlement(user_id, initialize_missing_baseline=False)
        require_binding()
        if value["available"] is not True:
            raise HTTPException(503, detail={"code": value["code"]}, headers=NODE_REWARD_READ_HEADERS)
        redemption = value["redemption"]
        return JSONResponse({
            "reward_points": value["totals"]["reward_points"],
            "redeemed_points": redemption.get("redeemed_points"),
            "redeemable_points": redemption.get("redeemable_points"),
        }, headers=NODE_REWARD_READ_HEADERS)

    @router.post("/redeem")
    async def redeem_to_balance(request: Request, body: CreateNodeRewardClaimRequest):
        user_id = await current_user_id(request)
        _write_same_origin(request)
        if wallet_rewards is None:
            raise HTTPException(503, detail={"code": "node_reward_redemption_unavailable"}, headers=NO_STORE)
        value = await reward_summary(user_id, redeem=True)
        if not value["available"]:
            raise HTTPException(503, detail={"code": value["code"]}, headers=NO_STORE)
        eligible = value["totals"]["successful_images"]
        if eligible == 0:
            return JSONResponse({"credited_points": "0.00"}, headers=NO_STORE)
        try:
            settlement = await wallet_rewards(user_id, eligible_images=eligible)
        except VeyraAuthError:
            raise HTTPException(503, detail={"code": "node_reward_redemption_unconfirmed"}, headers=NO_STORE) from None
        return JSONResponse({"credited_points": _points(settlement["credited_images"])}, headers=NO_STORE)

    @router.get("/receipts")
    async def reward_receipts(request: Request, before_redeemed_images: int | None = None):
        user_id = await current_user_id(request)
        if before_redeemed_images is not None and not 1 <= before_redeemed_images <= 1_000_000_000:
            raise HTTPException(422, detail={"code": "invalid_reward_receipt_cursor"}, headers=NO_STORE)
        if wallet_reward_receipts is None:
            raise HTTPException(503, detail={"code": "node_reward_receipts_unavailable"}, headers=NO_STORE)
        try:
            page = await wallet_reward_receipts(user_id, before_redeemed_images=before_redeemed_images)
        except VeyraAuthError:
            raise HTTPException(503, detail={"code": "node_reward_receipts_unavailable"}, headers=NO_STORE) from None
        return JSONResponse(page, headers=NO_STORE)

    @router.post("/unbind")
    async def unbind_node(request: Request, body: UnbindNodeRewardRequest):
        user_id = await current_user_id(request)
        _write_same_origin(request)
        identity = (body.pool_id, body.node_id, body.executor_instance)
        raw = await reward_metrics()
        if raw.get("truncated") is True:
            raise HTTPException(503, detail={"code": "node_reward_metrics_unavailable"}, headers=NO_STORE)
        matches = [item for item in raw["nodes"] if isinstance(item, dict)
                   and (item.get("pool_id"), item.get("node_id"), item.get("executor_instance")) == identity]
        if len(matches) != 1:
            raise HTTPException(503, detail={"code": "node_reward_history_unavailable"}, headers=NO_STORE)
        observed = image_count(matches[0])
        try:
            result = store.correct_binding(
                pool_id=identity[0], node_id=identity[1], executor_instance=identity[2],
                expected_user_id=user_id, expected_revision=body.binding_revision,
                new_user_id=None, observed_images=observed, corrected_by_admin_user_id=None,
            )
        except NodeRewardStoreError as exc:
            raise HTTPException(exc.status, detail={"code": exc.code}, headers=NO_STORE) from None
        except (sqlite3.Error, OSError):
            raise HTTPException(503, detail={"code": "node_reward_storage_unavailable"}, headers=NO_STORE) from None
        return JSONResponse(result, headers=NO_STORE)

    @router.post("/claims")
    async def create_binding_claim(body: CreateNodeRewardClaimRequest, request: Request):
        user_id = await current_user_id(request)
        _write_same_origin(request)
        challenge = secrets.token_urlsafe(32)
        digest = hashlib.sha256(challenge.encode("ascii")).hexdigest()
        try:
            expires_at = store.create_binding_challenge(
                user_id, challenge_digest=digest)
        except (sqlite3.Error, OSError):
            raise HTTPException(503, detail={"code": "node_reward_storage_unavailable"},
                                headers=NO_STORE) from None
        return JSONResponse({"status": "challenge_created", "challenge": challenge,
                             "expires_at": _utc(expires_at)},
                            headers=NO_STORE)

    @router.post("/bindings")
    async def bind_node(request: Request):
        user_id = await current_user_id(request)
        _write_same_origin(request)
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict) or set(body) != {"challenge"}:
            raise HTTPException(422, detail={"code": "node_reward_claim_invalid"}, headers=NO_STORE)
        digest = _claim_digest(body.get("challenge"))
        try:
            store.pending_binding_challenge(user_id, challenge_digest=digest)
        except NodeRewardStoreError as exc:
            raise HTTPException(exc.status, detail={"code": exc.code}, headers=NO_STORE) from None
        except (sqlite3.Error, OSError):
            raise HTTPException(503, detail={"code": "node_reward_storage_unavailable"},
                                headers=NO_STORE) from None

        if reward_claim_approval_loader is None:
            raise HTTPException(503, detail={"code": "node_reward_claim_unverified"},
                                headers=NO_STORE)
        try:
            approval = reward_claim_approval_loader(digest)
            import inspect
            if inspect.isawaitable(approval):
                approval = await approval
        except Exception:
            approval = None
        if not isinstance(approval, dict) or approval.get("available") is not True:
            raise HTTPException(503, detail={"code": "node_reward_claim_unverified"},
                                headers=NO_STORE)
        identity_fields = ("pool_id", "node_id", "executor_instance")
        identity = tuple(approval.get(field) for field in identity_fields)
        if not all(isinstance(value, str) and re.fullmatch(_IDENTIFIER, value)
                   for value in identity):
            raise HTTPException(409, detail={"code": "node_reward_claim_mismatch"},
                                headers=NO_STORE)
        node_state = approval.get("node_state")
        if not isinstance(node_state, str) or node_state not in {"active", "draining"}:
            code = "node_revoked" if node_state == "revoked" else "node_not_active"
            raise HTTPException(409, detail={"code": code}, headers=NO_STORE)
        baseline_images = approval.get("rewardable_images")
        if type(baseline_images) is not int or baseline_images < 0:
            raise HTTPException(503, detail={"code": "node_reward_image_count_unavailable"},
                                headers=NO_STORE)
        try:
            result = store.bind_node_from_challenge(
                user_id, challenge_digest=digest, pool_id=identity[0], node_id=identity[1],
                executor_instance=identity[2], baseline_images=baseline_images)
        except NodeRewardStoreError as exc:
            raise HTTPException(exc.status, detail={"code": exc.code}, headers=NO_STORE) from None
        except (sqlite3.Error, OSError):
            raise HTTPException(503, detail={"code": "node_reward_storage_unavailable"},
                                headers=NO_STORE) from None
        return JSONResponse({"status": result["status"], "node_id": identity[1],
                             "pool_name": approval.get("pool_name", "")
                                 if isinstance(approval.get("pool_name"), str) else ""},
                            headers=NO_STORE)

    app.include_router(router)
    app.include_router(internal_router)
    app.state.node_reward_account_store = store

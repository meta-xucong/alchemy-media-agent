from __future__ import annotations

import base64
import asyncio
import hashlib
import io
import json
import os
import re
import sqlite3
import time
import warnings
from contextlib import closing, contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from PIL import Image
from .api_outcome import API_REJECTION_STATUSES
from .canvas import CANVAS_ERRORS, Canvas
from .http import BridgeClient, BridgeError, SAFE_TRANSPORT_ERROR_CLASSES
from .limits import MAX_REFERENCE_INPUT_BYTES, MAX_REFERENCE_INPUT_PIXELS


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def _hash(value: bytes):
    return hashlib.sha256(value).hexdigest()


_ROOT = Path(__file__).resolve().parent.parent / '.render_bridge_primary'
_CAPABILITIES_UNSET = object()
_SAFE_CAPABILITY_FIELDS = frozenset({
    'width', 'height', 'seed', 'quality', 'output_format', 'transparent_background',
    'exact_dimensions', 'reference_fusion', 'reference_semantics', 'mask',
    'background', 'output_compression', 'input_fidelity', 'input_fidelity_required',
    'strong_identity', 'required_reference_conditioning', 'moderation',
    'deterministic_postprocess',
})
_BRIDGE_DIAGNOSTIC_FIELDS = (
    'bridge_failure_stage', 'bridge_error_code', 'bridge_http_status',
    'bridge_transport_error_class', 'bridge_reference_uploads',
    'bridge_admission_http_status',
)


def _capability_rejection(code, field=None):
    result = {'code': code}
    if field in _SAFE_CAPABILITY_FIELDS:
        result['field'] = field
    return result


def _bridge_failure_diagnostics(stage, error):
    fields = {'bridge_failure_stage': stage}
    code = getattr(error, 'code', None)
    if isinstance(code, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,120}', code):
        fields['bridge_error_code'] = code
    status = getattr(error, 'status', None)
    if type(status) is int and 100 <= status <= 599:
        fields['bridge_http_status'] = status
    transport_error_class = getattr(error, 'transport_error_class', None)
    if transport_error_class in SAFE_TRANSPORT_ERROR_CLASSES:
        fields['bridge_transport_error_class'] = transport_error_class
    return fields


def control_path():
    return Path(os.environ.get('ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG', str(_ROOT / 'control.json')))

def state_root():
    return Path(os.environ.get('ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT', str(_ROOT / 'ledgers')))


class PrimaryError(Exception):
    """Safe fail-closed error; never an API fallback authorization."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class PrimarySettings:
    enabled: bool = False
    base_url: str = ''
    token: str = field(default='', repr=False)
    profile: str = 'codex-image'
    state_dir: Path = _ROOT / 'ledgers/default'
    workspace: str = ''

    @classmethod
    def from_env(cls, product: str):
        path = control_path()
        data = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
                if not isinstance(data, dict): raise ValueError()
                if data.get('schema_version') != '1' or data.get('mode') not in {'disabled','enabled','draining'}: raise ValueError()
                profiles=data.get('profiles')
                if not isinstance(profiles,list) or not profiles or any(not isinstance(p,str) or p not in {'fake-image','codex-image','midjourney-manual'} for p in profiles) or len(set(profiles))!=len(profiles): raise ValueError()
                if not isinstance(data.get('base_url',''),str) or not isinstance(data.get('workspace',''),str): raise ValueError()
            except (OSError, ValueError):
                raise PrimaryError('primary_config_invalid') from None
        root = state_root()
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', product):
            raise PrimaryError('invalid_product')
        base = str(data.get('base_url', '')).rstrip('/')
        if base:
            try:
                parsed=urlsplit(base)
                local_host=parsed.hostname in {'127.0.0.1','localhost','::1','host.docker.internal'}
                local_http=(parsed.scheme=='http' and local_host and os.environ.get('ALCHEMY_RENDER_BRIDGE_ALLOW_HTTP_LOOPBACK')=='true')
                if not parsed.hostname or not (parsed.scheme=='https' or local_http) or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in {'','/'}: raise ValueError()
                _=parsed.port
            except ValueError:
                raise PrimaryError('invalid_bridge_url') from None
        elif data.get('mode') in {'enabled','draining'}:
            raise PrimaryError('bridge_configuration_missing')
        expected = os.environ.get('ALCHEMY_RENDER_BRIDGE_URL', '').rstrip('/')
        if expected and base and expected != base:
            raise PrimaryError('bridge_credential_endpoint_mismatch')
        expected_workspace=os.environ.get('ALCHEMY_RENDER_BRIDGE_WORKSPACE','')
        if expected_workspace and data.get('workspace') and expected_workspace!=data['workspace']:
            raise PrimaryError('bridge_credential_workspace_mismatch')
        profiles = data.get('profiles', [])
        return cls(enabled=data.get('mode') == 'enabled' and 'codex-image' in profiles,
                   base_url=base, workspace=str(data.get('workspace','')),
                   token=os.environ.get('ALCHEMY_RENDER_BRIDGE_PRIMARY_TOKEN', os.environ.get('ALCHEMY_RENDER_BRIDGE_TOKEN','')),
                   state_dir=root / product)


@dataclass(frozen=True)
class Reference:
    content: bytes
    mime_type: str
    reference_key: str | None = None


@dataclass(frozen=True)
class PrimaryRequest:
    product: str
    owner_id: str
    unit_id: str
    prompt: str
    parameters: dict[str, Any]
    references: tuple[Reference, ...] = ()
    hard_requirements: dict[str, Any] = field(default_factory=dict)
    binding_id: str | None = None
    canvas: Canvas | None = None

    @property
    def key(self):
        if self.product == 'v2':
            value = _json([self.product, self.owner_id, self.unit_id]).encode('utf-8')
            return 'v2_' + base64.urlsafe_b64encode(value).decode('ascii').rstrip('=')
        return _hash(_json([self.product, self.owner_id, self.unit_id]).encode())

    @property
    def execution_key(self):
        return "api_" + self.key

    @property
    def digest(self):
        value = _json([self.product, self.owner_id, self.unit_id, self.prompt,
                       self.parameters, self.hard_requirements, self.binding_id,
                       [[r.reference_key or str(index), r.mime_type, len(r.content)]
                        for index, r in enumerate(self.references)]])
        if self.canvas is not None:
            # Keep the digest of every pre-canvas binding unchanged.
            value = _json([value, self.canvas.width, self.canvas.height, self.canvas.exact])
        return value if self.product == 'v2' else _hash(value.encode())


@dataclass(frozen=True)
class OriginalImage:
    content: bytes
    mime_type: str
    width: int
    height: int


@dataclass(frozen=True)
class PrimaryResult:
    route: str
    state: str
    reason: str
    origin_key: str
    execution_key: str
    task_id: str | None = None
    receipt_id: str | None = None
    image: OriginalImage | None = None
    provenance: dict[str, Any] = field(default_factory=dict)
    # Per-call observation only; never replaces or persists authoritative task state.
    poll_failed: bool = False
    # A live caller may ask Bridge to withdraw. Never an execution permit.
    stalled_digest: str | None = field(default=None, repr=False)


# These are terminal, attempt-bound proofs from the node. Attention by itself
# (including a missing image, a timeout or an expired lease) proves nothing.
PRE_TOOL_FAILURES = frozenset({"codex_workspace_routing_failed", "codex_image_tool_arguments_rejected"})


def confirmed_pre_tool_failure(result: PrimaryResult) -> bool:
    """A live owner may check this evidence for a handoff. Never an execution permit."""
    return (
        isinstance(result, PrimaryResult)
        and result.route == "bridge" and result.state == "failed"
        and isinstance(result.provenance.get("attention_code"), str)
        and result.provenance.get("attention_code") in PRE_TOOL_FAILURES
        and not result.poll_failed and bool(result.task_id)
        and bool(result.provenance.get("attempt_id"))
        and result.receipt_id is None and result.image is None
    )


def can_request_withdrawal(result):
    return (isinstance(result, PrimaryResult) and result.route == "bridge"
            and result.state == "queued" and not result.poll_failed
            and bool(result.task_id and result.stalled_digest)
            and result.image is None and not result.receipt_id)


def pending_count(settings_or_path):
    root = Path(settings_or_path.state_dir if isinstance(settings_or_path, PrimarySettings) else settings_or_path)
    total = 0
    for path in root.rglob('primary.sqlite3') if root.exists() else []:
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            total += db.execute("SELECT count(*) FROM units WHERE state NOT IN ('api_ready','api_completed','acked','canceled','failed','expired') AND COALESCE(json_extract(data, '$.cancel_reconciled'), 0)=0").fetchone()[0]
    return total


class PrimaryTransport:
    def __init__(self, settings: PrimarySettings, client=None):
        self.settings = settings
        self.client = client or BridgeClient(settings.base_url, settings.token)
        self.path = Path(settings.state_dir) / 'primary.sqlite3'
        self._resolved_keys = {}
        self._capabilities_snapshot = _CAPABILITIES_UNSET
        self._capabilities_error = None

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Keep SQLite's transaction boundary inside the connection lifetime.
        with closing(sqlite3.connect(self.path, timeout=15)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS units (key TEXT PRIMARY KEY, digest TEXT NOT NULL, state TEXT NOT NULL, data TEXT NOT NULL, image BLOB)')
            db.row_factory = sqlite3.Row
            yield db

    async def close(self):
        await self.client.close()
    aclose = close

    async def __aenter__(self): return self
    async def __aexit__(self, *args): await self.close()

    @staticmethod
    def _identity(request):
        return request.product, request.owner_id, request.unit_id

    def _key(self, request):
        return self._resolved_keys.get(self._identity(request), request.key)

    def _find_row(self, request):
        if not self.path.exists(): return None
        with self._db() as db:
            row = db.execute('SELECT * FROM units WHERE key=?', (request.key,)).fetchone()
            if row is None and request.product == 'v2':
                row = db.execute(
                    "SELECT * FROM units WHERE json_extract(data,'$.product')=? "
                    "AND json_extract(data,'$.unit_id')=? LIMIT 1",
                    (request.product, request.unit_id),
                ).fetchone()
        if row:
            self._resolved_keys[self._identity(request)] = row['key']
        return row

    def _read(self, request):
        row = self._find_row(request)
        if row:
            data = json.loads(row['data'])
            if request.product == 'v2':
                legacy_bound_task = (
                    data.get('product') == 'v2'
                    and data.get('unit_id') == request.unit_id
                    and (data.get('payload') is not None or data.get('task_id') is not None)
                )
                current_identity = data.get('identity_version') == 'v2_plain_v1'
                if current_identity and row['digest'] != request.digest:
                    raise PrimaryError('request_semantics_changed')
                if not current_identity and not legacy_bound_task:
                    raise PrimaryError('legacy_request_identity_unavailable')
            elif row['digest'] != request.digest:
                raise PrimaryError('request_semantics_changed')
        return row

    def match_existing_request(self, candidates):
        """Select an existing request interpretation without changing its ledger row.

        Callers supply known versioned reconstructions, never arbitrary saved
        payloads. V2 legacy rows use their saved wire request and job identity.
        """
        candidates = tuple(candidates)
        if not candidates or len({request.key for request in candidates}) != 1:
            raise PrimaryError('invalid_request_candidates')
        row = self._find_row(candidates[0])
        if row is None: return None
        data = json.loads(row['data'])
        if candidates[0].product == 'v2' and data.get('identity_version') != 'v2_plain_v1':
            saved = data.get('payload')
            matches = []
            if isinstance(saved, dict) and isinstance(saved.get('parameters'), dict):
                for request in candidates:
                    if request.prompt != saved.get('prompt'):
                        continue
                    if all(saved['parameters'].get(key) == value for key, value in request.parameters.items()):
                        matches.append(request)
            if len(matches) == 1:
                return matches[0]
            raise PrimaryError('legacy_request_semantics_unavailable')
        for request in candidates:
            if request.digest == row['digest']:
                return request
        raise PrimaryError('request_semantics_changed')

    def _save(self, request, data, *, state=None, image=None):
        return self._save_key(self._key(request), data, state=state, image=image)

    def _save_key(self, key, data, *, state=None, image=None):
        state = state or data['state']
        data['state'] = state
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT data FROM units WHERE key=?',(key,)).fetchone()
            if old:
                previous=json.loads(old['data'])
                # A late Bridge poll must never undo the handoff or an API claim.
                if previous.get('route') == 'api' and data.get('route') == 'bridge':
                    return
                # A canceled observation after a lost withdrawal response is
                # not a user cancellation. Only the bound proof can settle it.
                if (previous.get('withdrawal_request') and not previous.get('cancel_requested')
                        and data.get('route') == 'bridge'):
                    return
                if previous.get('route') == 'api' and previous.get('state') in {'failed', 'api_completed'}:
                    return
                # A rejected receipt is terminal even if a concurrent poll has
                # just observed artifacts_ready. Never resurrect or ACK it.
                if previous.get('reason') in CANVAS_ERRORS:
                    return
                # A product has durably published this unit and retired only its
                # duplicate transport bytes. A stale poll/ACK cannot resurrect it.
                if previous.get('cache_retired'):
                    return
                for name in ('task_id','receipt_id','attempt_id','image','registration_ref','canvas'):
                    if previous.get(name) is not None:
                        if data.get(name) is not None and data[name]!=previous[name]:
                            raise PrimaryError('bridge_journal_identity_mismatch')
                        data[name]=previous[name]
                if previous.get('product') == 'v2':
                    for name in _BRIDGE_DIAGNOSTIC_FIELDS:
                        if name in previous:
                            data.setdefault(name, previous[name])
                if previous.get('cancel_requested'): data['cancel_requested']=True
                if previous.get('cancel_reconciled'): data['cancel_reconciled']=True
                if previous.get('cache_retirement_requested'):
                    data['cache_retirement_requested'] = True
                order={'preflight':0,'bridge_submission_unknown':1,'queued':2,'running':3,'execution_unknown':4,'awaiting_user':4,'canceled':5,'failed':5,'expired':5,'artifacts_ready':6,'acked':7}
                if previous['route']=='bridge' and data.get('reason') not in CANVAS_ERRORS and order.get(previous['state'],0)>order.get(state,0):
                    state=previous['state']
                    data['state']=state
            if data.get('cache_retirement_requested') and (
                    (state == 'acked' and data.get('registration_ref')) or state == 'api_completed'):
                data['cache_retired'] = True
                data.pop('payload', None)
                db.execute('UPDATE units SET state=?,data=?,image=NULL WHERE key=?',
                           (state, _json(data), key))
            else:
                db.execute('UPDATE units SET state=?,data=?,image=COALESCE(?,image) WHERE key=?',
                           (state, _json(data), image, key))

    def _start(self, request, *, v3_canvas_recovery=None, v3_canvas_route=None, v3_exact_bridge=False):
        data = dict(product=request.product, owner_hash=_hash(request.owner_id.encode()), unit_id=request.unit_id, route='bridge', state='preflight', reason='bridge_primary', origin_key='rb_'+request.key,
                    execution_key=request.execution_key, endpoint=self.settings.base_url,
                    workspace=self.settings.workspace, profile=self.settings.profile)
        if request.product == 'v2':
            data['identity_version'] = 'v2_plain_v1'
        if v3_canvas_recovery is not None:
            data['v3_canvas_recovery'] = v3_canvas_recovery
        if v3_canvas_route is not None:
            if v3_exact_bridge:
                data['profile'] = 'alchemy-exact-image'
            else:
                data.update(route='api', state='api_ready', reason='v3_certified_canvas')
            data['v3_canvas_route'] = v3_canvas_route
        with self._db() as db:
            db.execute('INSERT OR IGNORE INTO units(key,digest,state,data) VALUES(?,?,?,?)',
                       (request.key,request.digest,data['state'],_json(data)))
        return self._read(request)

    def prepare_v3_canvas(self, request, contract, *, recovery_parent=None, prefer_exact_bridge=False):
        """Bind a new V3 unit under the existing per-job admission gate.

        The original Bridge failure is never rewritten. The recovery is a
        sibling with its own claim and a deterministic, single logical slot.
        """
        if request.product != 'v3' or request.canvas is None:
            raise PrimaryError('bridge_invalid_canvas_binding')
        if recovery_parent is not None:
            old = self._read(recovery_parent)
            if old is None:
                return None
            data = json.loads(old['data'])
            if (recovery_parent.product != 'v3' or recovery_parent.owner_id != request.owner_id
                    or request.unit_id != recovery_parent.unit_id + ':canvas'
                    or data.get('v3_canvas_recovery') != contract
                    or old['state'] != 'failed' or data.get('route') != 'bridge'
                    or data.get('reason') != 'bridge_canvas_mismatch'
                    or not all(data.get(name) for name in ('task_id', 'receipt_id', 'attempt_id', 'canvas'))
                    or any(data.get(name) for name in ('cancel_requested', 'registration_ref', 'image', 'cache_retired'))
                    or old['image'] is not None):
                return None
        if recovery_parent is None and contract['mode'] == 'recovery':
            return self._result(self._start(request, v3_canvas_recovery=contract))
        if prefer_exact_bridge and (recovery_parent is not None or contract.get('mode') != 'primary'
                or request.canvas.ratio != '9:16' or contract.get('size') != '864x1536'
                or contract.get('model') != 'gpt-image-2' or contract.get('mime_type') != 'image/png'
                or len(request.references) > 1):
            raise PrimaryError('bridge_invalid_canvas_binding')
        binding = self._start(request, v3_canvas_route=contract, v3_exact_bridge=prefer_exact_bridge)
        return self._result(binding)

    def finish_v3_canvas_api(self, request, canvas, *, image=None, failure=None):
        """Persist the verified return before V3 starts publication."""
        key = self._key(request)
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM units WHERE key=?', (key,)).fetchone()
            if not row or row['digest'] != request.digest:
                raise PrimaryError('bridge_invalid_canvas_binding')
            data = json.loads(row['data'])
            if (data.get('route') != 'api' or not data.get('v3_canvas_route')
                    or row['state'] != 'api_execution_unknown' or data.get('cancel_requested')
                    or row['image'] is not None):
                raise PrimaryError('bridge_checkpoint_not_current')
            data['canvas'] = canvas
            if failure:
                data.update(state='failed', reason=failure)
                content = None
            else:
                data['image'] = dict(mime_type=image.mime_type, width=image.width, height=image.height,
                                     size=len(image.content))
                content = image.content
            db.execute('UPDATE units SET state=?,data=?,image=? WHERE key=?',
                       (data['state'], _json(data), content, key))
            return self._result(db.execute('SELECT * FROM units WHERE key=?', (key,)).fetchone())

    @classmethod
    def read_batch(cls, settings, product, owner_id, unit_prefix):
        """Inspect existing units without creating a database, client, task or claim.

        This checks identity only. Normal resolve must still match the full request
        digest before a checkpoint can be used or another image admitted.
        """
        path = Path(settings.state_dir) / 'primary.sqlite3'
        if not path.is_file():
            return {}
        units = {}
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            db.row_factory = sqlite3.Row
            for row in db.execute("SELECT * FROM units WHERE instr(json_extract(data,'$.unit_id'),?)=1",
                                  (unit_prefix,)):
                data = json.loads(row['data'])
                request = PrimaryRequest(product, owner_id, data['unit_id'], '', {})
                if (data['product'] != product or data['owner_hash'] != _hash(owner_id.encode())
                        or row['key'] != request.key or data['origin_key'] != 'rb_' + request.key
                        or data['execution_key'] != request.execution_key or row['state'] != data['state']):
                    raise PrimaryError('batch_identity_mismatch')
                units[request.unit_id] = cls._result(row)
        return units

    @staticmethod
    def _result(row):
        data=json.loads(row['data']); image=None
        if row['image'] is not None and not data.get('cancel_requested'):
            meta=data['image']; image=OriginalImage(bytes(row['image']),meta['mime_type'],meta['width'],meta['height'])
        provenance={k:v for k,v in data.items() if k in {'product','profile','route','state','reason','origin_key','execution_key','task_id','receipt_id','attempt_id','image','queue_active_count','queue_limit','queue_observed_at','capability_rejection'}}
        for field in (*_BRIDGE_DIAGNOSTIC_FIELDS, 'api_http_status', 'api_not_submitted', 'canvas', 'v3_canvas_route'):
            if field in data:
                provenance[field] = data[field]
        deadline = (data.get('payload') or {}).get('deadline')
        if isinstance(deadline, str): provenance['deadline'] = deadline
        if isinstance(data.get('attention_code'), str): provenance['attention_code'] = data['attention_code']
        if data.get('cancel_requested') and data['state'] not in {'canceled','failed','expired'}:
            data['state']='cancel_requested'
        provenance['policy_version']='rb14'
        if data['route']=='bridge':
            provenance.update(execution_profile_id=data['profile'], execution_profile_revision='1',
                              actual_provider='render_bridge', provider_evidence='transport_only',
                              actual_model=None, model_evidence='not_reported')
        if 'queue_observed_at' in provenance:
            provenance['queue_snapshot_diagnostic']=True
        return PrimaryResult(data['route'],data['state'],data['reason'],data['origin_key'],data['execution_key'],data.get('task_id'),data.get('receipt_id'),image,provenance)

    @staticmethod
    async def _stage_input_once(operation):
        try:
            return await operation()
        except BridgeError as error:
            if error.code != 'store_busy' or error.status != 503:
                raise
            if error.retry_not_before is not None:
                await asyncio.sleep(max(0.0, error.retry_not_before - time.time()))
            return await operation()

    def has_binding(self, request):
        return self._read(request) is not None

    def cached_result(self, request):
        """Inspect an existing exact binding without HTTP or new admission."""
        row = self._read(request)
        return self._result(row) if row is not None else None

    has_unit = has_binding

    async def _capabilities_with_one_retry(self):
        """Retry only the idempotent preflight GET, at most once."""
        try:
            return await self.client.capabilities()
        except BridgeError as error:
            if not error.retryable:
                raise
            if error.retry_not_before is not None and error.retry_not_before > time.time():
                raise
        return await self.client.capabilities()

    async def capabilities(self):
        """Share one bounded capability probe across preflight consumers."""
        if self._capabilities_snapshot is not _CAPABILITIES_UNSET:
            return self._capabilities_snapshot
        if self._capabilities_error is not None:
            raise self._capabilities_error
        try:
            self._capabilities_snapshot = await self._capabilities_with_one_retry()
        except BridgeError as error:
            self._capabilities_error = error
            raise
        return self._capabilities_snapshot

    async def _take_capabilities(self):
        """Consume the preflight snapshot once, then refresh for the next unit."""
        try:
            return await self.capabilities()
        finally:
            self._capabilities_snapshot = _CAPABILITIES_UNSET
            self._capabilities_error = None

    def _api(self, request, data, reason, *, first_create=False, failure_stage=None, error=None):
        data.update(route='api',state='api_ready',reason=reason)
        if request.product in {'v2', 'v3'} and failure_stage:
            data.update(_bridge_failure_diagnostics(failure_stage, error))
        expected = 'bridge_submission_unknown' if first_create else 'preflight'
        key = self._key(request)
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            previous=db.execute('SELECT state,data FROM units WHERE key=?',(key,)).fetchone()
            if previous and previous['state']==expected and not json.loads(previous['data']).get('cancel_requested'):
                db.execute('UPDATE units SET state=?,data=? WHERE key=? AND state=?',
                           ('api_ready',_json(data),key,expected))
        return self._result(self._read(request))

    def release_unstarted_image(self, request, result):
        """Transfer a proven pre-tool rejection only from the live generation path.

        Keep the original job, unit, task and attempt for audit. The API call
        still requires the normal single-use claim. Status-only readers cannot
        claim or initiate an API request.
        """
        if request.product not in {'v1', 'lab', 'v2', 'v3'} or not confirmed_pre_tool_failure(result):
            return result
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM units WHERE key=?', (self._key(request),)).fetchone()
            if not row or row['digest'] != request.digest:
                raise PrimaryError('bridge_task_identity_mismatch')
            data = json.loads(row['data'])
            self._check_scope(data)
            if (data['route'] == 'bridge' and row['state'] == data['state'] == 'failed'
                    and data.get('product') == request.product and data.get('unit_id') == request.unit_id
                    and row['key'] == request.key
                    and (request.product != 'v2' or data.get('identity_version') == 'v2_plain_v1')
                    and data['origin_key'] == result.origin_key and data['execution_key'] == result.execution_key
                    and data.get('task_id') == result.task_id and data.get('attempt_id')
                    and data['attempt_id'] == result.provenance.get('attempt_id')
                    and data.get('attention_code') == result.provenance['attention_code']
                    and data.get('profile') == 'codex-image'
                    and row['image'] is None and not any(data.get(k) for k in (
                        'cancel_requested', 'receipt_id', 'registration_ref', 'image', 'cache_retired'))):
                data.update(route='api', state='api_ready', reason=data['attention_code'])
                db.execute("UPDATE units SET state='api_ready',data=? WHERE key=? AND state='failed'",
                           (_json(data), self._key(request)))
        return self._result(self._read(request))

    async def withdraw_stalled(self, request, result):
        """Live generation only. Persist intent before I/O and fence before API claim."""
        if not can_request_withdrawal(result) or request.product not in {"v1", "v2", "v3", "lab"}:
            return result
        key = self._key(request)
        if key != request.key:
            return result  # A legacy alias is only sufficient for reconciliation.
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM units WHERE key=?", (key,)).fetchone()
            if not row or row["digest"] != request.digest:
                raise PrimaryError("bridge_task_identity_mismatch")
            data = json.loads(row["data"])
            self._check_scope(data)
            if (data["route"] != "bridge" or data["state"] != "queued" or row["state"] != "queued"
                    or row["image"] is not None or any(data.get(k) for k in (
                        "receipt_id", "image", "registration_ref", "cancel_requested", "cache_retired"))
                    or (request.product == "v2" and data.get("identity_version") != "v2_plain_v1")):
                return self._result(row)
            if (data.get("product") != request.product or data.get("unit_id") != request.unit_id
                    or data.get("owner_hash") != _hash(request.owner_id.encode())
                    or data.get("task_id") != result.task_id or not data.get("attempt_id")
                    or data["attempt_id"] != result.provenance.get("attempt_id")
                    or data["origin_key"] != result.origin_key or data["execution_key"] != result.execution_key
                    or data["execution_key"] != request.execution_key
                    or result.stalled_digest != _hash(_json(data["payload"]).encode())):
                raise PrimaryError("bridge_task_identity_mismatch")
            intent = dict(schema_version="1", withdrawal_key="withdraw_" + _hash(key.encode()),
                          origin_key=data["origin_key"], attempt_id=data["attempt_id"],
                          task_digest=result.stalled_digest)
            resume = data.get("withdrawal_request") is not None
            if resume and data["withdrawal_request"] != intent:
                raise PrimaryError("bridge_task_identity_mismatch")
            if not resume:
                data["withdrawal_request"] = intent
                db.execute("UPDATE units SET data=? WHERE key=?", (_json(data), key))

        async def lookup():
            return await self.client.withdrawal(result.task_id, intent["withdrawal_key"])

        proof = None
        if resume:
            try:
                proof = await lookup()
            except BridgeError as error:
                if error.status != 404 or error.code != "not_found":
                    return replace(result, poll_failed=True)
        if proof is None:
            try:
                proof = await self.client.withdraw_before_start(
                    result.task_id, {**intent, "require_stalled": True})
            except BridgeError as error:
                if error.status != 409 or error.code not in {"preparation_active", "withdrawal_not_safe"}:
                    try:
                        proof = await lookup()
                    except BridgeError:
                        return replace(result, poll_failed=True)
                # A rejected guard returns ownership to ordinary polling. No
                # timeout or unknown response constitutes proof of withdrawal.
        if proof is not None:
            expected = dict(intent, status="withdrawn_before_start", task_id=result.task_id)
            if (not isinstance(proof, dict) or any(proof.get(k) != v for k, v in expected.items())
                    or not isinstance(proof.get("withdrawal_ref"), str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", proof["withdrawal_ref"])):
                raise PrimaryError("bridge_withdrawal_proof_mismatch")
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM units WHERE key=?", (key,)).fetchone()
            if not row or row["digest"] != request.digest:
                raise PrimaryError("bridge_task_identity_mismatch")
            current = json.loads(row["data"])
            if current == data and row["state"] == "queued" and row["image"] is None:
                current.pop("withdrawal_request")
                if proof is not None:
                    current.update(route="api", state="api_ready", reason="bridge_preparation_stalled",
                                   withdrawal_proof=proof)
                db.execute("UPDATE units SET state=?,data=? WHERE key=?",
                           (current["state"], _json(current), key))
        return self._result(self._read(request))

    def claim_api(self, request):
        row=self._read(request)
        if row is None and not self.settings.enabled:
            row=self._start(request)
            self._api(request,json.loads(row['data']),'bridge_disabled')
            row=self._read(request)
        if not row: raise PrimaryError('route_not_resolved')
        data=json.loads(row['data'])
        if data['route']!='api': raise PrimaryError('bridge_owns_execution')
        data['state']='api_execution_unknown'
        with self._db() as db:
            result=db.execute("UPDATE units SET state=?,data=? WHERE key=? AND state='api_ready'",('api_execution_unknown',_json(data),self._key(request)))
            return result.rowcount==1

    def complete_api(self, request):
        row=self._read(request)
        if not row: raise PrimaryError('route_not_resolved')
        data=json.loads(row['data'])
        if data['route']!='api' or row['state'] not in {'api_execution_unknown','api_completed'}:
            raise PrimaryError('api_not_claimed')
        self._save(request,data,state='api_completed')

    def reject_api(self, request, http_status, *, not_submitted=False):
        """Close a definitive rejection or a confirmed pre-send failure, never a timeout."""
        if not_submitted is True:
            if http_status is not None:
                raise PrimaryError('api_rejection_unconfirmed')
        elif type(http_status) is not int or http_status not in API_REJECTION_STATUSES:
            raise PrimaryError('api_rejection_unconfirmed')
        row = self._read(request)
        if row is None:
            raise PrimaryError('route_not_resolved')
        data = json.loads(row['data'])
        if data['route'] != 'api':
            raise PrimaryError('bridge_owns_execution')
        field, value = ('$.api_not_submitted', True) if not_submitted else ('$.api_http_status', http_status)
        with self._db() as db:
            # Update the current row in place. A late error cannot undo cancellation or completion.
            db.execute("""UPDATE units SET state='failed',
                          data=json_set(data,'$.state','failed',?,json(?))
                          WHERE key=? AND state='api_execution_unknown' AND image IS NULL
                          AND COALESCE(json_extract(data,'$.cancel_requested'),0)=0""",
                       (field, _json(value), self._key(request)))

    @staticmethod
    def _support_rejection(request, caps, profile):
        selected=next((p for p in caps.get('profiles',[]) if p.get('execution_profile_id')==profile and p.get('execution_profile_revision')=='1'),None)
        if not selected: return {'code':'profile_not_advertised'}
        pc=selected.get('parameter_contract',{}); ic=selected.get('image_options_contract',{})
        limits=selected.get('limits',{})
        width=request.parameters.get('width',32); height=request.parameters.get('height',32); seed=request.parameters.get('seed',0)
        if not isinstance(request.prompt,str) or not 1<=len(request.prompt)<=16000: return {'code':'prompt_contract'}
        if type(width) is not int or type(height) is not int or min(width,height)<1: return {'code':'dimensions_invalid'}
        if max(width,height)>limits.get('max_dimension',40000) or width*height>limits.get('max_image_pixels',40000000): return {'code':'dimensions_over_profile_limit'}
        if type(seed) is not int or not 0<=seed<=2**32-1: return {'code':'seed_contract'}
        if request.binding_id is not None and (not isinstance(request.binding_id,str) or not 1<=len(request.binding_id)<=256): return {'code':'binding_id_contract'}
        extra_parameters=set(request.parameters)-{'width','height','seed','image_options','codex_adapter'}
        if extra_parameters: return {'code':'parameter_not_advertised'}
        adapter = request.parameters.get('codex_adapter')
        if 'codex_adapter' in request.parameters and (profile != 'codex-image' or adapter != 'codex_cli_imagegen_v1' or adapter not in pc.get('codex_adapter', {}).get('values', [])): return {'code':'adapter_not_advertised'}
        if adapter is not None:
            adapter_contract = pc.get('codex_adapter')
            ic = adapter_contract.get('image_options_contract') if isinstance(adapter_contract, dict) else None
            if not isinstance(ic, dict): return {'code':'adapter_option_contract_missing'}
        options=request.parameters.get('image_options')
        if options is not None:
            if not isinstance(options,dict) or options.get('schema_version')!='1': return {'code':'image_options_schema'}
            option_keys=set(options)-{'schema_version','quality','output_format','transparent_background'}
            if option_keys: return {'code':'image_option_not_advertised'}
            if 'quality' in options and options['quality'] not in ic.get('quality',{}).get('values',[]): return _capability_rejection('image_option_not_advertised','quality')
            if 'output_format' in options and options['output_format'] not in ic.get('output_format',{}).get('values',[]): return _capability_rejection('image_option_not_advertised','output_format')
            if 'transparent_background' in options and options['transparent_background'] not in ic.get('transparent_background',{}).get('values',[]): return _capability_rejection('image_option_not_advertised','transparent_background')
        if len(request.references)>ic.get('references',{}).get('max_count',0): return {'code':'reference_count_over_profile_limit'}
        if any(r.mime_type not in {'image/png','image/jpeg'} or len(r.content)<1 for r in request.references): return {'code':'reference_input_format'}
        input_limits=caps.get('limits',{})
        if (not isinstance(input_limits,dict)
                or type(input_limits.get('max_input_bytes')) is not int
                or input_limits['max_input_bytes'] < 1
                or type(input_limits.get('max_input_image_pixels')) is not int
                or input_limits['max_input_image_pixels'] < 1):
            return {'code':'reference_input_limits_not_advertised'}
        max_input_bytes=min(input_limits['max_input_bytes'],MAX_REFERENCE_INPUT_BYTES)
        if any(len(r.content)>max_input_bytes for r in request.references): return {'code':'reference_input_over_byte_limit'}
        max_input_image_pixels=min(input_limits['max_input_image_pixels'],MAX_REFERENCE_INPUT_PIXELS)
        for reference in request.references:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('error', Image.DecompressionBombWarning)
                    with Image.open(io.BytesIO(reference.content)) as image:
                        width,height=image.size
                        expected_format={'image/png':'PNG','image/jpeg':'JPEG'}.get(reference.mime_type)
                        if expected_format is None or image.format != expected_format or getattr(image,'n_frames',1)!=1:
                            return {'code':'reference_input_format'}
                        if width*height>max_input_image_pixels:
                            return {'code':'reference_input_over_pixel_limit'}
                        image.verify()
            except (Image.DecompressionBombError, Image.DecompressionBombWarning):
                return {'code':'reference_input_over_pixel_limit'}
            except (OSError, ValueError):
                return {'code':'reference_input_invalid'}
        for key,value in request.hard_requirements.items():
            if value is None or value is False or value=='': continue
            if key=='output_format' and value in ic.get('output_format',{}).get('values',[]) and options and options.get('output_format')==value: continue
            if key=='quality' and value=='auto': continue
            if key=='exact_dimensions' and pc.get('dimension_semantics')=='exact_output_match': continue
            if key=='reference_fusion' and request.references and len(request.references)<=ic.get('references',{}).get('max_count',0): continue
            if key=='reference_semantics' and value==pc.get('reference_semantics'): continue
            return _capability_rejection('hard_requirement_not_advertised',key)
        return None

    @staticmethod
    def _safe_support_rejection(request, caps, profile):
        try:
            if not isinstance(caps, dict):
                return {'code':'capability_contract_invalid'}
            for key in ('admission', 'routing_availability_v1'):
                if key in caps and not isinstance(caps[key], dict):
                    return {'code':'capability_contract_invalid'}
            availability = caps.get('routing_availability_v1')
            if availability is not None and 'profiles' in availability and not isinstance(availability['profiles'], list):
                return {'code':'capability_contract_invalid'}
            profiles = caps.get('profiles', [])
            if not isinstance(profiles, list) or any(not isinstance(item, dict) for item in profiles):
                return {'code':'capability_contract_invalid'}
            selected = next((item for item in profiles
                             if item.get('execution_profile_id') == profile
                             and item.get('execution_profile_revision') == '1'), None)
            if selected is not None:
                for key in ('parameter_contract', 'image_options_contract', 'limits'):
                    if key in selected and not isinstance(selected[key], dict):
                        return {'code':'capability_contract_invalid'}
                parameter_contract = selected.get('parameter_contract', {})
                if 'codex_adapter' in parameter_contract:
                    adapter_contract = parameter_contract['codex_adapter']
                    if not isinstance(adapter_contract, dict):
                        return {'code':'capability_contract_invalid'}
                    if ('image_options_contract' in adapter_contract
                            and not isinstance(adapter_contract['image_options_contract'], dict)):
                        return {'code':'capability_contract_invalid'}
                image_contract = (adapter_contract.get('image_options_contract', {})
                                  if isinstance(parameter_contract.get('codex_adapter'), dict)
                                  else selected.get('image_options_contract', {}))
                if any(key in image_contract and not isinstance(image_contract[key], dict)
                       for key in ('quality', 'output_format', 'transparent_background', 'references')):
                    return {'code':'capability_contract_invalid'}
                for contract in image_contract.values():
                    if isinstance(contract, dict) and 'values' in contract and not isinstance(contract['values'], list):
                        return {'code':'capability_contract_invalid'}
            return PrimaryTransport._support_rejection(request, caps, profile)
        except (AttributeError, KeyError, TypeError):
            return {'code':'capability_contract_invalid'}

    @staticmethod
    def _codex_native_defaults(request, caps, profile):
        """Drop unsupported optional image controls from new Codex adapter payloads.

        The original request remains the durable identity and API fallback input;
        only the Bridge payload uses CLI-native defaults for unadvertised options.
        """
        if request.parameters.get('codex_adapter') != 'codex_cli_imagegen_v1':
            return request
        profiles = caps.get('profiles') if isinstance(caps, dict) else None
        if not isinstance(profiles, list):
            return request
        selected = next((item for item in profiles
                         if isinstance(item, dict)
                         and item.get('execution_profile_id') == profile
                         and item.get('execution_profile_revision') == '1'), None)
        if selected is None:
            return request
        parameter_contract = selected.get('parameter_contract')
        adapter_contract = parameter_contract.get('codex_adapter') if isinstance(parameter_contract, dict) else None
        image_contract = adapter_contract.get('image_options_contract') if isinstance(adapter_contract, dict) else None
        if not isinstance(image_contract, dict):
            return request
        options = request.parameters.get('image_options')
        if not isinstance(options, dict):
            return request
        normalized = dict(options)
        for field in ('quality', 'output_format', 'transparent_background'):
            if field not in normalized:
                continue
            contract = image_contract.get(field)
            values = contract.get('values') if isinstance(contract, dict) else None
            if not isinstance(values, list) or normalized[field] not in values:
                normalized.pop(field, None)
        parameters = dict(request.parameters)
        if set(normalized) <= {'schema_version'}:
            parameters.pop('image_options', None)
        else:
            parameters['image_options'] = normalized
        if parameters == request.parameters:
            return request
        return replace(request, parameters=parameters)

    @staticmethod
    def _supported(request, caps, profile):
        return PrimaryTransport._safe_support_rejection(request, caps, profile) is None

    async def resolve(self, request, *, existing_only=False, expected_task_id=None):
        row=self._read(request)
        if existing_only:
            if row is None:
                raise PrimaryError('bridge_task_binding_missing')
            saved=json.loads(row['data'])
            if (saved.get('route') != 'bridge' or not isinstance(expected_task_id, str)
                    or not expected_task_id or saved.get('task_id') != expected_task_id):
                raise PrimaryError('bridge_task_identity_mismatch')
            # A preflight row has not durably crossed the Bridge submission
            # boundary. It cannot prove an existing task and must never enter
            # the normal API-fallback/create path during status-only recovery.
            if row['state'] == 'preflight' or saved.get('state') == 'preflight':
                raise PrimaryError('bridge_task_binding_missing')
        if row is None and not self.settings.enabled:
            return PrimaryResult('api','api_ready','bridge_disabled','rb_'+request.key,request.execution_key)
        row=row or self._start(request)
        data=json.loads(row['data'])
        if data.get('reason') in CANVAS_ERRORS:
            return self._result(row)
        if data['route']=='api' or row['image'] is not None or row['state']=='acked' or (row['state']=='canceled' and not data.get('payload')): return self._result(row)
        self._check_scope(data)
        if data.get("withdrawal_request") and not data.get("cancel_requested"):
            return replace(self._result(row), stalled_digest=data["withdrawal_request"]["task_digest"])
        if data['state']=='preflight':
            if not self.settings.enabled: return self._api(request,data,'bridge_disabled')
            if not self.settings.base_url or not self.settings.token:
                reason = 'bridge_configuration_unavailable' if request.product == 'v3' else 'bridge_unavailable'
                return self._api(request,data,reason,failure_stage='configuration')
            try: caps=await self._take_capabilities()
            except BridgeError as error:
                reason = 'bridge_capabilities_unavailable' if request.product == 'v3' else 'bridge_unavailable'
                return self._api(request,data,reason,failure_stage='capabilities',error=error)
            queue=caps.get('queue',{})
            if isinstance(queue,dict):
                for source,target in (('active_tasks','queue_active_count'),('max_queued_tasks','queue_limit')):
                    value=queue.get(source)
                    if type(value) is int and value>=0: data[target]=value
                if 'queue_active_count' in data or 'queue_limit' in data:
                    data['queue_observed_at']=datetime.now(timezone.utc).isoformat()
            profile = data['profile']
            if profile == 'alchemy-exact-image':
                advertised = next((item for item in caps.get('profiles', []) if isinstance(item, dict)
                                   and item.get('execution_profile_id') == profile
                                   and item.get('execution_profile_revision') == '1'), {})
                contract = advertised.get('parameter_contract')
                contract = contract if isinstance(contract, dict) else {}
                health = caps.get('routing_availability_v1')
                availability = health.get('profiles') if isinstance(health, dict) else None
                availability = availability if isinstance(availability, list) else []
                ready = any(isinstance(item, dict) and item.get('profile_id') == profile
                            and item.get('profile_revision') == '1' and item.get('health') == 'available'
                            for item in availability)
                if (not ready or contract.get('native_sizes') != ['864x1536']
                        or contract.get('executor_kind') != 'openai_images_api'
                        or contract.get('dimension_semantics') != 'exact_output_match'):
                    return self._api(request,data,'bridge_exact_executor_unavailable')
                payload_request=replace(request, parameters={'width': 864, 'height': 1536,
                    'image_options': {'schema_version': '1', 'quality': 'auto', 'output_format': 'png'}})
            else:
                payload_request=self._codex_native_defaults(request,caps,profile)
            rejection=self._safe_support_rejection(payload_request,caps,profile)
            if rejection is not None:
                if request.product in {'v2', 'v3'}:
                    data['capability_rejection'] = rejection
                return self._api(request,data,'bridge_capability_unsupported')
            if caps.get('admission',{}).get('accepting_new_tasks') is False:
                reason = 'bridge_admission_closed' if request.product == 'v3' else 'bridge_unavailable'
                return self._api(request,data,reason,failure_stage='admission')
            # Profile health is execution telemetry, not task-admission authority.
            # Capabilities plus accepting admission decide whether this request
            # may reach Bridge; executor attention is reported by the owned task.
            references=[]
            reference_stage = 'reference_upload'
            try:
                for index,ref in enumerate(request.references):
                    if request.product == 'v2':
                        reference_stage = 'reference_reservation'
                    input_payload=dict(input_key=f'{data["origin_key"]}_{index}',size=len(ref.content),mime_type=ref.mime_type)
                    item=await self._stage_input_once(lambda: self.client.create_input(input_payload))
                    ref_id=item.get('input_id') or item.get('input_ref')
                    if not ref_id: raise BridgeError('invalid_bridge_response')
                    reference_stage = 'reference_upload'
                    receipt = None
                    if request.product == 'v2' and isinstance(ref_id, str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,128}', ref_id):
                        receipt = {'input_id': ref_id, 'upload_state': 'not_confirmed'}
                        status = getattr(item, 'http_status', None)
                        if status is not None:
                            receipt['reservation_http_status'] = status
                        data.setdefault('bridge_reference_uploads', []).append(receipt)
                    uploaded = await self._stage_input_once(lambda: self.client.upload_input(ref_id,ref.content,ref.mime_type))
                    if receipt is not None and isinstance(uploaded, dict):
                        status = getattr(uploaded, 'http_status', None)
                        if status is not None:
                            receipt['upload_http_status'] = status
                        if uploaded.get('state') == 'ready' and uploaded.get('input_id') == ref_id:
                            receipt['upload_state'] = 'ready'
                    references.append(dict(input_ref=ref_id,role='reference'))
            except BridgeError as error:
                if error.code == 'store_busy' and error.status == 503:
                    pending=self._result(self._read(request))
                    provenance=dict(pending.provenance)
                    provenance.update(state='failed',reason='bridge_store_busy')
                    return replace(pending,state='failed',reason='bridge_store_busy',provenance=provenance)
                reason = 'bridge_reference_upload_unavailable' if request.product == 'v3' else 'bridge_unavailable'
                return self._api(request,data,reason,failure_stage=reference_stage,error=error)
            payload=dict(schema_version='1',origin_key=data['origin_key'],binding_id=request.binding_id or self._key(request),
                         operation='image.generate',execution_profile_id=data['profile'],execution_profile_revision='1',
                         prompt=request.prompt,parameters=payload_request.parameters,references=references,output_slot={'slot_id':'primary','count':1},
                         deadline=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat(),routing='bridge_only')
            data.update(payload=payload,state='bridge_submission_unknown')
            # CAS is the only create permit, across workers/processes. Store the exact wire payload first.
            with self._db() as db:
                won=db.execute("UPDATE units SET state=?,data=? WHERE key=? AND state='preflight'",(data['state'],_json(data),self._key(request))).rowcount==1
            if not won: return self._result(self._read(request))
            try: task=await self.client.create_task(payload)
            except BridgeError as error:
                if (error.code,error.status) in {('queue_capacity',429),('bridge_draining',503),('node_unavailable',503)}:
                    if error.code == 'queue_capacity':
                        reason = 'bridge_queue_capacity'
                    else:
                        reason = 'bridge_task_submission_unavailable' if request.product == 'v3' else 'bridge_unavailable'
                    return self._api(request,data,reason,first_create=True,failure_stage='task_submission',error=error)
                if request.product == 'v2':
                    diagnostics = _bridge_failure_diagnostics('task_submission', error)
                    with self._db() as db:
                        db.execute(
                            "UPDATE units SET data=json_patch(data, ?) WHERE key=? AND state='bridge_submission_unknown'",
                            (_json(diagnostics), self._key(request)),
                        )
                return self._result(self._read(request))
            status = getattr(task, 'http_status', None)
            if request.product == 'v2' and status is not None:
                data['bridge_admission_http_status'] = status
        else:
            try: task=await self.client.by_origin(data['origin_key'])
            except BridgeError: return replace(self._result(row), poll_failed=True)
        if task.get('origin_key')!=data['origin_key'] or task.get('request')!=data.get('payload'):
            raise PrimaryError('bridge_task_identity_mismatch')
        if not task.get('remote_task_id'): raise PrimaryError('invalid_bridge_task')
        if existing_only and task['remote_task_id'] != expected_task_id:
            raise PrimaryError('bridge_task_identity_mismatch')
        attention = task.get('action_required_detail')
        attention_code = attention.get('code') if isinstance(attention, dict) else None
        if not isinstance(attention_code, str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,63}', attention_code):
            attention_code = None
        if attention_code in PRE_TOOL_FAILURES and not (
                task.get('state') == 'failed' and task.get('delivery_ack') == 'pending'
                and 'receipt_id' in task and task['receipt_id'] is None
                and all(isinstance(task.get(k), str) and task[k] for k in ('attempt_id', 'remote_task_id'))):
            attention_code = None
        data.update(task_id=task['remote_task_id'],state=task.get('state','bridge_submission_unknown'),attempt_id=task.get('attempt_id'),receipt_id=task.get('receipt_id'))
        if attention_code:
            data['attention_code'] = attention_code
        else:
            data.pop('attention_code', None)
        self._save(request,data)
        if data.get('cancel_requested') and data['state'] not in {'canceled','failed','expired','artifacts_ready'}:
            try: await self.client.cancel(data['task_id'])
            except BridgeError: pass
        if data.get('receipt_id'):
            await self._download(request,data)
        result = self._result(self._read(request))
        prep = task.get("preparation")
        if (task.get("state") == "queued" and isinstance(prep, dict) and prep.get("stalled") is True
                and task.get("delivery_ack") == "pending" and "receipt_id" in task and task["receipt_id"] is None
                and not attention_code and task.get("attempt_id") and task.get("task_digest")
                and task["task_digest"] == _hash(_json(data["payload"]).encode())):
            return replace(result, stalled_digest=task["task_digest"])
        return result

    async def _download(self, request, data):
        try:
            receipt=await self.client.receipt(data['receipt_id'])
            if (receipt.get('task_id')!=data['task_id'] or receipt.get('receipt_id')!=data['receipt_id']
                    or not data.get('attempt_id') or receipt.get('attempt_id')!=data['attempt_id']
                    or receipt.get('execution_profile_id')!=data['profile']
                    or receipt.get('execution_profile_revision')!='1' or receipt.get('slot_id')!='primary'):
                raise PrimaryError('bridge_receipt_identity_mismatch')
            content,_=await self.client.artifact(receipt['artifact_id'],16777216)
        except BridgeError: return
        if len(content)!=receipt.get('size'):
            raise PrimaryError('bridge_artifact_size_mismatch')
        try:
            with Image.open(io.BytesIO(content)) as im:
                width,height=im.size; mime=Image.MIME.get(im.format)
                if width*height>40000000 or getattr(im,'n_frames',1)!=1: raise ValueError()
                im.verify()
            with Image.open(io.BytesIO(content)) as im: im.load()
        except Exception:
            raise PrimaryError('bridge_artifact_decode_failed') from None
        if mime!=receipt.get('mime_type') or receipt.get('dimensions')!={'width':width,'height':height}:
            raise PrimaryError('bridge_artifact_metadata_mismatch')
        options=request.parameters.get('image_options',{})
        if request.hard_requirements.get('exact_dimensions') and (width,height)!=(request.parameters.get('width'),request.parameters.get('height')):
            raise PrimaryError('bridge_artifact_dimensions_mismatch')
        if options.get('output_format') and mime!='image/'+options['output_format']:
            raise PrimaryError('bridge_artifact_format_mismatch')
        if request.canvas:
            target = request.canvas
            data['canvas'] = dict(aspect_ratio=target.ratio, native_width=width, native_height=height, native_bytes=len(content),
                                  target_width=target.width, target_height=target.height, exact=target.exact)
            if (not target.matches(width, height)
                    or (data['profile'] == 'alchemy-exact-image' and (width, height) != (864, 1536))):
                data['reason'] = 'bridge_canvas_mismatch'
                self._save(request, data, state='failed')
                return
            if target.exact and (width, height) != (target.width, target.height):
                try:
                    content = await asyncio.to_thread(target.deliver, content, width, height)
                    with Image.open(io.BytesIO(content)) as delivered:
                        if delivered.size != (target.width, target.height) or Image.MIME.get(delivered.format) != mime:
                            raise ValueError('invalid delivered canvas')
                        delivered.verify()
                except (OSError, ValueError, KeyError, OverflowError):
                    data['reason'] = 'bridge_canvas_conversion_failed'
                    self._save(request, data, state='failed')
                    return
                width, height = target.width, target.height
                data['canvas']['resized'] = True
        # The native receipt was verified above. From here on the delivery
        # bytes own publication, duplicate detection and retirement proofs.
        data['image']=dict(mime_type=mime,width=width,height=height,size=len(content))
        self._save(request,data,state='artifacts_ready',image=content)

    def _check_scope(self, data):
        exact = (data.get('product') == 'v3' and data.get('profile') == 'alchemy-exact-image'
                 and (data.get('v3_canvas_route') or {}).get('size') == '864x1536'
                 and (data.get('v3_canvas_route') or {}).get('mode') == 'primary')
        if ((data['endpoint'], data['workspace']) != (self.settings.base_url, self.settings.workspace)
                or (not exact and data['profile'] != self.settings.profile)):
            raise PrimaryError('bridge_scope_changed')

    async def _ack_saved(self, key, data):
        self._check_scope(data)
        await self.client.accept_registered_receipt(data['receipt_id'], client_receipt_id='ack_'+key,
            native_registration_ref=data['registration_ref'])
        self._save_key(key, data, state='acked')

    async def acknowledge(self, request, registration_ref):
        if not isinstance(registration_ref, str) or not registration_ref.strip():
            raise PrimaryError('native_confirmation_required')
        # Durable native registration is the authority. Save its immutable ACK
        # intent before sending, so a terminal product need not be polled again.
        self._read(request)  # Validate the frozen request digest.
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM units WHERE key=?', (self._key(request),)).fetchone()
            if not row: raise PrimaryError('artifact_not_registered')
            data=json.loads(row['data'])
            if data.get('registration_ref') not in {None, registration_ref}:
                raise PrimaryError('native_registration_mismatch')
            if data.get('cancel_requested'): raise PrimaryError('bridge_cancel_requested')
            if row['state']=='acked': return
            if row['image'] is None: raise PrimaryError('artifact_not_registered')
            self._check_scope(data)
            data['registration_ref']=registration_ref
            db.execute('UPDATE units SET data=? WHERE key=?', (_json(data), self._key(request)))
        await self._ack_saved(self._key(request), data)

    def retire_units(self, requests):
        """Drop duplicate bytes only after the owning product confirms publication.

        All units must be ACKed/API-completed. Keep request identity and receipt
        records permanently; absent bytes never authorize a new execution.
        This is an explicit product lifecycle hook, not an age-based sweep.
        """
        requests = tuple(requests)
        if not requests or not self.path.exists(): return False
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            rows = []
            for request in requests:
                row = db.execute('SELECT * FROM units WHERE key=?', (self._key(request),)).fetchone()
                if row is None: return False
                data = json.loads(row['data'])
                if request.product == 'v2':
                    if data.get('product') != 'v2' or data.get('unit_id') != request.unit_id:
                        raise PrimaryError('request_semantics_changed')
                    if data.get('identity_version') == 'v2_plain_v1' and row['digest'] != request.digest:
                        raise PrimaryError('request_semantics_changed')
                elif row['digest'] != request.digest:
                    raise PrimaryError('request_semantics_changed')
                if row['state'] not in {'acked', 'api_completed'}: return False
                if row['state'] == 'acked' and not data.get('registration_ref'): return False
                rows.append((self._key(request), data))
            for key, data in rows:
                data['cache_retired'] = True
                # No replay needs the raw prompt or reference bindings after the
                # remote receipt is ACKed.
                data.pop('payload', None)
                db.execute('UPDATE units SET data=?, image=NULL WHERE key=?', (_json(data), key))
        return True

    def request_retirement(self, requests):
        """Record product-confirmed native completion without losing pending ACK bytes.

        The caller must verify all native outputs before invoking this hook.
        Existing ACK reconciliation can retire the duplicate BLOB atomically,
        but an intent never counts as ACK confirmation or authorizes new work.
        """
        requests = tuple(requests)
        if not requests or not self.path.exists(): return False
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            rows = []
            for request in requests:
                row = db.execute('SELECT * FROM units WHERE key=?', (self._key(request),)).fetchone()
                if row is None: return False
                data = json.loads(row['data'])
                if request.product == 'v2':
                    if data.get('product') != 'v2' or data.get('unit_id') != request.unit_id:
                        raise PrimaryError('request_semantics_changed')
                    if data.get('identity_version') == 'v2_plain_v1' and row['digest'] != request.digest:
                        raise PrimaryError('request_semantics_changed')
                elif row['digest'] != request.digest:
                    raise PrimaryError('request_semantics_changed')
                if row['state'] not in {'artifacts_ready', 'acked', 'api_completed'}: return False
                if data.get('cancel_requested'): return False
                if row['state'] == 'artifacts_ready' and row['image'] is None: return False
                if row['state'] == 'acked' and not data.get('registration_ref'): return False
                rows.append((self._key(request), row['state'], data))
            for key, state, data in rows:
                data['cache_retirement_requested'] = True
                if state in {'acked', 'api_completed'}:
                    data['cache_retired'] = True
                    data.pop('payload', None)
                    db.execute('UPDATE units SET data=?,image=NULL WHERE key=?', (_json(data), key))
                else:
                    db.execute('UPDATE units SET data=? WHERE key=?', (_json(data), key))
        return True

    async def reconcile_pending(self, limit=32):
        """Retry durable ACK/cancel intents only; never create, render or import."""
        counts=dict(checked=0, acked=0, canceled=0, pending=0, errors=0)
        if not self.path.exists(): return counts
        limit=max(0, min(int(limit), 256))
        with self._db() as db:
            rows=db.execute('SELECT key,data FROM units').fetchall()
        for row in rows:
            data=json.loads(row['data'])
            ack=data.get('registration_ref') and data['state']!='acked'
            cancel=data.get('cancel_requested') and not data.get('cancel_reconciled') and data.get('payload')
            if data.get('route')!='bridge' or not (ack or cancel): continue
            if counts['checked']>=limit: break
            counts['checked']+=1
            try:
                self._check_scope(data)
                if ack:
                    await self._ack_saved(row['key'], data)
                    counts['acked']+=1
                    continue
                task=await self.client.by_origin(data['origin_key'])
                if task.get('origin_key')!=data['origin_key'] or task.get('request')!=data['payload'] or not task.get('remote_task_id'):
                    raise PrimaryError('bridge_task_identity_mismatch')
                if data.get('task_id') and data['task_id']!=task['remote_task_id']:
                    raise PrimaryError('bridge_task_identity_mismatch')
                data.update(task_id=task['remote_task_id'], attempt_id=task.get('attempt_id'), receipt_id=task.get('receipt_id'), state=task.get('state','bridge_submission_unknown'))
                self._save_key(row['key'], data)
                if task.get('state') not in {'canceled','failed','expired','artifacts_ready'}:
                    await self.client.cancel(task['remote_task_id'])
                    # Confirm through the origin binding, including an uncertain
                    # cancel response on the next pass; never infer completion.
                    counts['pending']+=1
                else:
                    data['cancel_reconciled']=True
                    self._save_key(row['key'], data)
                    counts['canceled']+=1
            except BridgeError:
                counts['pending']+=1
            except PrimaryError:
                counts['errors']+=1
        return counts

    async def cancel(self, request):
        # Validate the frozen digest before using the trusted product-key cancellation path.
        if not self._read(request): raise PrimaryError('route_not_resolved')
        return await self.cancel_binding(request.product, request.owner_id, request.unit_id)

    def bindings_for(self, product, owner_id, unit_prefix, *, route=None, active_only=False):
        if not self.path.exists(): return []
        owner_hash=_hash(owner_id.encode())
        with self._db() as db:
            rows=db.execute('SELECT data FROM units').fetchall()
        return sorted(data['unit_id'] for row in rows if (data:=json.loads(row['data'])).get('product')==product and data.get('owner_hash')==owner_hash and data.get('unit_id','').startswith(unit_prefix) and (route is None or data.get('route')==route) and (not active_only or (data.get('state') not in {'acked','api_completed','canceled','failed','expired'} and not data.get('registration_ref') and not data.get('cancel_reconciled'))))

    async def cancel_binding(self, product, owner_id, unit_id):
        """Cancel only a pre-existing product-owned binding; never submit or import."""
        identity_request = PrimaryRequest(product, owner_id, unit_id, '', {})
        key = self._key(identity_request)
        if not self.path.exists(): raise PrimaryError('route_not_resolved')
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM units WHERE key=?',(key,)).fetchone()
            if row is None and product == 'v2':
                row = db.execute(
                    "SELECT * FROM units WHERE json_extract(data,'$.product')=? "
                    "AND json_extract(data,'$.unit_id')=? LIMIT 1",
                    (product, unit_id),
                ).fetchone()
            if not row: raise PrimaryError('route_not_resolved')
            key = row['key']
            self._resolved_keys[self._identity(identity_request)] = key
            data=json.loads(row['data'])
            if data['state']=='acked' or data.get('registration_ref'): return self._result(row)
            data['cancel_requested']=True
            # Explicit product cancellation supersedes any in-flight handoff.
            # Do not let a lost proof prevent ordinary cancel reconciliation.
            data.pop("withdrawal_request", None)
            if data['state'] in {'preflight','api_ready'}: data['state']='canceled'
            db.execute('UPDATE units SET state=?,data=? WHERE key=?',(data['state'],_json(data),key))
        if data['route']=='bridge' and data.get('payload'):
            self._check_scope(data)
            try:
                task=await self.client.by_origin(data['origin_key'])
                if task.get('origin_key')!=data['origin_key'] or task.get('request')!=data['payload']:
                    raise PrimaryError('bridge_task_identity_mismatch')
                if task.get('remote_task_id'):
                    await self.client.cancel(task['remote_task_id'])
            except BridgeError:
                pass
        with self._db() as db:
            row=db.execute('SELECT * FROM units WHERE key=?',(key,)).fetchone()
        return self._result(row)

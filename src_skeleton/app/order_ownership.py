"""Strict, passive account evidence for the developer kit. Never grant history access here."""
import base64
import re
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from app.image_identity import belongs_to_session

OrderID = Annotated[str, Query(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")]
OrderProof = Literal["key", "history"]
OrderKey = Annotated[str | None, Header(alias="X-Alchemy-Order-Key",
    description="Original operation UUID v4. V1 only: unpadded base64url of exact UTF-8 image key.")]


def unavailable():
    return HTTPException(404, detail={"code": "order_not_verified"})


def principal(request: Request, product: str, proof: OrderProof, key: str | None):
    owner = getattr(request.state, "alchemy_api_user_id", None)
    if type(owner) is not int or owner <= 0 or not getattr(request.state, "alchemy_api_key_id", None):
        raise HTTPException(401, detail={"code": "order_api_key_required"})
    if product not in request.state.alchemy_api_key_surfaces:
        raise HTTPException(403, detail={"code": "api_key_route_not_allowed"})
    allowed = {"task_id", "proof"}
    if product in ("v1", "v3"):
        allowed.add("parent_id")
    if product == "v3":
        allowed.add("operation_id")
    if (any(k not in allowed or len(request.query_params.getlist(k)) != 1 for k in request.query_params)
            or len(request.headers.getlist("X-Alchemy-Order-Key")) != int(proof == "key")):
        raise unavailable()
    if proof == "history":
        return owner, None
    if not key or len(key) > 4096:
        raise unavailable()
    try:
        if product == "v1":
            raw = base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))
            if not raw or base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=") != key:
                raise unavailable()
            return owner, raw.decode("utf-8")
        parsed = UUID(key)
        if parsed.version == 4 and str(parsed) == key.lower():
            return owner, str(parsed)
    except ValueError:
        pass
    raise unavailable()


def verified(product, proof, task_id, **ids):
    return JSONResponse(dict(verified=True, product=product, proof=proof, task_id=task_id, **ids),
                        headers={"Cache-Control": "private, no-store", "Vary": "Authorization"})


def _image(repo, owner, sid, jid, product):
    session = repo.get_session(sid)
    if not session or session.id != sid or session.veyra_user_id != owner:
        return None
    job = repo.get_job(jid)
    if not job or job.id != jid or not belongs_to_session(job, session, owner, product):
        return None
    return job


def v1_receipt(repo, owner, session, key):
    if not key or not session or session.veyra_user_id != owner:
        return None
    job = repo.jobs.unique_session_job(session.id, key)
    if job and job.idempotency_key == key and belongs_to_session(job, session, owner, "v1"):
        return job
    return None


def verify_v1(repo, owner, sid, jid, key):
    if key is None:
        job = _image(repo, owner, sid, jid, "v1")
        return bool(job and job.idempotency_key is None)
    session = repo.get_session(sid)
    job = v1_receipt(repo, owner, session, key) if session and session.id == sid else None
    return bool(job and job.id == jid)


def verify_lab(repo, store, owner, sid, key):
    from app.services.alchemy_lab import _exploration_id, _lab_submission_session_id

    sid = _exploration_id(sid)
    if not sid or not sid.startswith("lab_"):
        return None
    if key:
        if sid != _lab_submission_session_id(owner, key):
            return None
    elif re.fullmatch(r"lab_[a-f0-9]{32}", sid):
        # A keyed session must never be downgraded to the pre-key history path.
        return None
    session = store.get(sid)
    if not session or session.id != sid or session.veyra_user_id != owner:
        return None
    for variant in session.variants:
        if variant.session_id != sid:
            return None
        asset = variant.asset or {}
        child = (variant.provider_metadata or {}).get("job_id")
        jid = asset.get("job_id") or child
        if not asset and not jid:
            continue
        if not jid or (child and child != jid):
            return None
        job = _image(repo, owner, "ses_" + sid, jid, "lab")
        if not job or (asset and asset.get("output_id") not in {o.id for o in job.outputs}):
            return None
        if job.idempotency_key:
            variant_id = getattr(variant, "id", None)
            prefix = f"lab:{sid}:" + (f"{variant_id}:" if variant_id else "")
            if not job.idempotency_key.startswith(prefix):
                return None
    return sid

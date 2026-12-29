"""Product identity of records in the shared V1 and Lab repository."""

LAB_PROJECT_ID = "alchemy_lab_rare_style_explorer"
LAB_SOURCE_PREFIX = "alchemy_lab"
V2_BRIDGE_PROJECT_ID = "alchemy_v2_bridge"
V2_IDEMPOTENCY_PREFIX = "v2:"


def is_lab_history_record(record: dict) -> bool:
    source = str(record.get("source_app") or "")
    return (source == LAB_PROJECT_ID or source.startswith(("alchemy_lab_", "alchemy_lab:"))
            or str(record.get("session_id") or "").startswith("ses_lab_")
            or str(record.get("idempotency_key") or "").startswith("lab:")
            or bool(record.get("alchemy_lab")))


def is_bridge_record(record: dict) -> bool:
    return (record.get("source_app") == V2_BRIDGE_PROJECT_ID
            or str(record.get("idempotency_key") or "").startswith(V2_IDEMPOTENCY_PREFIX))


def session_product(session_id, project_id) -> str:
    if project_id == V2_BRIDGE_PROJECT_ID:
        return "bridge"
    if project_id == LAB_PROJECT_ID or (session_id or "").startswith("ses_lab_"):
        return "lab"
    return "v1"


def image_product(job, project_id) -> str:
    product = session_product(job.session_id, project_id)
    key = job.idempotency_key or ""
    if product == "bridge" or key.startswith(V2_IDEMPOTENCY_PREFIX):
        return "bridge"
    if (product == "lab" or key.startswith("lab:") or (job.raw_response_summary or {}).get("alchemy_lab")
            or any((o.metadata or {}).get("alchemy_lab") for o in job.outputs)):
        return "lab"
    return "v1"


def belongs_to_session(job, session, owner: int, product: str) -> bool:
    if (session is None or session.id != job.session_id or type(owner) is not int or owner <= 0
            or session.veyra_user_id != owner or job.job_type != "image"
            or image_product(job, session.project_id) != product):
        return False
    for output in job.outputs:
        metadata = output.metadata or {}
        if output.job_id != job.id or is_bridge_record(metadata):
            return False
        lab = metadata.get("alchemy_lab")
        if product == "v1" and is_lab_history_record(metadata):
            return False
        for evidence in (metadata, lab if isinstance(lab, dict) else {}):
            value = evidence.get("veyra_user_id")
            if value is not None and (type(value) is not int or value != owner):
                return False
    return True

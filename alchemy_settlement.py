"""Public task-state contract shared by the gateway and the standalone MCP."""
import re

PAUSED = "billing_finalization_paused"


def _valid(value):
    return isinstance(value, str) and re.fullmatch(r"(?!alk_|awb_)[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}", value)


def _obj(value):
    return value if isinstance(value, dict) else {}


def _held(row):
    return _obj(_obj(row.get("error")).get("detail")).get("state") == PAUSED


def settlement_notice(product, data):
    """None means no pause. An empty mapping pauses without offering an unverified action."""
    task = _obj(data.get("session")) or data
    status = task.get("status")
    if product == "v1" and status == "generating" and _held(task):
        target = parent = task.get("id")
        read = f"/v1/image/jobs/{parent}"
        resume = read + "/resume"
    elif product == "v2":
        run = isinstance(task.get("generation_jobs"), list)
        jobs = task["generation_jobs"] if run else [task]
        paused = [j for j in jobs if _obj(j).get("status") == "failed" and _held(j)]
        if not paused:
            return None
        if len(paused) != 1:
            return {}
        target = paused[0].get("job_id")
        parent = task.get("run_id") if run else target
        if run and paused[0].get("run_id") not in (None, parent):
            return {}
        job = f"/api/v2/image/jobs/{target}"
        read = f"/api/v2/creative/runs/{parent}?view=compact" if run else job
        resume = job + "/resume?settlement_only=true"
    elif product == "lab" and status == "running":
        variants = task.get("variants")
        if not isinstance(variants, list):
            return None
        child = next((_obj(v) for v in variants
                      if _obj(v).get("status") not in {"succeeded", "failed"}), {})
        if child.get("status") != "running" or not _held(child):
            return None
        parent = task.get("id")
        if _obj(data.get("board")).get("session_id") not in (None, parent):
            return {}
        target = _obj(child.get("provider_metadata")).get("job_id")
        read = f"/api/lab/rare-style-explorer/sessions/{parent}"
        resume = read + f"/resume?job_id={target}"
    elif product == "v3":
        bill = _obj(_obj(task.get("metadata")).get("image_billing"))
        if bill.get("status") != "pending" or bill.get("resume_required") is not True:
            return None
        parent = target = task.get("job_id")
        job = f"/api/v3/creative-agent/jobs/{parent}"
        read, resume = job + "?read_only=true", job + "/resume"
    else:
        return None
    if not _valid(parent) or not _valid(target):
        return {}
    return {"state": PAUSED, "product": product, "task_id": parent, "target_id": target,
            "requires_confirmation": True, "automatic_retry": False, "method": "POST",
            "resume_path": resume, "status_path": read}


def with_settlement(product, payload, result, *, workbench=False):
    notice = settlement_notice(product, payload)
    if notice is not None or _obj(payload.get("diagnostic")).get("code") == PAUSED:
        if notice:
            result["settlement"] = notice
        else:
            result.pop("settlement", None)
        result["polling_paused"] = True
        result["follow_up"] = ("Images saved. Stop polling. Check the original settlement and obtain explicit user "
                               "confirmation before payment. Never resubmit generation. Reopen the same task afterwards.")
        if workbench:
            result["terminal"] = False
    return result

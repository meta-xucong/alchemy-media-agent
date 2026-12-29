"""Additive public diagnostics. No request body reads, task writes or provider calls."""
from __future__ import annotations

import json
import logging
import re
from time import monotonic
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from alchemy_settlement import settlement_notice
from app.developer_contract import surface_for_path
from app.developer_messages import translate, wants_english
from app.integrations.render_bridge.attention import MESSAGES as BRIDGE_MESSAGES
from render_bridge_primary.canvas import CANVAS_ERRORS, terminal_canvas_error

log = logging.getLogger(__name__)
_SURFACES = {"/api/v2/": "v2", "/v1/": "v1", "/api/v3/": "v3", "/api/lab/": "lab", "/api/access/": "access"}
_WRITE_HINT = "先查原任务或历史记录。未确认提交结果前不要换键重发或另建任务。"
_UUID_HINT = "新任务用 crypto.randomUUID() 生成一次 UUID v4。重试同一任务须复用原键和原请求体。"
ATTENTION = {
    **BRIDGE_MESSAGES,
    "codex_image_tool_arguments_rejected": "Codex 图片工具拒绝了不支持的参数，生图请求未发送。",
    "api_not_submitted": "生图请求未发往 API，请检查生图服务配置。",
    "api_execution_unknown": "上游可能已收到生图请求，执行结果未确认。请核对原任务，避免重复出图或扣费。",
}
# Only service-owned descriptions are public. Provider prose, exception strings
# and validation inputs must never be copied into a downstream error view.
_CODES = {
    "order_not_verified": "无法核实原订单归属。请保留原单，核对原任务和提交回执，不要重新提交生图。",
    "order_api_key_required": "请在服务端使用有对应产品权限的 API 密钥核验订单。",
    "invalid_authorization": "鉴权头格式不正确。请只发送一个 Authorization: Bearer <API_KEY>。",
    "api_key_invalid": "API 密钥无效、已失效或已停用，请在密钥管理页核对。",
    "api_key_required": "请使用账户的 Alchemy API 密钥查询余额。",
    "balance_unavailable": "钱包未返回有效余额，请稍后重新查询。请勿将查询失败当作余额为零。",
    "api_key_route_not_allowed": "该密钥不能调用此操作，请核对产品授权、请求方法和路径。",
    "account_inactive": "密钥所属账户当前不可用。",
    "account_verification_unavailable": "暂时无法核实账户状态。",
    "key_service_unavailable": "密钥服务暂时不可用。",
    "account_login_not_configured": "服务器未启用账户鉴权。",
    "access_bridge_not_configured": "V2 身份转发服务尚未配置。",
    "access_bridge_invalid": "V2 服务未能确认转发身份。",
    "workbench_access_invalid": "工作台凭据已失效，请重新打开工作台。",
    "workbench_catalog_route_not_allowed": "工作台临时凭据仅能读取已授权的目录。",
    "workbench_scope_required": "密钥未授权此工作台。",
    "workbench_api_key_required": "请使用工作台支持的 API 密钥。",
    "invalid_submission_id": "Idempotency-Key 必须是单个标准 UUID v4。",
    "reserved_project_id": "V1 的 project_id 不能使用 Lab 或旧版桥接项目的保留名称。",
    "reserved_idempotency_prefix": "V1 的 idempotency_key 不能使用 lab: 或 v2: 保留前缀。旧订单请先核对原产品，不要换键重提。",
    "idempotency_conflict": "该幂等键已用于不同的请求，请核对首次保存的请求体。",
    "image_submission_conflict": "图片任务编号已绑定不同的请求。",
    "image_submission_not_found": "该会话暂未查到原图任务。请核对 session_id 和原请求体中的 idempotency_key。",
    "exploration_session_not_found": "当前账户暂未查到对应的 Lab 会话。",
    "exploration_submission_not_found": "当前账户暂未查到该 Lab 提交，请核对原账户和提交编号。",
    "lab_submission_conflict": "该 Lab 提交编号已绑定其他请求。",
    "provider_not_configured": "当前生图服务尚未配置，请联系管理员并提供任务编号。",
    "lab_reference_count_exceeded": "参考图片数量超过了 Lab 支持的上限。",
    "lab_reference_not_ready": "请先完成 Lab 参考图上传和确认，状态应为 ready。",
    "lab_reference_forbidden": "Lab 参考图不属于当前账户。",
    "lab_reference_content_missing": "Lab 参考图文件缺失，请检查上传状态。",
    "lab_reference_not_found": "当前账户找不到该 Lab 参考图。",
    "asset_consent_required": "请核对参考图用途以及上传时确认的使用授权。",
    "lab_asset_not_found": "当前账户查不到该 Lab 素材。",
    "lab_asset_content_not_found": "未找到 Lab 上传文件，请检查上传内容和完成确认。",
    "lab_asset_forbidden": "当前账户无权使用该 Lab 素材。",
    "invalid_lab_asset": "Lab 素材不可用，请核对上传格式和完整性。",
    "lab_output_not_found": "当前账户找不到该 Lab 交付文件。",
    "asset_count_exceeded": "上传素材数量超过此产品的上限。",
    "intent_preflight_failed": "生成前检查未通过，请核对提示词和必需的参考图。",
    "veyra_billing_error": "结算服务未能确认原任务，请核对原账单。",
    "task_waiting": "任务等待人工确认，请查看原任务的操作提示。",
    "workbench_submission_conflict": "该提交编号已绑定另一份请求。",
    "workbench_project_planning_in_progress": "项目仍在规划，请查询原操作的进度。",
    "submission_not_found": "当前账户暂未查到该提交回执。核对原密钥所属账户和提交编号。",
    "run_not_found": "当前账户查不到该 V2 任务，请核对原 run_id。",
    "job_not_found": "当前账户查不到该任务，请核对原任务编号。",
    "v3_resource_not_found": "当前账户查不到该 V3 资源，请核对项目、操作和任务编号。",
    "ambiguous_run_view": "查询中重复指定了 view，请只传一次 compact 或 full。",
    "planning_request_invalid": "V3 规划请求参数有误，请核对所选模板和上传素材。",
    "source_image_required": "请上传原图或选择项目中的原图后再试。如需从零创作，请在需求里说明。尚未发送生图请求。",
    "planning_unavailable": "V3 规划暂时不可用，请核对原操作状态。",
    "session_not_found": "当前账户查不到对应会话，请核对原 session_id。",
    "invalid_v3_request": "V3 请求与项目或模板的参数要求不符。",
    "v3_upload_role_invalid": "V3 不支持此素材角色。请省略 role 让系统自动识别，或使用上传接口列出的角色。",
    "template_case_unavailable": "模板不可用，请重新读取模板列表并核对 template_case_id。",
    "template_requires_creative_run": "请用 POST /api/v2/creative/runs/async 提交 template_case_id。",
    "asset_not_ready": "素材还没有上传完成，请完成文件上传和确认并检查状态为 ready。",
    "invalid_exploration_request": "Lab 参数不符合要求，请核对风格、数量和参考图。",
    "asset_not_found": "找不到该素材，请核对上传账号、产品和素材编号。",
    "asset_content_not_found": "未找到素材文件，请检查上传内容和完成确认。",
    "invalid_asset_content": "素材内容无效，请核对图片格式、大小和完整性。",
    "veyra_asset_forbidden": "当前账户无权使用该素材。",
    "veyra_output_forbidden": "当前账户无权读取该结果。",
    "output_not_found": "当前账户无法取得该原图，请先从原任务核实交付状态。",
    "history_output_not_favorite": "请先收藏该历史图片，再作为续作素材。",
    "generation_capacity": "生成并发已满，请等待可用容量。",
    "task_queue_full": "生图队列已满，请按 Retry-After 等待。",
    "local_database_busy": "任务存储暂时繁忙。",
    "storage_busy": "文件存储暂时繁忙。",
    "v2_proxy_timeout": "网关等待 V2 响应超时，任务可能仍在运行。",
    "v2_proxy_unavailable": "网关未能连接 V2 服务。",
    "v2_download_redirect": "V2 原图直出异常，网关已阻止跳转。请保留原任务，稍后只重试下载。",
    "original_image_invalid": "原图不完整或无法解码。请保留任务编号，只重试原图下载。若仍失败，请提供请求编号联系支持。",
    "v2_invalid_response": "网关没有收到完整的 V2 JSON 对象。",
    "provider_timeout": "等待生图服务响应超时，原任务可能已有结果。",
    "bridge_wait": "原任务仍在等待生图节点确认。",
    "bridge_terminal": "执行节点报告任务结束，请核对已有结果和结算状态。",
    "bridge_canvas_mismatch": "返回图片的画幅与要求不符，该图未交付，系统未自动重试。",
    "bridge_canvas_conversion_failed": "返回图片无法按指定像素尺寸交付。",
    "primary_output_count_mismatch": "上游交付数量与请求不一致，需核对原任务。",
    "billing_finalization_paused": "原任务的结算已暂停，可能已有图片。请核对余额和结算状态。",
    "settlement_not_paused": "该任务不处于可人工恢复结算的状态。",
    "lab_settlement_target_required": "请重新核对原会话中暂停结算的图片。确认后只传一次该图片的 job_id，不能沿用上一张的确认。",
    "delivery_identity_mismatch": "交付清单与原任务或图片编号不一致，已停止下载。请保留原回执。",
    "delivery_pending": "原任务仍在结算或交付中，请稍后只查原任务。",
    "veyra_insufficient_balance": "账户余额不足。请核对余额和原任务结算情况。",
    "insufficient_balance": "账户余额不足。请核对余额和原任务结算情况。",
    "task_failed": "任务未完成，请凭原任务编号核对失败阶段和已有交付。",
    "v2_edit_source_required": "系统将本次请求识别为原图编辑。请用 edit_source_asset_id 指定要修改的原图。尚未发起生图。",
    "v2_edit_source_unavailable": "edit_source_asset_id 指定的原图不在本次可用素材中，或上传尚未完成。尚未发起生图。",
    "v2_reference_unavailable": "有参考图不可用。请检查素材是否属于当前账户且已上传完成。尚未发起生图。",
    "v2_reference_not_bound": "规划时未能保留必需的参考图。尚未发起生图，请保留原任务编号并联系支持。",
    "task_partial": "任务仅部分完成，请保留已有结果并核对未完成项。",
    "task_cancelled": "原任务已取消，请核对已有交付。",
    "task_blocked": "任务被阻止，请检查素材和请求要求。",
    **{"bridge_" + key: value for key, value in ATTENTION.items()},
}
_HTTP = {
    400: ("bad_request", "无法处理请求，请检查请求格式。"),
    401: ("authentication_required", "请使用有效的 Bearer 密钥。"),
    402: ("payment_required", "请核对账户余额和计费状态。"),
    403: ("permission_denied", "账户或密钥缺少此操作的权限。"),
    404: ("not_found", "资源不存在或当前账户不可见。"),
    405: ("method_not_allowed", "接口不支持此 HTTP 方法。"),
    408: ("request_timeout", "请求超时。"),
    409: ("state_conflict", "操作与现有任务状态冲突。"),
    413: ("request_too_large", "请求体过大，请检查上传大小，不要在生图请求中内嵌原图。"),
    415: ("unsupported_media_type", "请检查 Content-Type 与上传内容是否一致。"),
    422: ("request_validation_error", "请求字段校验失败。"),
    429: ("rate_limited", "请求过于频繁或并发已满。"),
    500: ("internal_error", "服务处理请求时发生异常。"),
    502: ("bad_gateway", "网关未能取得有效的上游响应。"),
    503: ("service_unavailable", "服务暂不可用。"),
    504: ("gateway_timeout", "网关等待上游超时。"),
}
_FIELD_RULES = {
    "v1_count_location": "请在请求体顶层使用 count 指定张数",
    "message_count_location": "发送生图消息时请在 preferences.count 指定张数",
    "lab_count_location": "请用 target_count 指定总张数，images_per_style 指定每种风格的张数",
    "v2_image_count": "生图数量应为 1 至 8 的整数",
    "positive_count": "生图数量必须是正整数",
    "misplaced_output": "请将参数放在 output 里，底层任务用 prompt_plan.provider_parameters，画幅字段为 aspect_ratio",
    "invalid_canvas": "请使用有效的画幅或像素尺寸",
    "canvas_conflict": "像素尺寸和画幅不一致，请只指定一项或使两者一致",
    "v3_option_location": "请使用 metadata.requested_image_count 和 metadata.requested_image_size",
    "v3_option_conflict": "规划和生图参数必须一致，请核对 metadata、auto_generate.metadata 和 image_options.size",
    **{name: _CODES[name] for name in ("asset_not_ready", "asset_not_found", "veyra_asset_forbidden",
                                        "lab_asset_forbidden", "lab_asset_not_found", "template_requires_creative_run",
                                        "lab_reference_not_found", "lab_reference_not_ready", "lab_reference_forbidden",
                                        "lab_reference_content_missing", "asset_consent_required")},
    "missing": "缺少必填字段", "extra_forbidden": "不支持此字段",
    "json_invalid": "JSON 语法有误，请检查标点和引号", "literal_error": "不在允许的选项内",
    "enum": "不在允许的选项内", "string_type": "应为字符串", "int_type": "应为整数",
    "int_parsing": "无法解析为整数", "list_type": "应为数组", "dict_type": "应为对象",
    "uuid_parsing": "UUID 格式不正确", "uuid_version": "UUID 版本不匹配",
    "bool_parsing": "应为布尔值", "string_pattern_mismatch": "字符格式不符",
    "model_attributes_type": "应为对象", "value_error": "字段值或参数组合不符合约束",
}
_LIMITS = {
    "string_too_long": ("max_length", "最多字符数"), "string_too_short": ("min_length", "最少字符数"),
    "too_long": ("max_length", "最多项数"), "too_short": ("min_length", "最少项数"),
    "greater_than": ("gt", "须大于"), "greater_than_equal": ("ge", "最小值"),
    "less_than": ("lt", "须小于"), "less_than_equal": ("le", "最大值"),
}


def _obj(value):
    return value if isinstance(value, dict) else {}


def _rows(value):
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _fields(detail):
    result = []
    for item in _rows(detail)[:24]:
        kind = str(item.get("type", ""))
        loc = item.get("loc")
        path = ""
        safe_loc = []
        for part in (loc[:12] if isinstance(loc, list) else []):
            if isinstance(part, int):
                safe_loc.append(part)
                path += f"[{part}]"
            elif re.fullmatch(r"(?i)(?!alk_|awb_|awt_|sk-|bearer|token)[a-z_][a-z0-9_-]{0,47}", str(part)):
                safe_loc.append(part)
                path += ("." if path else "") + str(part)
        reason = _FIELD_RULES.get(kind, "字段值或格式不符合要求")
        field = {"loc": safe_loc, "path": path or "body"}
        if kind in _LIMITS:
            key, reason = _LIMITS[kind]
            limit = _obj(item.get("ctx")).get(key)
            # Only the public constraint for this exact validation type. Do not
            # forward arbitrary ctx, inputs or non-JSON / unsafe numeric values.
            if type(limit) in (float, int) and abs(limit) <= 2**53 - 1:
                field["limit"] = limit
                reason += f" {limit}"
        if kind not in _FIELD_RULES and kind not in _LIMITS:
            kind = "invalid"
        result.append({**field, "type": kind, "reason": reason})
    return result


_V2_BINDING_FIELDS = {
    "v2_edit_source_required": "edit_source_asset_id",
    "v2_edit_source_unavailable": "edit_source_asset_id",
    "v2_reference_unavailable": "assets",
}
_V2_BINDING_CODES = {*_V2_BINDING_FIELDS, "v2_reference_not_bound"}
_LEGACY_EDIT_ACTION = "请上传并选定要修改的原图，或选用一张历史图片。若要生成新图，请写明新图需求。"


def _action(status, code, read):
    if code in CANVAS_ERRORS:
        return "check_original", "请保留原任务编号，核对输出尺寸和参考图构图。不要自动重新提交生图。"
    if code == "source_image_required":
        return "fix_request", "请先补充原图或明确从零创作，不要自动重提原请求。"
    if code in _V2_BINDING_FIELDS:
        if _V2_BINDING_FIELDS[code] == "assets":
            return "fix_request", "检查 assets 中每张图的 asset_id 和上传状态，使用当前账户已就绪的 V2 素材。"
        return "fix_request", (
            "编辑时将原图加入 assets，用其已就绪的 asset_id 填写 edit_source_asset_id。"
            "若仅参考多图生成新图，请说明合成需求，省略该字段和 revision 模式。"
        )
    if code in {"billing_finalization_paused", "lab_settlement_target_required"}:
        return "check_settlement", "只处理原任务结算，不要重新生图。"
    if status < 300 or status == 409 or code in {"submission_not_found", "image_submission_not_found", "exploration_submission_not_found", "order_not_verified"}:
        return "check_original", _WRITE_HINT
    if code in ("lab_asset_forbidden", "lab_reference_forbidden", "veyra_asset_forbidden", "veyra_output_forbidden"):
        return "check_access", "请使用该产品原上传账户授权的素材或结果，不要尝试切换到其他账户的资源。"
    if status in (401, 403):
        return "check_access", "核对密钥是否有效、产品授权和请求路径，仅在自己的服务端配置密钥。"
    if status == 402:
        return "check_account", "先核对原任务和余额，再处理结算。"
    if status == 404:
        return "check_resource", "请核对产品、账户和原资源编号，不要自动新建任务。"
    if status in (400, 405, 413, 415, 422):
        return "fix_request", _UUID_HINT if code == "invalid_submission_id" else "核对接口文档和请求参数，修正后再操作。"
    if read:
        return "retry_read", "等待后只重试原查询，保留原任务编号。"
    return "check_original", _WRITE_HINT


def _code(error):
    raw = error.get("error_code") or error.get("code")
    attention = _obj(error.get("detail")).get("attention_code")
    if raw == "bridge_terminal" and isinstance(attention, str) and attention in ATTENTION:
        return "bridge_" + attention
    # A child error cannot assert that the parent stopped before dispatch.
    return (raw if isinstance(raw, str) and raw in _CODES
            and raw not in _V2_BINDING_CODES and raw != "source_image_required" else None)


def _http_error(data, status):
    detail = data.get("detail", data.get("error", data))
    code = _code(_obj(detail))
    if isinstance(detail, str) and detail.startswith("Idempotency-Key must be a UUIDv4"):
        code = "invalid_submission_id"
    if status == 409 and isinstance(detail, str) and "Idempotency-Key" in detail:
        code = "idempotency_conflict"
    if status == 422 and any(v.get("type") == "template_requires_creative_run" for v in _rows(detail)):
        code = "template_requires_creative_run"
    default, message = _HTTP.get(status, ("request_failed", "请求失败，请凭请求编号核对。"))
    message = _CODES.get(code, message)
    code = code or default
    fields = _fields(detail if isinstance(detail, list) else _obj(detail).get("fields"))
    if code == "invalid_submission_id":
        fields = [{"path": "header.Idempotency-Key", "type": "uuid4", "reason": _UUID_HINT}]
    elif code == "v3_upload_role_invalid":
        fields = [{"path": "body.role", "type": code, "reason": message}]
    if isinstance(detail, list):
        legacy = [{"type": f["type"], "loc": f["loc"], "msg": f["reason"]} for f in fields]
    elif isinstance(detail, str):
        legacy = message + (_UUID_HINT if code == "invalid_submission_id" else "")
    else:
        legacy = {"error_code" if "error_code" in _obj(detail) else "code": code,
                  "message": message + (_UUID_HINT if code == "invalid_submission_id" else "")}
        for k in ("retryable", "retry_after_seconds"):
            if type(_obj(detail).get(k)) in (bool, int):
                legacy[k] = detail[k]
    return {"detail": legacy}, code, message, fields


_TASK_ROUTES = re.compile(
    r"/(?:creative/(?:runs|submissions)|image/jobs|rare-style-explorer/(?:sessions|submissions)|"
    r"creative-agent/(?:jobs|projects/[^/]+/(?:jobs|planning-operations)))(?:/[^/]+)?/?$"
)
_FAILED = {
    "failed": "task_failed", "error": "task_failed", "rejected": "task_blocked", "blocked": "task_blocked",
    "blocked_by_policy": "task_blocked", "waiting_for_user": "task_waiting",
    "pending_confirmation": "task_waiting",
    "provider_not_configured": "provider_not_configured",
    "partial": "task_partial", "partial_success": "task_partial", "partially_failed": "task_partial",
    "cancelled": "task_cancelled", "canceled": "task_cancelled",
}


def _task_issue(data, product=None):
    """Only task states are authoritative. Review flags on an output do not fail its job."""
    task = _obj(data.get("session")) or data
    metadata = _obj(task.get("metadata"))
    op = _obj(metadata.get("current_operation"))
    rows = [task, *_rows(task.get("generation_jobs")), *_rows(task.get("variants"))]
    lab = task is not data
    failed = []
    if lab:
        # The session owns lifecycle. A card is a copy for display, not a vote
        # on whether remaining variants should stop.
        board = _obj(data.get("board"))
        rows.append(board)
        rows.extend(card for group in _rows(board.get("groups")) for card in _rows(group.get("cards")))
        failed = [v for v in _rows(task.get("variants")) if v.get("status") == "failed"]
        if failed:
            data["item_errors"] = [
                {"variant_id": v.get("id"), "code": _code(_obj(v.get("error"))) or "task_failed"} for v in failed
            ]
    if op.get("terminal"):
        rows.append(op)
    if product is None:
        product = "lab" if lab else "v3" if "image_billing" in metadata else "v2" if "generation_jobs" in task else "v1"
    notice = settlement_notice(product, data)
    paused = notice is not None
    if paused:
        data.pop("settlement", None)
        if notice:
            data["settlement"] = notice
    issue = None
    errors = []
    for row in rows:
        state = str(row.get("status") or row.get("state") or "")
        err = _obj(row.get("error"))
        failure = row.get("failure_code")
        if (product == "v3" and (row is task or row is op) and row.get("terminal") is True
                and state == "planning_failed" and failure == "source_image_required"):
            issue = failure
        elif row.get("terminal") and failure in ("planning_request_invalid", "planning_unavailable"):
            issue = failure
        elif state in _FAILED and (not lab or row is task):
            issue = issue or _FAILED[state]
        if err:
            errors.append(err)
        errors.extend(_rows(row.get("errors")))
    if product == "v3" and task.get("job_id") and task.get("status") == "blocked":
        lifecycle = _obj(metadata.get("generation_lifecycle_failure"))
        if (lifecycle.get("owner") == "v3_product_api_runtime"
                and lifecycle.get("failure_family") == "capability_activation"
                and lifecycle.get("status") == "blocked"
                and lifecycle.get("failure_code") == "source_image_required"
                and lifecycle.get("provider_request_started") is False):
            issue = "source_image_required"
    item_only = lab and not (issue or paused)
    if not (issue or paused or failed):
        return None
    if paused:
        code = "billing_finalization_paused"
    elif lab:
        code = issue or "task_failed"
    else:
        code = next((_code(err) for err in errors if _code(err)), issue)
    if product == "v2" and task.get("run_id"):
        # Only a failed run with no image jobs can authorize pre-dispatch advice.
        # Old persisted runs have the original exact action instead of a code.
        reason = task.pop("failure_code", None)
        if code == "bridge_terminal" and task.get("status") == "failed":
            # Older snapshots carry the specific reason on the child only.
            child = next((j for j in _rows(task.get("generation_jobs")) if j.get("status") == "failed"), {})
            if child.get("run_id") == task["run_id"] and (state := terminal_canvas_error(_obj(child.get("error")))):
                task["failure_code"] = code = state
        if code == "task_failed" and task.get("generation_jobs") == [] and not errors:
            if reason is None and task.get("next_actions") == [_LEGACY_EDIT_ACTION]:
                reason = "v2_edit_source_required"
            if isinstance(reason, str) and reason in _V2_BINDING_CODES:
                task["failure_code"] = code = reason
    for row in rows:
        progress = _obj(row.get("progress"))
        if "message" in progress and not item_only:
            progress["message"] = _CODES[code]
        if isinstance(row.get("error"), str):
            row["error"] = _CODES[code]
    for err in errors:
        reason = _code(err) or code
        err["message"] = _CODES[reason]
        for name in list(err):
            if name not in {"code", "error_code", "message", "detail", "retryable", "provider"}:
                del err[name]
            elif name in ("code", "error_code", "provider") and not re.fullmatch(r"(?!alk_|awb_)[a-z0-9_]{1,64}", str(err[name])):
                err.pop(name)
        if "detail" in err:
            detail = _obj(err["detail"])
            err["detail"] = {k: v for k, v in detail.items() if (
                (k == "state" and re.fullmatch(r"[a-z0-9_]{1,60}", str(v)))
                or (k == "reason" and (v == "user_balance_insufficient" or str(v) in _CODES))
                or (k == "attention_code" and str(v) in ATTENTION)
                or (k in ("api_http_status", "queue_reconciliation_required") and type(v) in (bool, int))
                or (k == "reconciliation_deadline" and re.fullmatch(r"[0-9T.:Z+-]{1,40}", str(v)))
            )}
    if item_only:
        return None
    if "next_actions" in task:
        task["next_actions"] = [_CODES[code]]
    identifier = task.get("run_id") or task.get("job_id") or task.get("id") or task.get("operation_id")
    return code, identifier


def _phase(status, code, path):
    if code in _V2_BINDING_FIELDS:
        return "validation"
    if code in {"v2_reference_not_bound", "source_image_required"}:
        return "planning"
    if code == "original_image_invalid" or code in CANVAS_ERRORS:
        return "delivery"
    if code in {"billing_finalization_paused", "lab_settlement_target_required", "settlement_not_paused"}:
        return "settlement"
    if status in (401, 403):
        return "authorization"
    if status in (400, 413, 415, 422):
        return "validation"
    if status in (502, 504):
        return "gateway"
    if status == 429:
        return "capacity"
    if "/planning-operations/" in path or code.startswith("planning_"):
        return "planning"
    if status < 300:
        return "generation"
    if "/uploads" in path or "/assets" in path:
        return "upload"
    if "/outputs/" in path:
        return "delivery"
    return "request"


def _project(body, status, headers, scope, product, request_id):
    try:
        data = json.loads(body)
    except (ValueError, UnicodeError, RecursionError):
        data = None
    task_id = None
    if status >= 400:
        data, code, message, fields = _http_error(_obj(data), status)
    elif not isinstance(data, dict):
        if product != "v2":
            return None
        status = 502
        data, code, message, fields = _http_error({"detail": {"code": "v2_invalid_response"}}, status)
    else:
        failure = _task_issue(data, product)
        if not failure:
            if product == "lab" and data.get("item_errors"):
                return JSONResponse(data, status_code=status, headers={
                    "x-request-id": request_id, "cache-control": "private, no-store",
                })
            return None
        code, task_id = failure
        message, fields = _CODES[code], []
        if field := _V2_BINDING_FIELDS.get(code):
            fields = [{"loc": ["body", field], "path": f"body.{field}", "type": code, "reason": message}]
    action, hint = _action(status, code, scope["method"] in ("GET", "HEAD"))
    phase = _phase(status, code, scope["path"])
    diagnostic = {
        "request_id": request_id, "product": product, "http_status": status, "stage": phase,
        "code": code, "message": message, "action": action, "hint": hint, "fields": fields,
    }
    if isinstance(task_id, str) and re.fullmatch(r"(?i)(?!alk_|awb_|awt_|sk-|bearer)[a-z0-9_-]{1,128}", task_id):
        diagnostic["task_id"] = task_id
    if re.fullmatch(r"[0-9]{1,7}", headers.get("retry-after", "")):
        diagnostic["retry_after_seconds"] = int(headers["retry-after"])
    elif type(_obj(data.get("detail")).get("retry_after_seconds")) is int:
        wait = data["detail"]["retry_after_seconds"]
        if 0 <= wait <= 9999999:
            diagnostic["retry_after_seconds"] = wait
    english = wants_english(Headers(raw=scope.get("headers", [])).get("accept-language", ""))
    if english:
        translate(diagnostic)
    if code in _V2_BINDING_CODES or (product == "v2" and code in CANVAS_ERRORS):
        data["next_actions"] = [diagnostic["message"]]
    if product == "v2" and code in CANVAS_ERRORS:
        for job in _rows(data.get("generation_jobs")):
            err = _obj(job.get("error"))
            if job.get("run_id") == data.get("run_id") and terminal_canvas_error(err) == code:
                err["message"] = diagnostic["message"]
    data["diagnostic"] = diagnostic
    log.warning("api request_id=%s product=%s method=%s status=%s stage=%s code=%s",
                request_id, product, scope["method"], status, phase, code)
    # Never propagate an upstream cookie, stale ETag or body length on a rewritten response.
    keep = {k: v for k, v in headers.items() if k.lower() in {
        "x-request-id", "retry-after", "cache-control", "vary", "allow", "www-authenticate"}}
    keep["content-language"] = "en" if english else "zh-CN"
    keep["vary"] = ", ".join(filter(None, (keep.get("vary"), "Accept-Language")))
    return JSONResponse(data, status_code=status, headers=keep)


class DeveloperDiagnostics:
    """Outer ASGI boundary for key clients. Pass through downloads, events, large successes and browser sessions."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Headers(scope=scope)
        auths = request.getlist("authorization")
        product = next((p for prefix, p in _SURFACES.items() if scope["path"].startswith(prefix)), None)
        key = any(re.search(r"(?:^|[ ,\t])(?:alk_|awb_)", value) for value in auths)
        invalid = (len(auths) > 1 or "x-api-key" in request or
                   key and not re.fullmatch(r"(?i:bearer) +(?:alk_live_|alk_v3_|awb_)[^ ,\s]+", auths[0]))
        # A missing or unrecognized credential should get guidance on a 401,
        # without changing successful browser sessions.
        anonymous = product and not key and "cookie" not in request and not invalid
        # A signed-in user can explicitly request safe diagnostics on a passive
        # task lookup. This never grants access or substitutes a key for a session.
        inspect = (product and scope["method"] == "GET" and request.get("x-alchemy-diagnostics") == "1"
                   and (_TASK_ROUTES.search(scope["path"]) or "-submissions/" in scope["path"])
                   and surface_for_path("GET", scope["path"]) == product)
        if not (key or product and invalid or anonymous or inspect):
            return await self.app(scope, receive, send)
        request_id = uuid4().hex
        scope.setdefault("state", {})["developer_request_id"] = request_id
        task_route = bool(_TASK_ROUTES.search(scope["path"]))
        if key and task_route and log.isEnabledFor(logging.INFO):
            # The client can fail to parse an otherwise successful task read.
            # Count bytes handed to ASGI, never infer delivery or charge from it.
            original_send, began, size, result_status = send, monotonic(), 0, 0

            async def measured_send(event):
                nonlocal size, result_status
                await original_send(event)
                if event["type"] == "http.response.start":
                    result_status = event["status"]
                elif event["type"] == "http.response.body":
                    size += len(event.get("body", b""))
                    if not event.get("more_body"):
                        log.info("api request_id=%s product=%s method=%s status=%d bytes=%d elapsed_ms=%d",
                                 request_id, product, scope["method"], result_status, size,
                                 round((monotonic() - began) * 1000))

            send = measured_send
        started = False
        start = None
        body = bytearray()

        async def respond(event):
            nonlocal start, started
            if event["type"] == "http.response.start":
                if anonymous and not inspect and event["status"] != 401:
                    started = True
                    return await send(event)
                h = MutableHeaders(scope=event)
                h["X-Request-ID"] = request_id
                h["Cache-Control"] = "no-store" if product == "access" else "private, no-store"
                if "set-cookie" in h:
                    del h["set-cookie"]
                is_task = task_route and event["status"] in (200, 201, 202)
                if event["status"] >= 400 or is_task:
                    start = event
                    return
                started = True
            if not start:
                return await send(event)
            status = start["status"]
            chunk = event.get("body", b"")
            if status < 400 and len(body) + len(chunk) > 1024 * 1024:
                started = True
                await send(start)
                start = None
                if body:
                    await send({"type": "http.response.body", "body": bytes(body), "more_body": True})
                return await send(event)
            if len(body) <= 1024 * 1024:
                body.extend(chunk[:1024 * 1024 + 1 - len(body)])
            if event.get("more_body"):
                return
            result = _project(body, status, Headers(scope=start), scope, product or "access", request_id)
            started = True
            if result is not None:
                return await result(scope, receive, send)
            await send(start)
            await send({"type": "http.response.body", "body": bytes(body)})

        try:
            if invalid:
                error = JSONResponse({"detail": {"code": "invalid_authorization"}}, 401)
                return await error(scope, receive, respond)
            if key and len(request.getlist("idempotency-key")) > 1:
                error = JSONResponse({"detail": {"code": "invalid_submission_id"}}, 422)
                return await error(scope, receive, respond)
            await self.app(scope, receive, respond)
        except Exception as exc:
            if started or anonymous:
                raise
            log.error("api request_id=%s failure_type=%s", request_id, type(exc).__name__)
            failure = JSONResponse({"detail": {"code": "internal_error"}}, 500)
            body.clear()
            await failure(scope, receive, respond)

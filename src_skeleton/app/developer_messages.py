"""English public diagnostics, keyed only by application-owned identifiers."""
from __future__ import annotations

import re

MESSAGES = {
    "order_not_verified": "Cannot verify this order. Keep the original order and check its task and receipt. Do not resubmit.",
    "order_api_key_required": "Use a server-side API key with access to the order's product.",
    "invalid_authorization": "Send exactly one Authorization header with Bearer followed by your API key.",
    "api_key_invalid": "The API key is invalid, expired or revoked. Check it in Open Platform.",
    "api_key_required": "Use an Alchemy API key to read the account balance.",
    "balance_unavailable": "The wallet did not return a valid balance. Retry the read later. A failed query does not mean the balance is zero.",
    "api_key_route_not_allowed": "This API key cannot perform that operation. Check the product, HTTP method and path.",
    "account_inactive": "The account that owns the key is inactive.",
    "account_verification_unavailable": "The account could not be verified at this time.",
    "key_service_unavailable": "The key service is temporarily unavailable.",
    "account_login_not_configured": "Account authentication is unavailable on this server.",
    "access_bridge_not_configured": "The V2 account bridge is unavailable.",
    "access_bridge_invalid": "V2 could not verify the forwarded identity.",
    "workbench_access_invalid": "Workbench access has expired. Reopen the workbench.",
    "workbench_catalog_route_not_allowed": "A workbench grant can only read its authorized catalog.",
    "workbench_scope_required": "The key does not grant access to this workbench.",
    "workbench_api_key_required": "Open the workbench with a supported Alchemy API key.",
    "invalid_submission_id": "Idempotency-Key must contain a single canonical UUID v4.",
    "reserved_project_id": "The V1 project_id cannot use a reserved Lab or legacy bridge project name.",
    "reserved_idempotency_prefix": "V1 reserves lab: and v2: prefixes for internal jobs. Check the product on old orders. Do not resubmit under another key.",
    "idempotency_conflict": "This key was used with a different request. Compare the saved request bodies.",
    "image_submission_conflict": "This image submission ID belongs to a different request.",
    "exploration_submission_not_found": "No Lab receipt is visible yet. Check the original account and submission ID.",
    "image_submission_not_found": "No image receipt was found in this session. Check the original session and body key.",
    "exploration_session_not_found": "This Lab session is unavailable to the current account.",
    "lab_submission_conflict": "This Lab submission ID belongs to a different request.",
    "provider_not_configured": "Image generation is unavailable. Contact support with the task ID.",
    "lab_reference_count_exceeded": "Too many Lab reference images.",
    "lab_reference_not_ready": "Complete the Lab reference upload and wait for ready status.",
    "lab_reference_forbidden": "This Lab reference belongs to a different account.",
    "lab_reference_content_missing": "Lab reference data is missing. Check the upload.",
    "lab_reference_not_found": "The current account cannot find this Lab reference.",
    "asset_consent_required": "Confirm the permitted use and upload consent for the reference.",
    "lab_asset_not_found": "The current account cannot find this Lab asset.",
    "lab_asset_content_not_found": "The Lab upload is missing. Check upload completion.",
    "lab_asset_forbidden": "The current account cannot use this Lab asset.",
    "invalid_lab_asset": "Check the Lab image format and file integrity.",
    "lab_output_not_found": "The current account cannot retrieve this Lab output.",
    "asset_count_exceeded": "Too many assets for this product.",
    "intent_preflight_failed": "Check the prompt and required references before generation.",
    "veyra_billing_error": "The original payment is unconfirmed. Check the transaction.",
    "task_waiting": "The task needs your input. Check the original task.",
    "workbench_submission_conflict": "This submission ID belongs to a different request.",
    "workbench_project_planning_in_progress": "Project planning is in progress. Check the original operation.",
    "submission_not_found": "No receipt is visible yet. Check the original account and submission ID.",
    "run_not_found": "The current account cannot find this V2 run. Check run_id.",
    "job_not_found": "The current account cannot find this job. Check job_id.",
    "v3_resource_not_found": "The V3 resource is unavailable. Check the original project, operation and job IDs.",
    "ambiguous_run_view": "Specify view once, using compact or full.",
    "planning_request_invalid": "Check the V3 template and uploaded assets.",
    "source_image_required": "Upload the original image or select it in your project. To create a new design, say so in your brief. No image request was sent.",
    "planning_unavailable": "V3 planning is temporarily unavailable. Check the original operation.",
    "session_not_found": "The current account cannot find this session.",
    "invalid_v3_request": "The request does not match the project or template requirements.",
    "v3_upload_role_invalid": "Unsupported V3 upload role. Omit role for automatic handling or choose a value listed by the upload endpoint.",
    "template_case_unavailable": "Refresh the template list and check template_case_id.",
    "template_requires_creative_run": "Send template_case_id to POST /api/v2/creative/runs/async.",
    "asset_not_ready": "Finish uploading the asset and wait for ready status.",
    "invalid_exploration_request": "Check the Lab style, count and reference images.",
    "asset_not_found": "Check the upload account, product and asset ID.",
    "asset_content_not_found": "The asset file is missing. Check upload completion.",
    "invalid_asset_content": "Check the file format, size and integrity.",
    "veyra_asset_forbidden": "The current account cannot use this asset.",
    "veyra_output_forbidden": "The current account cannot read this output.",
    "output_not_found": "The original is unavailable. Check delivery on the original task.",
    "history_output_not_favorite": "Add the image to favorites before using it as a reference.",
    "generation_capacity": "Generation capacity is full. Wait for a slot.",
    "task_queue_full": "The queue is full. Respect Retry-After.",
    "local_database_busy": "Task storage is busy.",
    "storage_busy": "File storage is busy.",
    "v2_proxy_timeout": "V2 timed out. The original task may still be running.",
    "v2_proxy_unavailable": "The gateway could not reach V2.",
    "v2_download_redirect": "The gateway blocked a redirect. Retry only the original V2 download.",
    "original_image_invalid": "The original is incomplete or unreadable. Retry the download only.",
    "v2_invalid_response": "The gateway did not receive a complete V2 JSON object.",
    "provider_timeout": "Generation timed out. The original task may already have a result.",
    "bridge_wait": "Waiting for the generation node to confirm the original task.",
    "bridge_terminal": "The generation node stopped. Check existing results and payment status.",
    "bridge_canvas_mismatch": "The returned image did not match the requested aspect ratio. It was not delivered or automatically retried.",
    "bridge_canvas_conversion_failed": "The returned image could not be delivered at the requested pixel size.",
    "primary_output_count_mismatch": "The number of delivered images differs from the request.",
    "billing_finalization_paused": "Payment is paused. Some images may already be available.",
    "settlement_not_paused": "Manual payment recovery is unavailable for this task.",
    "lab_settlement_target_required": "Check the paused image in the original session. Confirm that image and pass its job_id exactly once. Never reuse a previous image's confirmation.",
    "delivery_identity_mismatch": "The manifest IDs do not match the receipt. Download stopped.",
    "delivery_pending": "Payment or delivery is in progress. Check the same task later.",
    "veyra_insufficient_balance": "Insufficient balance. Check the original payment.",
    "insufficient_balance": "Insufficient balance. Check the original payment.",
    "task_failed": "The task failed. Check the failed stage and any delivered images.",
    "v2_edit_source_required": "This request was interpreted as an edit. Select the original with edit_source_asset_id. No image request was sent.",
    "v2_edit_source_unavailable": "The original selected by edit_source_asset_id is unavailable in this request or is still uploading. No image request was sent.",
    "v2_reference_unavailable": "A reference is unavailable. Check ownership and upload status. No image request was sent.",
    "v2_reference_not_bound": "Planning could not retain a required reference. No image request was sent. Contact support with the original task ID.",
    "task_partial": "Some images were delivered. Keep them and check the remaining items.",
    "task_cancelled": "The original task was canceled. Check for delivered images.",
    "task_blocked": "The task was blocked. Check the request and inputs.",
    "bridge_profile_not_enabled": "The generation node profile is disabled.",
    "bridge_insufficient_disk": "The generation node has insufficient free space.",
    "bridge_codex_local_acceptance_required": "The generation node needs local verification.",
    "bridge_codex_version_not_validated": "This generation node version has not been validated.",
    "bridge_codex_requested_user_attention": "The generation node needs manual attention.",
    "bridge_codex_single_image_event_required": "The node could not confirm a single image result.",
    "bridge_codex_original_path_missing": "The generation node cannot locate the original file.",
    "bridge_output_format_mismatch": "The file format differs from the requested format.",
    "bridge_import_original": "Check the import of the original file.",
    "bridge_awaiting_user_submission": "The node is waiting for user confirmation.",
    "bridge_execution_requires_reconciliation": "Check the existing execution before taking any action.",
    "bridge_codex_turn_timed_out": "The generation step timed out. Check the original task.",
    "bridge_codex_turn_timeout_unconfirmed": "The step timed out with an unknown outcome.",
    "bridge_execution_reconciliation_overdue": "Execution remains unconfirmed. Contact support with the original ID.",
    "bridge_codex_prior_start_requires_reconciliation": "An earlier start needs confirmation.",
    "bridge_codex_execution_requires_reconciliation": "The node needs to reconcile the existing execution.",
    "bridge_codex_turn_not_confirmed_complete": "The node has not confirmed completion.",
    "bridge_attempt_already_started": "This attempt already started. Check its status.",
    "bridge_codex_image_tool_arguments_rejected": "The image tool rejected unsupported parameters before submission.",
    "bridge_api_not_submitted": "The request did not reach the image API. Check the service configuration.",
    "bridge_api_execution_unknown": "The API may have received the request. Check the original task before retrying.",
    "bad_request": "Check the request format.",
    "authentication_required": "Use a valid Bearer key.",
    "payment_required": "Check the account balance and payment status.",
    "permission_denied": "The account or key lacks permission.",
    "not_found": "This resource is missing or unavailable to the current account.",
    "method_not_allowed": "This HTTP method is unsupported.",
    "request_timeout": "The request timed out.",
    "state_conflict": "The operation conflicts with the existing task.",
    "request_too_large": "Reduce the upload size. Keep image bytes out of generation requests.",
    "unsupported_media_type": "Check the Content-Type and upload format.",
    "request_validation_error": "Some request fields are invalid.",
    "rate_limited": "The request rate or concurrency limit was reached.",
    "internal_error": "The service encountered an internal error.",
    "bad_gateway": "The gateway received an invalid upstream response.",
    "service_unavailable": "The service is temporarily unavailable.",
    "gateway_timeout": "The upstream service timed out.",
    "request_failed": "The request failed. Check the request ID.",
}

UUID_HINT = "Generate one UUID v4 per new task with crypto.randomUUID(). Reuse the same key and unchanged body on retry."
HINTS = {
    "check_access": "Check the original account, product access, key and route. Keep API keys on your server.",
    "check_settlement": "Stop polling. Confirm payment on the original task only. Do not generate again.",
    "check_account": "Check the balance and original payment. Do not submit another task.",
    "check_resource": "Check the product, account and original resource ID. Do not create another task.",
    "check_original": "Check the original task or history. Do not change the key or resubmit while the outcome is uncertain.",
    "fix_request": "Correct the indicated fields using the public API specification.",
    "retry_read": "Respect Retry-After and retry only the original read.",
}

FIELDS = {
    "v2_image_count": "Image count must be an integer from 1 to 8",
    "positive_count": "Image count must be a positive integer",
    "misplaced_output": "Use output or prompt_plan.provider_parameters for low-level jobs. Use aspect_ratio for the ratio",
    "invalid_canvas": "Specify a valid aspect ratio or pixel size",
    "canvas_conflict": "The pixel size and aspect ratio disagree. Choose one or make them consistent",
    "v3_option_location": "Use metadata.requested_image_count and metadata.requested_image_size",
    "v1_count_location": "Set count at the top level of the image job request",
    "message_count_location": "For image messages set preferences.count",
    "lab_count_location": "Use target_count for the total and images_per_style for each style",
    "v3_option_conflict": "Planning and generation must agree. Check metadata, auto_generate.metadata and image_options.size",
    "missing": "Required field", "extra_forbidden": "Unsupported field",
    "json_invalid": "Invalid JSON. Check punctuation and quotes.",
    "literal_error": "Choose a supported value", "enum": "Choose a supported value",
    "string_type": "Expected a string", "int_type": "Expected an integer", "int_parsing": "Invalid integer",
    "list_type": "Expected an array", "dict_type": "Expected an object",
    "uuid_parsing": "Invalid UUID", "uuid_version": "Incorrect UUID version", "uuid4": UUID_HINT,
    "bool_parsing": "Invalid boolean", "string_pattern_mismatch": "Incorrect format",
    "model_attributes_type": "Expected an object", "value_error": "Invalid value or combination of fields",
    "string_too_long": "Maximum characters", "string_too_short": "Minimum characters",
    "too_long": "Maximum items", "too_short": "Minimum items", "greater_than": "Must exceed",
    "greater_than_equal": "Minimum", "less_than": "Must be less than", "less_than_equal": "Maximum",
}


def wants_english(header):
    choices = []
    for entry in header[:512].lower().split(","):
        tag, _, quality = entry.strip().partition(";")
        language = tag.strip().partition("-")[0]
        if language in {"en", "zh"}:
            try:
                weight = float(quality.strip().removeprefix("q=")) if quality else 1
            except ValueError:
                continue
            if 0 < weight <= 1:
                choices.append((weight, language))
    return bool(choices) and max(choices, key=lambda pair: pair[0])[1] == "en"


def translate(diagnostic):
    code = diagnostic["code"]
    diagnostic["message"] = MESSAGES.get(code, MESSAGES["request_failed"])
    diagnostic["hint"] = UUID_HINT if code == "invalid_submission_id" else HINTS[diagnostic["action"]]
    if code in {"v2_edit_source_required", "v2_edit_source_unavailable"}:
        diagnostic["hint"] = (
            "Include the original in assets and set edit_source_asset_id to its ready asset_id. "
            "For a new composition, describe how to combine the references and omit this field and revision mode."
        )
    elif code == "v2_reference_unavailable":
        diagnostic["hint"] = "Check each asset_id in assets. Use ready V2 uploads from the same account."
    elif code in {"bridge_canvas_mismatch", "bridge_canvas_conversion_failed"}:
        diagnostic["hint"] = "Keep the task ID and check the output dimensions and reference framing. Do not automatically resubmit."
    elif code == "source_image_required":
        diagnostic["hint"] = "Supply the original or explicitly request a new design. Do not automatically resubmit."
    translated = []
    for field in diagnostic["fields"]:
        kind = field["type"]
        reason = FIELDS.get(kind) or MESSAGES.get(kind) or "Invalid value or format"
        number = re.search(r" (-?[0-9.eE+-]+)$", field["reason"])
        if number:
            reason += number[0]
        translated.append({**field, "reason": reason})
    diagnostic["fields"] = translated

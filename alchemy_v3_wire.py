"""V3 public wire contract. Also shipped in the dependency-free MCP archive."""
import re

# Accepted upload spelling -> canonical internal role value. Omission leaves
# the choice to V3. Never coerce an invalid explicit role to a different one.
UPLOAD_ROLES = {
    "subject_reference": "product_reference",
    "product_reference": "product_reference",
    "style_reference": "style_reference",
    "style_material_reference": "style_reference",
    "logo_reference": "logo_reference",
    "face_reference": "face_reference",
    "portrait_identity": "face_reference",
    "identity_reference": "face_reference",
    "character_reference": "face_reference",
    "body_proportion_reference": "body_proportion_reference",
    "full_body_reference": "body_proportion_reference",
    "body_reference": "body_proportion_reference",
    "body_full_reference": "body_proportion_reference",
    "nonhuman_identity_reference": "nonhuman_identity_reference",
    "nonhuman_subject_identity": "nonhuman_identity_reference",
    "background_reference": "background_reference",
    "composition_reference": "composition_reference",
    "color_reference": "color_reference",
    "negative_reference": "negative_reference",
    "unknown_reference": "unknown_reference",
}


# Copy existing product facts only. No new scores, decisions, IDs or state mapping.
# In particular raw metadata, Brain prompts, provider receipts and local paths do not escape.
_FIELDS = frozenset("""
project project_id title primary_template_id job_ids job_id status state operation_id current_operation
terminal pending created_at updated_at metadata candidates asset_series selected_result job_status
asset_id filename mime_type size_bytes role content_sha256 output_id candidate_id selected
selected_candidate_ids selected_asset_ids selected_output_ids selected_output_refs output_ref_id
items review_items project_outputs project_output_counts project_review_counts total limit has_more next_cursor
final_delivery final_delivery_status automatic_delivery_available manual_confirmation_required
final_delivery_output_count delivery_gate_applies partial_delivery recommended_output_ids recommendation
post_generation_review review_status verification_state certification_state public_delivery_state
quality_assessment quality_failure evidence_state review_reason mode real_pixel_review_attempted
real_pixel_review_certified review_evidence_receipt_status selection_status selection_held hold_reason
continuation_available selected_template_id template_id generation_lifecycle_failure failure_family
failure_category failure_code retry_allowed provider_request_started background_planning_started
background_planning_pending next_actions id code error
""".split())
_LINKS = frozenset({"download_url", "preview_url", "thumbnail_url", "content_url", "upload_url"})
_LINK_PATTERN = re.compile(r"^/api/v3/creative-agent/(outputs|uploads)/[A-Za-z0-9_-]+/(download|preview|thumbnail|content)$")


def compact_product(value):
    if isinstance(value, list):
        return [compact_product(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key in _LINKS:
            if isinstance(item, str) and _LINK_PATTERN.fullmatch(item):
                result[key] = item
        elif key in {"project_output_counts", "project_review_counts"} and isinstance(item, dict):
            result[key] = {k: v for k, v in item.items() if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", k) and type(v) is int}
        elif key == "error" and not isinstance(item, dict):
            continue  # Never echo an unstructured exception containing paths/secrets.
        elif key in _FIELDS:
            result[key] = compact_product(item)
    return result


def compact_job_snapshot(job):
    """Keep state needed by the gateway and the workbench before MCP filtering."""
    result = compact_product(job)
    metadata = job.get("metadata")
    if not isinstance(metadata, dict):
        return result
    public = result.setdefault("metadata", {})
    if "delivery_settling" in metadata:
        public["delivery_settling"] = bool(metadata["delivery_settling"])
    bill = metadata.get("image_billing")
    if isinstance(bill, dict):
        public["image_billing"] = {k: bill[k] for k in ("status", "resume_required") if k in bill}
    failure = metadata.get("generation_lifecycle_failure")
    if isinstance(failure, dict) and failure.get("owner") == "v3_product_api_runtime":
        public["generation_lifecycle_failure"]["owner"] = failure["owner"]
    return result

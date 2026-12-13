from types import SimpleNamespace

import pytest

from app.schemas import AssetIntent, CreateAssetUploadRequest
from app.services import alchemy_lab_reference_policy as policy
from app.services import alchemy_lab_intent_director as director
from app.services.alchemy_lab_uploads import _upload_request_error
from app.services.alchemy_lab_uploads_models import (
    CreateLabUploadRequest,
    LabAssetConsent,
    LabReferenceAssetInput,
    LabUploadedAsset,
)
from app.services.asset_service import _asset_request_error, _consent_dict
from app.services.asset_planning import _merged_consent


def test_v1_negative_rights_are_not_truthy_and_explicit_refusal_supersedes_old_grants():
    upload = CreateAssetUploadRequest(filename="a.png", size_bytes=5, mime_type="image/png",
                                      consent={"user_confirmed_rights": "false"})
    assert _asset_request_error(upload, _consent_dict(upload.consent))["code"] == "asset_consent_required"
    old = SimpleNamespace(consent={"user_confirmed_rights": True, "portrait_identity_allowed": True})
    intent = AssetIntent(asset_id="a", role="portrait_identity", consent={"portrait_identity_allowed": False})
    assert not _merged_consent(old, intent)["portrait_identity_allowed"]
    assert _merged_consent(old, AssetIntent(asset_id="a", role="portrait_identity"))["portrait_identity_allowed"]


def test_lab_upload_and_later_use_both_require_the_actual_logo_permission(tmp_path, monkeypatch):
    upload = CreateLabUploadRequest(filename="file.png", size_bytes=5, mime_type="image/png", role="logo_reference")
    consent = LabAssetConsent(user_confirmed_rights=True)
    assert _upload_request_error(upload, consent)["code"] == "asset_consent_required"
    approved = consent.model_copy(update={"logo_or_trademark_allowed": True})
    assert _upload_request_error(upload, approved) is None
    asset = LabUploadedAsset(asset_id="a", filename="file.png", mime_type="image/png", size_bytes=5,
                             role="subject_reference", status="ready", consent=consent, created_at="t", updated_at="t")
    monkeypatch.setattr(policy, "get_lab_upload", lambda _: asset)
    monkeypatch.setattr(policy, "lab_uploaded_asset_path", lambda _: tmp_path / "file.png")
    logo = LabReferenceAssetInput(asset_id="a", role="logo_reference")
    with pytest.raises(policy.LabReferencePolicyError, match="Logo"):
        policy.build_lab_reference_plan([logo], user_prompt="example")
    # A recommendation is not a grant of rights. Retain the permitted role.
    plan = policy.build_lab_reference_plan(
        [LabReferenceAssetInput(asset_id="a")], user_prompt="test",
        intent_plan={"reference_directives": [{"asset_id": "a", "recommended_role": "logo_reference"}]},
    )
    assert plan["assets"][0]["role"] == "subject_reference"
    assert not any(plan["assets"][0]["director_directive"].values())
    asset.consent = approved.model_dump()
    assert policy.build_lab_reference_plan([logo], user_prompt="test")["assets"][0]["role"] == "logo_reference"


def test_lab_does_not_forward_unapproved_files_to_the_planner(monkeypatch):
    asset = LabUploadedAsset(asset_id="a", filename="file.png", mime_type="image/png", size_bytes=5,
                             role="subject_reference", status="ready", veyra_user_id=41, created_at="t", updated_at="t")
    monkeypatch.setattr(director, "get_lab_upload", lambda _: asset)
    monkeypatch.setattr(director, "lab_uploaded_asset_path", lambda _: pytest.fail("must check before reading file"))
    item = LabReferenceAssetInput(asset_id="a")
    request = SimpleNamespace(reference_assets=[item], reference_mode="off")
    assert director._asset_payloads(request, veyra_user_id=41) == []
    request.reference_mode = "guided"
    with pytest.raises(ValueError):
        director._asset_payloads(request, veyra_user_id=41)
    asset.consent = LabAssetConsent(user_confirmed_rights=True)
    with pytest.raises(ValueError):
        director._asset_payloads(request, veyra_user_id=77)
    item.role = "logo_reference"
    with pytest.raises(ValueError):
        director._asset_payloads(request, veyra_user_id=41)

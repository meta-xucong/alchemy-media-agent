import pytest
from alchemy_creative_agent_3_0.tests.doc322_test_support import install_offline_pixel_provider, certify_output
import base64
import json
import shutil
from io import BytesIO
from pathlib import Path

from alchemy_creative_agent_3_0.app.project_mode import (
    PersistentProjectStore,
    ProjectTemplateRegistry,
    TemplateActivationError,
)
from alchemy_creative_agent_3_0.app.project_mode.contracts import (
    OutputRef,
    ProjectRecord,
    ProjectReferenceAsset,
    ProjectReferenceSourceType,
    ProjectReferenceUsePolicy,
)
from alchemy_creative_agent_3_0.app.brand_memory import BrandProfileService, BrandProfileStore
from alchemy_creative_agent_3_0.app.product_api import V3GeneratedOutputStore, V3UploadedAssetStore
from alchemy_creative_agent_3_0.app.product_api.route_handlers import V3ProductRouteHandlers
from alchemy_creative_agent_3_0.app.product_api.service import V3ProductApiService
from alchemy_creative_agent_3_0.app.product_api.contracts import GenerateContinuation, ProductJobStatusValue
from alchemy_creative_agent_3_0.app.generation_router import GenerationRouter, MockGenerationProvider, ProductionImageGenerationProvider
from alchemy_creative_agent_3_0.app.creative_core.doc281_output_plan_binding import (
    DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY,
    DOC73_AUTO_IDENTITY_ANCHOR_SKELETON_KEY,
    issue_doc73_auto_identity_anchor_source_skeleton,
)
from alchemy_creative_agent_3_0.app.llm_brain import V3LLMBrainAdapter
from alchemy_creative_agent_3_0.app.project_mode.ecommerce_view_activation import DisabledEcommerceViewActivationIssuer
from alchemy_creative_agent_3_0.app.scenario_packs import ScenarioPackRegistry
from alchemy_creative_agent_3_0.app.scenario_runtime import ScenarioRuntime
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_inspector import VisionOutputInspector
from alchemy_creative_agent_3_0.tests.ecommerce_test_support import EcommerceRemoteBrainTestProvider, ecommerce_test_service


def _ecommerce_handlers() -> V3ProductRouteHandlers:
    return V3ProductRouteHandlers(
        service=ecommerce_test_service(),
        ecommerce_view_activation_issuer=DisabledEcommerceViewActivationIssuer(),
    )


def _project_handlers_with_brand_store(tmp_path):
    brand_service = BrandProfileService(BrandProfileStore(tmp_path / "brand_memory"))
    product_service = V3ProductApiService(brand_profile_service=brand_service)
    product_service.asset_store = V3UploadedAssetStore(storage_root=tmp_path / "v3_uploads")
    return V3ProductRouteHandlers(service=product_service), brand_service


def _project_handlers_with_output_store(tmp_path) -> V3ProductRouteHandlers:
    product_service = V3ProductApiService(
        output_store=V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs")
    )
    product_service.asset_store = V3UploadedAssetStore(storage_root=tmp_path / "v3_uploads")
    return V3ProductRouteHandlers(service=product_service)


def _override_job_read_snapshot_status(handlers, job_id, status, monkeypatch):
    """Override the status at the same snapshot boundary used by output reads."""

    original = handlers.service.get_job_read_snapshot

    def read_snapshot(target_job_id, *, output_records=None):
        current_status, record = original(target_job_id, output_records=output_records)
        return (status, record) if target_job_id == job_id else (current_status, record)

    monkeypatch.setattr(handlers.service, "get_job_read_snapshot", read_snapshot)
    return original


class _ProjectModeCertifiedVisionTestProvider:
    provider_name = "project_mode_certified_review_test_double"

    def available(self, *, force: bool = False) -> bool:
        return True

    def inspect(self, resolution, *, metadata=None):  # noqa: ANN001
        return {
            "status": "pass",
            "confidence": 0.96,
            "issue_codes": [],
            "scores": {
                "artifact_safety": 0.96,
                "composition": 0.94,
                "commercial_finish": 0.95,
                "overall": 0.95,
            },
        }


def _project_handlers_with_certified_review(
    tmp_path,
    *,
    project_store=None,
    output_store=None,
) -> V3ProductRouteHandlers:
    output_store = output_store or V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs")
    product_service = V3ProductApiService(
        output_store=output_store,
        vision_inspector=VisionOutputInspector(
            vision_provider=_ProjectModeCertifiedVisionTestProvider()
        ),
    )
    product_service.asset_store = V3UploadedAssetStore(storage_root=tmp_path / "v3_uploads")
    install_offline_pixel_provider(product_service)
    return V3ProductRouteHandlers(
        service=product_service,
        project_store=project_store or PersistentProjectStore(tmp_path / "v3_projects"),
    )


def _png_base64() -> str:
    from PIL import Image

    image = Image.new("RGB", (16, 16), color=(220, 224, 230))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _ready_upload(
    handlers: V3ProductRouteHandlers,
    tmp_path,
    *,
    role: str = "style_reference",
    filename: str = "reference.png",
) -> str:
    handlers.service.asset_store = V3UploadedAssetStore(storage_root=tmp_path / "v3_uploads")
    created = handlers.post_uploads(
        {
            "filename": filename,
            "mime_type": "image/png",
            "size_bytes": 256,
            "role": role,
        }
    )
    handlers.put_upload_content(created["asset_id"], {"content_base64": _png_base64(), "mime_type": "image/png"})
    ready = handlers.post_upload_complete(created["asset_id"])
    assert ready["status"] == "ready"
    return created["asset_id"]


def _pending_upload(
    handlers: V3ProductRouteHandlers,
    tmp_path,
    *,
    role: str = "product_reference",
    filename: str = "reference.png",
) -> str:
    handlers.service.asset_store = V3UploadedAssetStore(storage_root=tmp_path / "v3_uploads")
    created = handlers.post_uploads(
        {
            "filename": filename,
            "mime_type": "image/png",
            "size_bytes": 256,
            "role": role,
        }
    )
    return created["asset_id"]


def _save_project_output(
    handlers: V3ProductRouteHandlers,
    *,
    job_id: str,
    candidate_id: str,
    asset_id: str,
    owner_user_id: int | None = None,
    prompt: str = "clean commercial image",
    metadata_override: dict | None = None,
):
    metadata = {
        "final_provider_prompt": prompt,
        "compiled_visual_direction": "clean bright commercial direction",
        "requested_image_count": 1,
        "requested_image_size": "1024x1024",
    }
    if owner_user_id is not None:
        metadata["veyra_user_id"] = owner_user_id
    if metadata_override:
        metadata.update(metadata_override)
    return handlers.service.output_store.save_base64_output(
        job_id=job_id,
        candidate_id=candidate_id,
        asset_id=asset_id,
        provider="test_provider",
        model="test-model",
        encoded_image=_png_base64(),
        mime_type="image/png",
        output_format="png",
        metadata=metadata,
    )


def _save_project_output_batch(
    handlers: V3ProductRouteHandlers,
    *,
    job_id: str,
    attempt: int,
    count: int,
    prefix: str,
) -> list[str]:
    output_ids = []
    for index in range(count):
        record = _save_project_output(
            handlers,
            job_id=job_id,
            candidate_id=f"{prefix}_candidate_{index}",
            asset_id=f"{prefix}_asset_{index}",
            metadata_override={
                "requested_image_count": count,
                "visual_auto_retry_attempt": attempt,
                "visual_retry_reason_codes": ["lower_right_mark_artifact"] if attempt else [],
            },
        )
        output_ids.append(record.output_id)
    return output_ids


def test_template_registry_contains_general_active() -> None:
    registry = ProjectTemplateRegistry()
    manifests = {manifest.template_id: manifest for manifest in registry.list_manifests()}
    cards = {card.template_id: card for card in registry.list_cards()}

    assert manifests["general_template"].status == "active"
    assert manifests["general_template"].scenario_pack_id == "general_creative"
    assert manifests["general_template"].context_write_policy.can_create_jobs is True
    assert cards["general_template"].project_can_create_jobs is True
    assert cards["general_template"].metadata["manifest_version"] == "project_template_manifest_v1"
    assert cards["general_template"].metadata["context_read_policy"]["reads_selected_outputs"] is True


def test_template_registry_contains_ecommerce_active_after_doc42() -> None:
    registry = ProjectTemplateRegistry()
    manifests = {manifest.template_id: manifest for manifest in registry.list_manifests()}
    cards = {card.template_id: card for card in registry.list_cards()}

    assert manifests["ecommerce_template"].status == "active"
    assert manifests["ecommerce_template"].scenario_pack_id == "ecommerce"
    assert manifests["ecommerce_template"].context_write_policy.can_create_jobs is True
    assert manifests["ecommerce_template"].required_inputs == []
    assert manifests["ecommerce_template"].optional_inputs[0].field_id == "product_image"
    assert manifests["ecommerce_template"].optional_inputs[0].required is False
    assert cards["ecommerce_template"].project_can_create_jobs is True
    assert cards["ecommerce_template"].ui_card["state"] == "active"
    assert cards["ecommerce_template"].metadata["project_mode_active_document"] == "42"


def test_general_template_maps_to_general_creative() -> None:
    registry = ProjectTemplateRegistry()

    manifest = registry.ensure_can_create_project_job("general_template")

    assert manifest.template_id == "general_template"
    assert manifest.scenario_pack_id == "general_creative"


def test_active_template_requires_existing_scenario_pack() -> None:
    registry = ProjectTemplateRegistry(scenario_registry=ScenarioPackRegistry(packs=[]))

    try:
        registry.ensure_can_create_project_job("general_template")
    except TemplateActivationError as exc:
        assert exc.code == "template_unavailable"
        assert exc.template_id == "general_template"
    else:
        raise AssertionError("active template must require an active Scenario Pack")


def test_placeholder_template_cannot_create_project_job() -> None:
    registry = ProjectTemplateRegistry()

    try:
        registry.ensure_can_create_project_job("new_media_template")
    except TemplateActivationError as exc:
        assert exc.code == "template_placeholder"
        assert exc.template_id == "new_media_template"
    else:
        raise AssertionError("placeholder templates must not create project jobs")


def test_project_mode_lists_templates_with_general_and_ecommerce_active() -> None:
    handlers = V3ProductRouteHandlers()

    payload = handlers.get_projects()

    templates = {item["template_id"]: item for item in payload["templates"]}
    assert payload["api_namespace"] == "/api/v3/creative-agent"
    assert templates["general_template"]["project_can_create_jobs"] is True
    assert templates["general_template"]["status"] == "active"
    assert templates["general_template"]["metadata"]["manifest_version"] == "project_template_manifest_v1"
    assert templates["ecommerce_template"]["project_can_create_jobs"] is True
    assert templates["ecommerce_template"]["status"] == "active"
    assert templates["ecommerce_template"]["metadata"]["requires_product_reference"] is False
    assert templates["ecommerce_template"]["metadata"]["supports_text_to_image_fallback"] is True
    assert templates["photographer_template"]["project_can_create_jobs"] is False
    assert templates["photographer_template"]["status"] == "placeholder"
    assert templates["new_media_template"]["project_can_create_jobs"] is False
    assert templates["new_media_template"]["status"] == "placeholder"
    assert payload["metadata"]["ecommerce_template_locked"] is False


def test_project_mode_creates_general_project_and_job_without_rewriting_product_api() -> None:
    handlers = V3ProductRouteHandlers()
    created = handlers.post_projects(
        {
            "user_goal": "帮我做一组清爽高级的夏季新品宣传图，适合小红书",
            "title": "夏季新品宣传",
        }
    )
    project = created["project"]

    job = handlers.post_project_job(
        project["project_id"],
        {"user_input": "先做一张小红书封面", "template_id": "general_template"},
    )

    assert project["project_id"].startswith("project_")
    assert project["primary_template_id"] == "general_template"
    assert job["status"] == "planned"
    assert job["scenario"]["scenario_id"] == "general_creative"
    assert job["scenario"]["selected_mode_id"] == "freeform"
    assert job["scenario"]["selected_preset_id"] == "blank"
    assert job["metadata"]["project_id"] == project["project_id"]
    assert job["metadata"]["template_id"] == "general_template"

    timeline = handlers.get_project_timeline(project["project_id"])
    assert [item["item_type"] for item in timeline["items"]] == ["project_created", "job_created"]


def test_ecommerce_project_memory_summary_uses_ecommerce_template_default_chip() -> None:
    handlers = V3ProductRouteHandlers()
    created = handlers.post_projects(
        {
            "user_goal": "Create an Ozon-ready wireless-earbud image suite",
            "primary_template_id": "ecommerce_template",
        }
    )
    project = created["project"]
    recent = handlers.get_projects(limit=10)
    summary = next(item for item in recent["projects"] if item["project_id"] == project["project_id"])

    assert project["primary_template_id"] == "ecommerce_template"
    assert project["memory_summary"]["active_template_label"] == "电商模板"
    assert project["memory_summary"]["confirmed_style_chips"] == ["电商模板"]
    assert summary["active_template_label"] == "电商模板"
    assert summary["confirmed_style_chips"] == ["电商模板"]


def test_project_mode_template_authority_ignores_product_runtime_metadata_pollution() -> None:
    handlers = V3ProductRouteHandlers()
    project = handlers.post_projects(
        {
            "user_goal": "Create a marketplace product image",
            "primary_template_id": "ecommerce_template",
        }
    )["project"]
    job = handlers.post_project_job(
        project["project_id"],
        {
            "user_input": "Create a clean product listing image",
            "template_id": "ecommerce_template",
        },
    )
    record = handlers.service.job_store.get(job["job_id"])
    assert record is not None
    record.request.metadata["template_id"] = "protected_source"
    record.request.metadata["template_manifest_id"] = "protected_source"
    handlers.service.job_store.save(record)
    stored_project = handlers.project_service.project_store.get_project(project["project_id"])
    assert stored_project is not None

    assert handlers.project_service._template_id_for_project_job(stored_project, job["job_id"]) == "ecommerce_template"  # noqa: SLF001


def test_recent_project_summary_preserves_photography_template_identity_across_reopen(monkeypatch) -> None:
    monkeypatch.setenv("V3_PHOTOGRAPHY_PRODUCTION_ENABLED", "true")
    handlers = V3ProductRouteHandlers()
    created = handlers.post_projects(
        {
            "user_goal": "Create a quiet, natural editorial portrait.",
            "primary_template_id": "photographer_template",
        }
    )
    project = created["project"]
    summary = next(
        item
        for item in handlers.get_projects(limit=10)["projects"]
        if item["project_id"] == project["project_id"]
    )
    reopened = handlers.get_project(project["project_id"])["project"]

    assert summary["primary_template_id"] == "photographer_template"
    assert summary["scenario_id"] == "photography"
    assert summary["active_template_label"] == "摄影师模板"
    assert reopened["primary_template_id"] == "photographer_template"
    cards = {card["template_id"]: card for card in handlers.get_projects(limit=10)["templates"]}
    assert cards["photographer_template"]["project_can_create_jobs"] is True
    assert cards["general_template"]["project_can_create_jobs"] is True
    assert cards["ecommerce_template"]["project_can_create_jobs"] is True


def test_general_project_job_preserves_variation_mode_contract() -> None:
    handlers = V3ProductRouteHandlers()
    project = handlers.post_projects(
        {
            "user_goal": "生成同一个东方夏日人物的多张相似备选写真",
            "title": "夏日人物备选",
        }
    )["project"]

    job = handlers.post_project_job(
        project["project_id"],
        {
            "user_input": "同一个人物，小幅变化姿势，多给几张相似备选",
            "template_id": "general_template",
            "metadata": {
                "variation_mode": "selection_candidates",
                "effective_variation_mode": "selection_candidates",
                "variation_mode_source": "manual",
            },
        },
    )

    assert job["scenario"]["scenario_id"] == "general_creative"
    assert job["metadata"]["scenario_parameters"]["variation_mode"] == "selection_candidates"
    assert job["metadata"]["scenario_parameters"]["effective_variation_mode"] == "selection_candidates"
    assert job["metadata"]["scenario_parameters"]["continuation_mode"] == "selection_candidates"
    assert job["metadata"]["scenario_parameters"]["variation_mode_source"] == "manual"
    assert job["metadata"]["variation_mode"] == "selection_candidates"
    assert job["metadata"]["effective_variation_mode"] == "selection_candidates"


def test_project_generation_with_unverified_metadata_review_stays_manual_without_retry_timeline() -> None:
    handlers = V3ProductRouteHandlers()
    project = handlers.post_projects(
        {
            "user_goal": "生成一组清爽高级的夏日人物写真",
            "title": "夏日人物写真",
        }
    )["project"]
    job = handlers.post_project_job(
        project["project_id"],
        {"user_input": "先做一张干净明亮的社媒封面", "template_id": "general_template"},
    )

    generated = handlers.project_service.generate_project_job(
        project["project_id"],
        job["job_id"],
        {"quality_mode": "standard"},
        _trusted_generate_continuation=GenerateContinuation(
            job_id=job["job_id"],
            post_generation_fake_issue_codes=("visible_text_artifact",),
            max_visual_retry_attempts=1,
        ),
    ).model_dump(mode="json")
    timeline = handlers.get_project_timeline(project["project_id"])
    item_types = [item["item_type"] for item in timeline["items"]]

    review = generated["metadata"]["post_generation_review"]
    retry = generated["metadata"]["visual_auto_retry"]

    assert review["inspections"][0]["status"] == "fail_retryable"
    assert review["review_evidence_receipt_status"] == "complete"
    assert review["real_pixel_review_certified"] is False
    assert all(item["verification_state"] == "unverified" for item in review["inspections"])
    assert retry["executed_count"] == 0
    assert retry["records"] == []
    assert retry["issue_codes"] == []
    assert "visual_review" in item_types
    assert "visual_retry" not in item_types
    assert timeline["items"][-1]["title"] == "V3 检查了生成结果"


def test_project_mode_scopes_same_user_input_jobs_by_project() -> None:
    handlers = V3ProductRouteHandlers()
    first = handlers.post_projects({"user_goal": "Create a clean summer drink campaign", "title": "Drink A"})["project"]
    second = handlers.post_projects({"user_goal": "Create a clean summer drink campaign variation", "title": "Drink B"})["project"]

    first_job = handlers.post_project_job(first["project_id"], {"user_input": "Generate a clean summer drink poster"})
    second_job = handlers.post_project_job(second["project_id"], {"user_input": "Generate a clean summer drink poster"})

    assert first_job["job_id"] != second_job["job_id"]
    assert first_job["metadata"]["project_id"] == first["project_id"]
    assert second_job["metadata"]["project_id"] == second["project_id"]
    assert first_job["metadata"]["project_job_sequence"] == 1
    assert second_job["metadata"]["project_job_sequence"] == 1


def test_full_project_detail_reuses_history_status_and_delivery_projection(monkeypatch) -> None:
    handlers = V3ProductRouteHandlers()
    service = handlers.project_service
    project_id = handlers.post_projects({"user_goal": "Plan a series of café posters"})["project"]["project_id"]
    project = service.project_store.get_project(project_id)
    project.job_ids = [f"job_historical_{index}" for index in range(24)]
    service.project_store.save_project(project)

    historical_reads = []
    original_snapshot = service.product_service.get_job_read_snapshot

    def snapshot(job_id):
        historical_reads.append(job_id)
        return original_snapshot(job_id)

    projection_calls = []
    original_projection = service._project_output_items

    def projection(*args, **kwargs):
        projection_calls.append((kwargs["limit"], kwargs.get("include_hidden", False)))
        return original_projection(*args, **kwargs)

    monkeypatch.setattr(service.product_service, "get_job_read_snapshot", snapshot)
    monkeypatch.setattr(service, "_project_output_items", projection)
    detail = handlers.get_project(project_id)

    assert detail["project"]["job_ids"] == project.job_ids
    assert detail["metadata"]["project_outputs"] == []
    assert historical_reads == list(reversed(project.job_ids))
    assert projection_calls.count((60, False)) == 1
    assert projection_calls.count((60, True)) == 1


def test_project_archive_hides_project_from_recent_list_but_keeps_detail() -> None:
    handlers = V3ProductRouteHandlers()
    project = handlers.post_projects({"user_goal": "Create a launch poster", "title": "Launch"})["project"]
    second = handlers.post_projects({"user_goal": "Create a cafe poster", "title": "Cafe"})["project"]

    archived = handlers.post_project_archive(project["project_id"])
    projects = handlers.get_projects(limit=10)
    detail = handlers.get_project(project["project_id"])
    timeline = handlers.get_project_timeline(project["project_id"])

    listed_ids = [item["project_id"] for item in projects["projects"]]
    assert archived["project"]["status"] == "archived"
    assert project["project_id"] not in listed_ids
    assert second["project_id"] in listed_ids
    assert detail["project"]["project_id"] == project["project_id"]
    assert detail["project"]["status"] == "archived"
    assert timeline["items"][-1]["item_type"] == "project_archived"
    assert "归档" in timeline["items"][-1]["title"]


def test_project_mode_allows_ecommerce_project_job_without_product_reference() -> None:
    handlers = _ecommerce_handlers()
    created = handlers.post_projects({"user_goal": "帮我做一个产品宣传项目"})
    project_id = created["project"]["project_id"]

    job = handlers.post_project_job(
        project_id,
        {"template_id": "ecommerce_template", "user_input": "做电商套图"},
    )

    assert job["status"] == "planned"
    assert job["scenario"]["scenario_id"] == "ecommerce"
    assert job["metadata"]["ecommerce_text_to_image_fallback"] is True
    assert job["metadata"]["has_product_reference"] is False


def test_project_mode_preserves_explicit_apparel_construction_into_the_frozen_ledger() -> None:
    """Doc114 garment truth must not be dropped by the public E-Commerce API."""

    handlers = _ecommerce_handlers()
    project = handlers.post_projects({"user_goal": "Validate a fictional children's apparel product image"})["project"]
    construction = {
        "silhouette_and_proportion": "A-line knee-length silhouette with a fitted bodice",
        "print_or_pattern_registration": "small blue floral print stays registered across bodice and skirt",
        "layer_order": ["cotton lining", "two uneven tulle overlays"],
        "seam_hem_edge_trim_fastening": "waist seam, scalloped hem trim, back button",
        "material_weight_and_surface_response": "matte cotton lining and translucent tulle",
        "fold_tension_gravity_and_drape": "soft gravity-driven folds with separated tulle edges",
    }

    job = handlers.post_project_job(
        project["project_id"],
        {
            "template_id": "ecommerce_template",
            "user_input": "Create one age-appropriate product-on-person image of the fictional supplied children's dress.",
            "commerce_profile_patch": {
                "product_name": "fictional blue layered children's dress",
                "product_category": "apparel",
                "apparel_construction": construction,
            },
            "metadata": {"requested_image_count": 1},
        },
    )

    record = handlers.service.get_job_record(job["job_id"])
    assert record is not None and record.planning_result is not None
    assert record.request.product_profile["apparel_construction"] == construction
    ledger = record.planning_result.metadata["resolved_constraint_ledger"]
    projection = ledger["provider_projection"]["apparel_construction"]
    assert projection["applies"] is True
    assert projection["source_summary"] == "declared_structured_apparel_construction"
    assert {item["channel"] for item in projection["facts"]} == {
        "product_silhouette",
        "product_pattern_registration",
        "product_layer_topology",
        "product_construction_detail",
        "product_material_response",
        "product_drape_behavior",
    }


def test_project_mode_forwards_frozen_apparel_ledger_to_the_provider_request(tmp_path, monkeypatch) -> None:
    """The public Project Mode path must preserve typed truth through rendering."""

    monkeypatch.setenv("V3_CAPABILITY_ACTIVATION_MODE", "enforced")

    class CapturingMockGenerationProvider(MockGenerationProvider):
        def __init__(self) -> None:
            self.requests = []

        def generate(self, request):  # noqa: ANN001
            self.requests.append(request)
            return super().generate(request)

    provider = CapturingMockGenerationProvider()
    brain_provider = EcommerceRemoteBrainTestProvider()
    runtime = ScenarioRuntime(
        llm_brain_adapter=V3LLMBrainAdapter(provider=brain_provider),
        generation_router=GenerationRouter(provider=provider),
    )
    service = V3ProductApiService(
        scenario_runtime=runtime,
        output_store=V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs"),
    )
    handlers = V3ProductRouteHandlers(service=service)
    project = handlers.post_projects({"user_goal": "Validate declared apparel truth at provider handoff"})["project"]
    construction = {
        "silhouette_and_proportion": "A-line knee-length silhouette with a fitted bodice",
        "print_or_pattern_registration": "small blue floral print stays registered across bodice and skirt",
        "layer_order": ["cotton lining", "two uneven tulle overlays"],
        "seam_hem_edge_trim_fastening": "waist seam, scalloped hem trim, back button",
        "material_weight_and_surface_response": "matte cotton lining and translucent tulle",
        "fold_tension_gravity_and_drape": "soft gravity-driven folds with separated tulle edges",
    }
    job = handlers.post_project_job(
        project["project_id"],
        {
            "template_id": "ecommerce_template",
            "user_input": "Create one product-on-person image of a fictional school-age child wearing the dress.",
            "commerce_profile_patch": {
                "product_name": "fictional blue layered children's dress",
                "product_category": "apparel",
                "apparel_construction": construction,
            },
            "metadata": {"requested_image_count": 1},
        },
    )

    status = service.generate_job(job["job_id"], {"quality_mode": "standard"})

    assert status.status == ProductJobStatusValue.GENERATED
    assert len(provider.requests) == 1
    request = provider.requests[0]
    envelope = request.metadata["capability_execution_envelope"]
    projection = envelope["resolved_constraint_ledger"]["provider_projection"]
    assert projection["apparel_construction"]["applies"] is True
    assert len(projection["apparel_construction"]["facts"]) == 6

    prompt = ProductionImageGenerationProvider(output_store=service.output_store)._generation_prompt(request, [])
    signed = request.metadata["llm_brain"]["canonical_provider_prompts"][0]["prompt"]
    assert prompt == signed
    assert "Garment construction truth:" not in prompt
    finalizer_context = brain_provider.requests[-1]["metadata"]["canonical_prompt_context"]
    assert finalizer_context["apparel_construction"]["applies"] is True
    assert len(finalizer_context["apparel_construction"]["facts"]) == 6


def test_project_mode_rejects_ecommerce_project_job_with_fake_uploaded_asset_id() -> None:
    handlers = V3ProductRouteHandlers()
    project = handlers.post_projects({"user_goal": "Create a product launch image suite"})["project"]

    try:
        handlers.post_project_job(
            project["project_id"],
            {
                "template_id": "ecommerce_template",
                "user_input": "Create an ecommerce image set",
                "uploaded_asset_ids": ["product_reference"],
            },
        )
    except ValueError as exc:
        assert "商品图" in str(exc)
    else:
        raise AssertionError("ecommerce_template must reject arbitrary product-reference strings")


def test_project_mode_rejects_ecommerce_project_job_with_non_product_upload(tmp_path) -> None:
    handlers = V3ProductRouteHandlers()
    style_asset_id = _ready_upload(handlers, tmp_path, role="style_reference", filename="style.png")
    project = handlers.post_projects({"user_goal": "Create a product launch image suite"})["project"]

    try:
        handlers.post_project_job(
            project["project_id"],
            {
                "template_id": "ecommerce_template",
                "user_input": "Create an ecommerce image set",
                "uploaded_asset_ids": [style_asset_id],
            },
        )
    except ValueError as exc:
        assert "商品图" in str(exc)
    else:
        raise AssertionError("ecommerce_template must reject explicit non-product uploads")


def test_project_mode_rejects_ecommerce_project_job_with_pending_product_upload(tmp_path) -> None:
    handlers = V3ProductRouteHandlers()
    pending_asset_id = _pending_upload(handlers, tmp_path, role="product_reference", filename="pending-product.png")
    project = handlers.post_projects({"user_goal": "Create a product launch image suite"})["project"]

    try:
        handlers.post_project_job(
            project["project_id"],
            {
                "template_id": "ecommerce_template",
                "user_input": "Create an ecommerce image set",
                "uploaded_asset_ids": [pending_asset_id],
            },
        )
    except ValueError as exc:
        assert "商品图" in str(exc)
    else:
        raise AssertionError("ecommerce_template must reject product uploads that are not ready")


def test_project_mode_rejects_fake_saved_product_reference() -> None:
    handlers = V3ProductRouteHandlers()
    project = handlers.post_projects({"user_goal": "Create a product launch image suite"})["project"]

    try:
        handlers.post_project_reference(
            project["project_id"],
            {
                "asset_ref_id": "v3_asset_fake00000000",
                "source_type": "uploaded",
                "use_policy": "product",
            },
        )
    except ValueError as exc:
        assert "上传记录" in str(exc)
    else:
        raise AssertionError("saved product references must point at a real V3 upload")


def test_project_mode_ignores_fake_project_create_product_asset_and_falls_back_to_text() -> None:
    handlers = _ecommerce_handlers()
    project = handlers.post_projects(
        {
            "user_goal": "Create a product launch image suite",
            "primary_template_id": "ecommerce_template",
            "uploaded_asset_ids": ["v3_asset_deadbeefdeadbeef"],
        }
    )["project"]

    job = handlers.post_project_job(
        project["project_id"],
        {"template_id": "ecommerce_template", "user_input": "Create an ecommerce image set"},
    )

    assert job["status"] == "planned"
    assert job["metadata"]["ecommerce_text_to_image_fallback"] is True
    assert job["metadata"]["has_product_reference"] is False


def test_project_mode_uses_ready_project_create_product_asset(tmp_path) -> None:
    handlers = _ecommerce_handlers()
    product_asset_id = _ready_upload(handlers, tmp_path, role="product_reference", filename="desk-lamp.png")
    project = handlers.post_projects(
        {
            "user_goal": "Create a product launch image suite",
            "primary_template_id": "ecommerce_template",
            "uploaded_asset_ids": [product_asset_id],
        }
    )["project"]

    job = handlers.post_project_job(
        project["project_id"],
        {"template_id": "ecommerce_template", "user_input": "Create an ecommerce image set"},
    )

    assert job["status"] == "planned"
    assert job["ecommerce"]["product_truth"]["evidence_sources"] == [f"uploaded_asset:{product_asset_id}"]
    project_record = handlers.project_service._require_project(project["project_id"])  # noqa: SLF001
    source_library = handlers.project_service._doc270_project_source_library(project_record)  # noqa: SLF001
    assert len(source_library["entries"]) == 1
    assert source_library["entries"][0]["asset_id"] == product_asset_id
    assert source_library["entries"][0]["source_type"] == "uploaded"
    assert source_library["entries"][0]["use_policy"] == "product"
    assert source_library["entries"][0]["role"] == "product_reference"
    assert source_library["entries"][0]["reference_channel"] == "product_truth"
    assert source_library["entries"][0]["availability_state"] == "ready_verified"
    assert source_library["entries"][0]["automatic_use_eligible"] is True
    assert source_library["entries"][0]["ecommerce_product_eligible"] is True


def test_project_mode_accepts_ready_saved_product_reference(tmp_path) -> None:
    handlers = _ecommerce_handlers()
    product_asset_id = _ready_upload(handlers, tmp_path, role="product_reference", filename="desk-lamp.png")
    project = handlers.post_projects({"user_goal": "Create a product launch image suite"})["project"]
    handlers.post_project_reference(
        project["project_id"],
        {
            "asset_ref_id": product_asset_id,
            "source_type": "uploaded",
            "use_policy": "product",
            "label": "Desk lamp product photo",
        },
    )

    job = handlers.post_project_job(
        project["project_id"],
        {
            "template_id": "ecommerce_template",
            "user_input": "Create a direct-to-use ecommerce image set for this desk lamp",
            "commerce_profile_patch": {"product_category": "desk lamp"},
        },
    )

    assert job["status"] == "planned"
    assert job["scenario"]["scenario_id"] == "ecommerce"
    assert job["ecommerce"]["product_truth"]["evidence_sources"] == [f"uploaded_asset:{product_asset_id}"]
    saved = handlers.get_project(project["project_id"])
    admitted_reference = next(
        item for item in saved["project"]["reference_assets"] if item["asset_ref_id"] == product_asset_id
    )
    assert admitted_reference["metadata"]["template_id"] == "ecommerce_template"


def test_project_mode_does_not_reuse_inactive_saved_product_reference_for_ecommerce(tmp_path) -> None:
    handlers = _ecommerce_handlers()
    product_asset_id = _ready_upload(handlers, tmp_path, role="product_reference", filename="desk-lamp.png")
    project = handlers.post_projects({"user_goal": "Create a product launch image suite"})["project"]
    reference = handlers.post_project_reference(
        project["project_id"],
        {
            "asset_ref_id": product_asset_id,
            "source_type": "uploaded",
            "use_policy": "product",
        },
    )["reference"]
    handlers.post_project_reference_remove(project["project_id"], reference["reference_id"], {})

    job = handlers.post_project_job(
        project["project_id"],
        {
            "template_id": "ecommerce_template",
            "user_input": "Create a direct-to-use ecommerce image set for this desk lamp",
        },
    )
    saved = handlers.get_project(project["project_id"])
    inactive_reference = next(
        item for item in saved["project"]["reference_assets"] if item["reference_id"] == reference["reference_id"]
    )

    assert job["status"] == "planned"
    assert job["metadata"]["has_product_reference"] is False
    assert not any(
        str(source).startswith("uploaded_asset:")
        for source in job["ecommerce"]["product_truth"]["evidence_sources"]
    )
    assert inactive_reference["status"] == "inactive"


def test_project_mode_does_not_promote_saved_non_product_reference_for_ecommerce(tmp_path) -> None:
    handlers = _ecommerce_handlers()
    style_asset_id = _ready_upload(handlers, tmp_path, role="style_reference", filename="style-board.png")
    project = handlers.post_projects({"user_goal": "Create a product launch image suite"})["project"]
    handlers.post_project_reference(
        project["project_id"],
        {
            "asset_ref_id": style_asset_id,
            "source_type": "uploaded",
            "use_policy": "style",
            "metadata": {"template_id": "ecommerce_template"},
        },
    )

    job = handlers.post_project_job(
        project["project_id"],
        {
            "template_id": "ecommerce_template",
            "user_input": "Create an ecommerce image set inspired by this style",
        },
    )

    assert job["status"] == "planned"
    assert job["metadata"]["has_product_reference"] is False
    assert not any(
        str(source).startswith("uploaded_asset:")
        for source in job["ecommerce"]["product_truth"]["evidence_sources"]
    )


def test_project_mode_rejects_saved_product_reference_when_upload_record_is_missing(tmp_path, monkeypatch) -> None:
    handlers = _ecommerce_handlers()
    product_asset_id = _ready_upload(handlers, tmp_path, role="product_reference", filename="desk-lamp.png")
    project = handlers.post_projects({"user_goal": "Create a product launch image suite"})["project"]
    handlers.post_project_reference(
        project["project_id"],
        {
            "asset_ref_id": product_asset_id,
            "source_type": "uploaded",
            "use_policy": "product",
        },
    )
    monkeypatch.setattr(handlers.project_service.product_service, "get_uploaded_asset", lambda _asset_id: None)
    job = handlers.post_project_job(
        project["project_id"],
        {
            "template_id": "ecommerce_template",
            "user_input": "Create a direct-to-use ecommerce image set for this desk lamp",
        },
    )
    assert job["status"] != "planned"
    assert job["metadata"].get("ecommerce_text_to_image_fallback") is not True


def test_project_mode_saved_product_reference_keeps_general_job_binding(tmp_path) -> None:
    handlers = _ecommerce_handlers()
    product_asset_id = _ready_upload(handlers, tmp_path, role="product_reference", filename="desk-lamp.png")
    project = handlers.post_projects({"user_goal": "Create a product launch image suite"})["project"]
    reference = handlers.post_project_reference(
        project["project_id"],
        {
            "asset_ref_id": product_asset_id,
            "source_type": "uploaded",
            "use_policy": "product",
        },
    )["reference"]

    handlers.post_project_job(
        project["project_id"],
        {"template_id": "general_template", "user_input": "Create a visual variation"},
    )
    saved = handlers.get_project(project["project_id"])
    general_reference = next(
        item for item in saved["project"]["reference_assets"] if item["reference_id"] == reference["reference_id"]
    )

    assert general_reference["use_policy"] == "product"
    assert general_reference["metadata"].get("template_id") != "ecommerce_template"


def test_project_mode_creates_ecommerce_project_job_through_template_registry(tmp_path) -> None:
    handlers = _ecommerce_handlers()
    product_asset_id = _ready_upload(handlers, tmp_path, role="product_reference", filename="desk-lamp.png")
    project = handlers.post_projects({"user_goal": "Create a product launch image suite"})["project"]

    job = handlers.post_project_job(
        project["project_id"],
        {
            "template_id": "ecommerce_template",
            "user_input": "Create a direct-to-use ecommerce image set for this desk lamp",
            "uploaded_asset_ids": [product_asset_id],
            "commerce_profile_patch": {
                "product_category": "desk lamp",
                "target_platform": "amazon_us",
                "target_market": "US",
                "target_audience": "home office users",
                "core_selling_points": ["Adjustable angle"],
                "must_keep_facts": ["black metal body"],
                "keywords": ["desk lamp"],
            },
            "metadata": {"selected_preset_id": "marketplace_listing_set"},
        },
    )
    loaded = handlers.get_project(project["project_id"])

    assert job["status"] == "planned"
    assert job["scenario"]["scenario_id"] == "ecommerce"
    # Historical identifiers are accepted for read compatibility, but a new
    # E-Commerce forward path never re-emits them into the Brain/runtime.
    assert job["scenario"]["selected_preset_id"] is None
    assert job["metadata"]["template_id"] == "ecommerce_template"
    assert job["metadata"]["project_id"] == project["project_id"]
    assert job["metadata"]["project_context_snapshot"]["template_id"] == "ecommerce_template"
    assert job["metadata"]["project_context_snapshot"]["metadata"]["commerce_profile"]["product_category"] == "desk lamp"
    assert job["ecommerce"]["platform"] == "amazon"
    assert job["ecommerce"]["target_audience"][0] == "home office users"
    assert job["ecommerce"]["image_recipes"] == []
    assert job["ecommerce"]["remote_brain_output_intents"]
    assert loaded["project"]["primary_template_id"] == "ecommerce_template"
    assert loaded["project"]["commerce_profile"]["product_category"] == "desk lamp"
    assert loaded["project"]["commerce_profile"]["target_audience"] == "home office users"
    assert loaded["project"]["commerce_profile"]["suite_slots_requested"] == []


def test_project_mode_passes_ecommerce_requested_count_to_pack(tmp_path) -> None:
    handlers = _ecommerce_handlers()
    product_asset_id = _ready_upload(handlers, tmp_path, role="product_reference", filename="summer-drink.png")
    project = handlers.post_projects({"user_goal": "Create a compact marketplace lifestyle set"})["project"]

    job = handlers.post_project_job(
        project["project_id"],
        {
            "template_id": "ecommerce_template",
            "user_input": "Create realistic lifestyle ecommerce images for this summer drink bottle",
            "uploaded_asset_ids": [product_asset_id],
            "commerce_profile_patch": {
                "product_category": "drink",
                "target_platform": "amazon_us",
                "core_selling_points": ["Fresh summer refreshment"],
            },
            "metadata": {"requested_image_count": 2},
        },
    )

    assert job["metadata"]["scenario_parameters"]["requested_image_count"] == 2
    assert job["ecommerce"]["image_recipes"] == []
    output_intents = job["ecommerce"]["remote_brain_output_intents"]
    assert [item["index"] for item in output_intents] == [1, 2]
    assert all(item["output_id"].startswith("template_deliverable_") for item in output_intents)
    assert all("slot_id" not in item for item in output_intents)


def test_project_mode_forwards_explicit_approved_copy_to_remote_brain_context(tmp_path) -> None:
    handlers = _ecommerce_handlers()
    product_asset_id = _ready_upload(handlers, tmp_path, role="product_reference", filename="desk-lamp-copy.png")
    project = handlers.post_projects({"user_goal": "Create listing images with approved product copy"})["project"]

    job = handlers.post_project_job(
        project["project_id"],
        {
            "template_id": "ecommerce_template",
            "user_input": "Create an Amazon listing set for this adjustable desk lamp",
            "uploaded_asset_ids": [product_asset_id],
            "commerce_profile_patch": {
                "product_category": "desk lamp",
                "target_platform": "amazon_us",
                "metadata": {
                    "copy_locale": "en-US",
                    "approved_literal_copy": "Adjustable angle",
                },
            },
        },
    )

    assert job["metadata"]["scenario_parameters"]["copy_locale"] == "en-US"
    assert job["metadata"]["scenario_parameters"]["approved_literal_copy"] == "Adjustable angle"
    assert job["ecommerce"]["creative_context"]["approved_literal_copy"] == "Adjustable angle"
    assert job["ecommerce"]["image_recipes"] == []


def test_selected_ecommerce_output_enters_project_context_without_brand_memory_auto_write(tmp_path) -> None:
    handlers = _ecommerce_handlers()
    install_offline_pixel_provider(handlers.service)
    product_asset_id = _ready_upload(handlers, tmp_path, role="product_reference", filename="desk-lamp.png")
    project = handlers.post_projects({"user_goal": "Create a marketplace image suite"})["project"]
    job = handlers.post_project_job(
        project["project_id"],
        {
            "template_id": "ecommerce_template",
            "user_input": "Generate a six-image ecommerce suite for this desk lamp",
            "uploaded_asset_ids": [product_asset_id],
            "commerce_profile_patch": {
                "product_category": "desk lamp",
                "target_platform": "amazon_us",
                "core_selling_points": ["Adjustable angle"],
            },
        },
    )

    generated = handlers.post_project_job_generate(project["project_id"], job["job_id"], {"quality_mode": "standard"})
    selected = handlers.post_project_job_select(
        project["project_id"],
        generated["job_id"],
        {"selected_candidate_id": generated["candidates"][0]["candidate_id"], "apply_memory_update": True},
    )
    context = handlers.get_project_context(project["project_id"])
    timeline = handlers.get_project_timeline(project["project_id"])

    assert generated["status"] == "generated"
    assert generated["scenario"]["scenario_id"] == "ecommerce"
    assert generated["metadata"]["template_id"] == "ecommerce_template"
    assert generated["asset_series"]
    assert generated["ecommerce"]["image_recipes"] == []
    assert generated["ecommerce"]["remote_brain_output_intents"]
    assert selected["selected_result"]["memory_update_applied"] is False
    assert selected["metadata"]["brand_memory_auto_applied"] is False
    assert selected["project"]["selected_output_refs"]
    assert context["selected_output_assets"]
    assert context["metadata"]["commerce_profile"]["product_category"] == "desk lamp"
    assert context["selected_visual_references"][0]["use_policy"] == "product_identity"
    assert context["strong_reference_bindings"][0]["use_policy"] == "product_identity"
    assert context["identity_lock_profiles"][0]["subject_type"] == "product"
    item_types = [item["item_type"] for item in timeline["items"]]
    assert item_types[:4] == ["project_created", "job_created", "job_generated", "visual_review"]
    assert "candidate_selected" in item_types
    assert item_types.index("candidate_selected") > item_types.index("job_generated")


def test_legacy_ecommerce_jobs_remain_compatible_outside_project_mode() -> None:
    handlers = V3ProductRouteHandlers()

    legacy = handlers.post_jobs(
        {
            "user_input": "Create a legacy ecommerce planning job",
            "scenario_selection": {"scenario_id": "ecommerce", "platform_profile": "amazon_us"},
            "product_profile": {"product_category": "desk lamp"},
        }
    )
    assert legacy["scenario"]["scenario_id"] == "ecommerce"


def test_template_job_creation_requires_project_id() -> None:
    handlers = V3ProductRouteHandlers()

    try:
        handlers.post_project_job("", {"template_id": "general_template", "user_input": "Create a poster"})
    except KeyError:
        pass
    else:
        raise AssertionError("Project Mode template jobs must be created inside an existing project")


def test_project_selection_updates_project_context_without_brand_memory_auto_apply(tmp_path) -> None:
    handlers = _project_handlers_with_certified_review(tmp_path)
    project = handlers.post_projects({"user_goal": "帮我做一组清爽高级的活动图"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "生成第一张活动图"})
    generated = handlers.post_project_job_generate(project["project_id"], job["job_id"], {"quality_mode": "standard"})

    selected = handlers.post_project_job_select(project["project_id"], generated["job_id"], {"selected_output_ids": [generated["candidates"][0]["output_id"]]})

    assert selected["status"] == "selected"
    assert selected["selected_result"]["memory_update_applied"] is False
    assert selected["metadata"]["brand_memory_auto_applied"] is False
    assert selected["project"]["selected_output_refs"]
    assert selected["context"]["selected_output_assets"]
    assert selected["context"]["metadata"]["unselected_candidates_excluded"] is True


def test_persistent_project_store_survives_service_restart(tmp_path) -> None:
    store_root = tmp_path / "v3_projects"
    output_store = V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs")
    first = _project_handlers_with_certified_review(
        tmp_path,
        project_store=PersistentProjectStore(store_root),
        output_store=output_store,
    )
    project = first.post_projects(
        {
            "user_goal": "Create a clean premium product launch visual chain",
            "title": "Launch Visual Chain",
        }
    )["project"]
    job = first.post_project_job(project["project_id"], {"user_input": "Create the first launch poster"})
    generated = first.post_project_job_generate(project["project_id"], job["job_id"], {"quality_mode": "standard"})
    selected = first.post_project_job_select(project["project_id"], generated["job_id"], {"selected_output_ids": [generated["candidates"][0]["output_id"]]})

    assert selected["project"]["selected_output_refs"]
    assert (store_root / project["project_id"] / "project.json").exists()
    assert (store_root / project["project_id"] / "timeline.json").exists()

    second = _project_handlers_with_certified_review(
        tmp_path,
        project_store=PersistentProjectStore(store_root),
        output_store=output_store,
    )
    loaded = second.get_project(project["project_id"])
    timeline = second.get_project_timeline(project["project_id"])
    projects = second.get_projects(limit=5)

    assert loaded["project"]["project_id"] == project["project_id"]
    assert loaded["project"]["selected_output_refs"]
    assert loaded["context"]["selected_output_assets"]
    item_types = [item["item_type"] for item in timeline["items"]]
    assert item_types[:4] == ["project_created", "job_created", "job_generated", "visual_review"]
    assert "candidate_selected" in item_types
    assert item_types.index("candidate_selected") > item_types.index("job_generated")
    assert projects["projects"][0]["project_id"] == project["project_id"]
    assert projects["projects"][0]["selected_asset_count"] > 0


def test_project_summary_restores_generated_output_thumbnail_after_restart(tmp_path) -> None:
    project_store_root = tmp_path / "v3_projects"
    output_store = V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs")
    first_service = V3ProductApiService(output_store=output_store)
    first = V3ProductRouteHandlers(
        service=first_service,
        project_store=PersistentProjectStore(project_store_root),
    )
    project = first.post_projects(
        {
            "user_goal": "Create a bright summer drink social cover",
            "title": "Drink Cover",
        }
    )["project"]
    job = first.post_project_job(project["project_id"], {"user_input": "Create the first drink image"})
    record = output_store.save_base64_output(
        job_id=job["job_id"],
        candidate_id="candidate_persisted_output",
        asset_id="asset_persisted_output",
        provider="test_provider",
        model="test-model",
        encoded_image=_png_base64(),
        mime_type="image/png",
        output_format="png",
    )

    second_service = V3ProductApiService(output_store=output_store)
    second = V3ProductRouteHandlers(
        service=second_service,
        project_store=PersistentProjectStore(project_store_root),
    )

    loaded = second.get_project(project["project_id"])
    projects = second.get_projects(limit=5)
    restored_job = second.get_job(job["job_id"])

    assert loaded["project"]["memory_summary"]["latest_thumbnail_urls"] == []
    assert projects["projects"][0]["latest_thumbnail_urls"] == []
    assert projects["projects"][0]["visible_output_count"] == 0
    assert restored_job["status"] == "blocked"
    assert restored_job["metadata"]["output_store_restore_state"] == "needs_recovery"
    assert restored_job["candidates"][0]["output_id"] == record.output_id

    review_outputs = second.get_project_outputs(project_id=project["project_id"])
    assert review_outputs["items"] == []
    assert [item["output_id"] for item in review_outputs["review_items"]] == [record.output_id]
    assert review_outputs["review_items"][0]["review_only"] is True

    selected = second.post_project_job_select(
        project["project_id"],
        job["job_id"],
        {"selected_candidate_id": "candidate_persisted_output"},
    )
    selected_refs = selected["project"]["selected_output_refs"]
    active_references = selected["project"]["reference_assets"]

    assert selected["metadata"]["selection_held"] is True
    assert selected["metadata"]["hold_reason"] == "continuity_anchor_unverified"
    assert selected_refs == []
    assert active_references == []
    assert output_store.get_output(record.output_id) is not None


def test_old_project_record_loads_with_default_context_fields(tmp_path) -> None:
    store_root = tmp_path / "v3_projects"
    project_dir = store_root / "project_legacydoc39"
    project_dir.mkdir(parents=True)
    (project_dir / "project.json").write_text(
        """
        {
          "project_id": "project_legacydoc39",
          "title": "Legacy Project",
          "status": "active",
          "primary_template_id": "general_template",
          "allowed_template_ids": ["general_template"],
          "linked_brand_id": null,
          "user_goal": "Create a clean launch poster",
          "short_summary": "Create a clean launch poster",
          "confirmed_style_summary": null,
          "selected_output_refs": [],
          "uploaded_asset_refs": [],
          "rejected_direction_notes": [],
          "timeline_refs": [],
          "job_ids": [],
          "latest_context": null,
          "memory_summary": null,
          "created_at": "2026-06-29T00:00:00+00:00",
          "updated_at": "2026-06-29T00:00:00+00:00",
          "metadata": {}
        }
        """,
        encoding="utf-8",
    )

    loaded = PersistentProjectStore(store_root).get_project("project_legacydoc39")

    assert loaded is not None
    assert loaded.reference_assets == []
    assert loaded.feedback_records == []
    assert loaded.selected_output_states == []
    assert loaded.schema_version.startswith("project_mode_")


def test_uploaded_reference_can_be_saved_to_project_and_used_in_context(tmp_path) -> None:
    handlers = V3ProductRouteHandlers()
    reference_asset_id = _ready_upload(handlers, tmp_path, role="style_reference", filename="style-board.png")
    project = handlers.post_projects({"user_goal": "Create a fresh cafe poster"})["project"]

    reference = handlers.post_project_reference(
        project["project_id"],
        {
            "asset_ref_id": reference_asset_id,
            "source_type": "uploaded",
            "label": "清爽风格参考",
            "user_note": "保持明亮留白",
            "use_policy": "style",
        },
    )
    initial_context = handlers.get_project_context(project["project_id"])
    assert initial_context["uploaded_reference_assets"][0]["asset_ref_id"] == reference_asset_id
    assert initial_context["metadata"]["active_reference_count"] == 1
    handlers.post_project_job(project["project_id"], {"user_input":project["user_goal"],"uploaded_asset_ids":[reference_asset_id]})
    context = handlers.get_project_context(project["project_id"])

    assert reference["reference"]["source_type"] == "uploaded"
    assert reference["reference"]["status"] == "active"
    assert context["uploaded_reference_assets"][0]["asset_ref_id"] == reference_asset_id
    assert context["metadata"]["active_reference_count"] == 1


def test_removed_uploaded_reference_exits_project_context(tmp_path) -> None:
    handlers = V3ProductRouteHandlers()
    reference_asset_id = _ready_upload(handlers, tmp_path, role="style_reference", filename="style-board.png")
    project = handlers.post_projects({"user_goal": "Create a fresh cafe poster"})["project"]
    reference = handlers.post_project_reference(
        project["project_id"],
        {"asset_ref_id": reference_asset_id, "source_type": "uploaded", "label": "Style", "use_policy": "style"},
    )["reference"]

    removed = handlers.post_project_reference_remove(
        project["project_id"],
        reference["reference_id"],
        {"plain_text": "不再参考这张图"},
    )
    context = handlers.get_project_context(project["project_id"])
    timeline = handlers.get_project_timeline(project["project_id"])

    assert removed["reference"]["status"] == "inactive"
    assert removed["context"]["uploaded_reference_assets"] == []
    assert context["uploaded_reference_assets"] == []
    assert timeline["items"][-1]["item_type"] == "reference_removed"


def test_project_generation_blocked_records_provider_retry_timeline() -> None:
    class BlockingProductService(V3ProductApiService):
        def generate_job(self, job_id, request=None):  # noqa: ANN001
            status = super().get_job(job_id)
            metadata = dict(status.metadata or {})
            metadata["provider_failure_retry"] = {
                "executed_count": 1,
                "max_attempts": 2,
                "fresh_upstream_requests": 2,
                "final_status": "failed",
                "attempts": [
                    {
                        "attempt": 1,
                        "status": "failed",
                        "classification": "retryable_provider_failure",
                        "message": "TimeoutError",
                    },
                    {
                        "attempt": 2,
                        "status": "failed",
                        "classification": "retryable_provider_failure",
                        "message": "TimeoutError",
                    },
                ],
            }
            metadata["provider_execution"] = {
                "operation_count": 1,
                "automatic_delivery_available": False,
                "manual_confirmation_required": False,
                "operations": [
                    {
                        "operation": "image_edit",
                        "reference_execution_state": "blocked",
                        "reference_count": 1,
                        "automatic_delivery_available": False,
                        "manual_confirmation_required": False,
                        "safe_reason_code": "image_edit_invalid_request_unattributed",
                    }
                ],
            }
            return status.model_copy(
                update={
                    "status": ProductJobStatusValue.BLOCKED,
                    "warnings": ["V3 real image generation failed via openai_gpt_image (provider_error): TimeoutError"],
                    "metadata": metadata,
                    "asset_series": [],
                    "candidates": [],
                }
            )

    handlers = V3ProductRouteHandlers(service=BlockingProductService())
    project = handlers.post_projects({"user_goal": "Create a product image", "primary_template_id": "ecommerce_template"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create Ozon style ecommerce image", "template_id": "ecommerce_template"})

    blocked = handlers.post_project_job_generate(project["project_id"], job["job_id"], {"quality_mode": "standard"})
    timeline = handlers.get_project_timeline(project["project_id"])

    item_types = [item["item_type"] for item in timeline["items"]]
    assert blocked["status"] == "blocked"
    assert "provider_retry" in item_types
    assert "job_blocked" in item_types
    assert timeline["items"][-1]["summary"].startswith("上游生图暂时超时")
    assert timeline["items"][-1]["metadata"]["provider_failure_retry"]["executed_count"] == 1
    assert timeline["items"][-1]["metadata"]["provider_execution"]["operations"][0]["safe_reason_code"] == (
        "image_edit_invalid_request_unattributed"
    )


def test_selected_output_creates_active_generated_reference_and_selection_state(tmp_path) -> None:
    handlers = _project_handlers_with_certified_review(tmp_path)
    project = handlers.post_projects({"user_goal": "Create a premium social cover"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Generate first cover"})
    generated = handlers.post_project_job_generate(project["project_id"], job["job_id"], {"quality_mode": "standard"})

    selected = handlers.post_project_job_select(project["project_id"], generated["job_id"], {"selected_output_ids": [generated["candidates"][0]["output_id"]]})

    refs = handlers.project_service.project_store.get_project(project["project_id"]).reference_assets
    refs = [ref.model_dump(mode="json") for ref in refs]
    assert len(selected["project"]["selected_output_refs"]) == 1
    assert selected["project"]["metadata"]["continuity_anchor"]["state"] == "active"
    states = selected["project"]["selected_output_states"]
    assert refs
    assert refs[0]["source_type"] == "generated_selected"
    assert refs[0]["status"] == "active"
    assert states[0]["selection_state"] == "selected"
    assert selected["context"]["selected_output_assets"]
    assert selected["context"]["metadata"]["continuity_anchor"]["active_continuity_anchor"]["output_id"] == selected["context"]["selected_output_assets"][0]["output_id"]
    assert selected["context"]["uploaded_reference_assets"] == []


def test_general_project_preserves_multiple_selected_continuation_references(tmp_path) -> None:
    handlers = _project_handlers_with_certified_review(tmp_path)
    project = handlers.post_projects({"user_goal": "Create a premium social cover"})["project"]

    first_job = handlers.post_project_job(project["project_id"], {"user_input": "Generate first cover"})
    first_generated = handlers.post_project_job_generate(
        project["project_id"],
        first_job["job_id"],
        {"quality_mode": "standard"},
    )
    first_selected = handlers.post_project_job_select(
        project["project_id"],
        first_generated["job_id"],
        {"selected_candidate_id": first_generated["candidates"][0]["candidate_id"]},
    )
    first_output_id = first_selected["project"]["selected_output_refs"][0]["output_id"]

    second_job = handlers.post_project_job(project["project_id"], {"user_input": "Generate another cover"})
    second_generated = handlers.post_project_job_generate(
        project["project_id"],
        second_job["job_id"],
        {"quality_mode": "standard"},
    )
    second_selected = handlers.post_project_job_select(
        project["project_id"],
        second_generated["job_id"],
        {"selected_candidate_id": second_generated["candidates"][0]["candidate_id"]},
    )
    # Selected output refs are append-only; the second selection is the
    # second entry, while entry zero remains the first continuation anchor.
    second_output_id = second_selected["project"]["selected_output_refs"][0]["output_id"]
    assert second_output_id != first_output_id
    assert [r["output_id"] for r in second_selected["context"]["selected_output_assets"]] == [second_output_id]
    assert second_selected["project"]["metadata"]["continuity_anchor"]["active_continuity_anchor"]["output_id"] == second_output_id
    stored=handlers.project_service.project_store.get_project(project["project_id"])
    assert {r.output_id for r in stored.selected_output_refs} == {first_output_id, second_output_id}


def test_general_context_preserves_legacy_multiple_selected_references(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create a premium social cover"})["project"]
    project_record = handlers.project_service._require_project(project["project_id"])
    first = _save_project_output(
        handlers,
        job_id="legacy-general-job-1",
        candidate_id="legacy-candidate-1",
        asset_id="legacy-asset-1",
    )
    second = _save_project_output(
        handlers,
        job_id="legacy-general-job-2",
        candidate_id="legacy-candidate-2",
        asset_id="legacy-asset-2",
    )
    selected_refs = [
        OutputRef(
            output_ref_id=f"legacy-output-ref-{index}",
            source_type="generated_output",
            project_id=project_record.project_id,
            job_id=record.job_id,
            asset_id=record.asset_id,
            candidate_id=record.candidate_id,
            output_id=record.output_id,
            preview_url=record.preview_url,
            thumbnail_url=record.thumbnail_url,
            download_url=record.download_url,
            selection_reason="legacy selected continuation",
            selected_at=f"2026-08-31T00:0{index}:00+00:00",
            metadata={"file_path": record.file_path},
        )
        for index, record in enumerate((first, second), start=1)
    ]
    project_record.selected_output_refs = selected_refs
    project_record.reference_assets = [
        ProjectReferenceAsset(
            reference_id=f"legacy-generated-reference-{index}",
            project_id=project_record.project_id,
            source_type=ProjectReferenceSourceType.GENERATED_SELECTED,
            asset_ref_id=record.output_id,
            created_at="2026-08-31T00:00:00+00:00",
            created_from_job_id=record.job_id,
            created_from_output_id=record.output_id,
            use_policy=ProjectReferenceUsePolicy.STYLE,
            metadata={"canonical_output_binding": True},
        )
        for index, record in enumerate((first, second), start=1)
    ]
    handlers.project_service.project_store.save_project(project_record)

    context = handlers.get_project_context(project_record.project_id)

    assert [item["output_id"] for item in context["selected_output_assets"]] == [
        first.output_id,
        second.output_id,
    ]
    assert [item["output_id"] for item in context["selected_reference_assets"]] == [
        first.output_id,
        second.output_id,
    ]
    assert context["metadata"]["continuity_anchor"]["active_continuity_anchor"] is None
    raw=handlers.project_service.project_store.get_project(project["project_id"])
    assert {ref.output_id for ref in raw.selected_output_refs} == {first.output_id,second.output_id}
    assert handlers.service.output_store.get_output(first.output_id) is not None
    assert handlers.service.output_store.get_output(second.output_id) is not None


def test_portrait_selection_becomes_strong_identity_reference(tmp_path) -> None:
    handlers=_project_handlers_with_certified_review(tmp_path)
    project=handlers.post_projects({"user_goal":"A same-person portrait series"})["project"]
    job=handlers.post_project_job(project["project_id"],{"user_input":"A natural adult portrait","metadata":{"requested_image_count":1}})
    generated=handlers.post_project_job_generate(project["project_id"],job["job_id"],{"quality_mode":"standard"})
    output_id=generated["candidates"][0]["output_id"]
    selected=handlers.post_project_job_select(project["project_id"],job["job_id"],{"selected_output_ids":[output_id]})
    assert [ref["output_id"] for ref in selected["context"]["selected_output_assets"]]==[output_id]
    assert "file_path" not in selected["context"]["selected_output_assets"][0]["metadata"]
    next_job=handlers.post_project_job(project["project_id"],{"user_input":"Continue the same person with a new setting"})
    record=handlers.service.get_job_record(next_job["job_id"])
    plan=record.request.metadata["reference_input_plan"]
    assert plan["continuity_anchor"]["output_id"]==output_id
    assert plan["continuity_anchor"]["reference"]["reference_channel"]=="continuity"
    assert plan["direct_references"]==[]
    assert plan["physical_provider_reference_count"]==1
    runtime=handlers.service._runtime_request_payload(record.request)
    assert runtime["uploaded_assets"]==[]
    assert [item["asset_id"] for item in runtime["metadata"]["reference_assets"]]==[output_id]


def test_chinese_portrait_goal_uses_identity_reference_policy() -> None:
    handlers = V3ProductRouteHandlers()
    project = handlers.post_projects(
        {"user_goal": "\u751f\u6210\u590f\u65e5\u6e05\u51c9\u4e1c\u65b9\u7f8e\u5973\u5199\u771f"}
    )["project"]
    project_record = ProjectRecord.model_validate(project)

    assert handlers.project_service._looks_like_character_project(project_record) is True
    assert handlers.project_service._generated_output_use_policy(project_record).value == "identity"


def test_uploaded_portrait_reference_is_promoted_and_kept_before_selected_output(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    install_offline_pixel_provider(handlers.service)
    upload_id = _ready_upload(handlers, tmp_path, role="face_reference", filename="prototype-face.png")
    project = handlers.post_projects(
        {"user_goal": "\u751f\u6210\u540c\u4e00\u4f4d\u4e1c\u65b9\u7f8e\u5973\u7684\u590f\u65e5\u5199\u771f"}
    )["project"]
    saved = handlers.post_project_reference(
        project["project_id"],
        {"asset_ref_id": upload_id, "source_type": "uploaded", "use_policy": "general"},
    )["reference"]

    assert saved["use_policy"] == "identity"

    job = handlers.post_project_job(project["project_id"], {"user_input": "Generate a bright portrait variation", "uploaded_asset_ids": [upload_id]})
    generated = handlers.post_project_job_generate(project["project_id"], job["job_id"], {"quality_mode": "standard"})
    selected = handlers.post_project_job_select(
        project["project_id"],
        generated["job_id"],
        {"selected_candidate_id": generated["candidates"][0]["candidate_id"]},
    )
    context = selected["context"]

    assert context["selected_visual_references"][0]["source_type"] == "uploaded"
    assert context["selected_visual_references"][0]["asset_ref_id"] == upload_id
    assert context["selected_visual_references"][0]["use_policy"] == "identity"
    assert any(item.get("source_type") == "selected_output" for item in context["selected_visual_references"])
    assert context["strong_reference_bindings"][0]["source_type"] == "uploaded"
    assert context["strong_reference_bindings"][0]["use_policy"] == "identity"


def test_uploaded_portrait_job_asset_enters_context_before_generation(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    upload_id = _ready_upload(handlers, tmp_path, role="face_reference", filename="prototype-face.png")
    project = handlers.post_projects(
        {"user_goal": "\u751f\u6210\u540c\u4e00\u4f4d\u4e1c\u65b9\u7f8e\u5973\u7684\u590f\u65e5\u5199\u771f"}
    )["project"]

    job = handlers.post_project_job(
        project["project_id"],
        {"user_input": "Use the uploaded prototype face as the identity source", "uploaded_asset_ids": [upload_id]},
    )
    snapshot = job["metadata"]["project_context_snapshot"]

    assert any(item.get("asset_ref_id") == upload_id and item.get("use_policy") == "identity" for item in snapshot["uploaded_reference_assets"])
    assert snapshot["selected_visual_references"][0]["asset_ref_id"] == upload_id
    assert snapshot["strong_reference_bindings"][0]["source_type"] == "uploaded"
    assert snapshot["identity_lock_profiles"][0]["subject_type"] == "character"


def test_identity_only_portrait_does_not_misapply_structured_appearance_lock(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    upload_id = _ready_upload(handlers, tmp_path, role="face_reference", filename="appearance-anchor.png")
    project = handlers.post_projects(
        {
            "user_goal": (
                "Create a same-person portrait suite with one layered translucent ceremonial outfit, "
                "embroidered pattern family, sash structure, sleeve shape, collar direction, and trim placement."
            )
        }
    )["project"]
    handlers.post_project_reference(
        project["project_id"],
        {"asset_ref_id": upload_id, "source_type": "uploaded", "use_policy": "general"},
    )

    public_context = handlers.get_project_context(project["project_id"])
    assert public_context["uploaded_reference_assets"][0]["asset_ref_id"] == upload_id
    handlers.post_project_job(project["project_id"], {"user_input":project["user_goal"],"uploaded_asset_ids":[upload_id]})
    context = handlers.get_project_context(project["project_id"])

    assert context["identity_lock_profiles"][0]["subject_type"] == "character"
    assert context["identity_lock_profiles"][0]["metadata"]["structured_appearance_lock"] is False
    keep_rules = " ".join(context["identity_lock_profiles"][0]["keep_rules"]).lower()
    assert "pattern family" not in keep_rules
    assert "accessory placement" not in keep_rules
    assert "prompt_additions" not in context["strong_reference_continuation_plan"]
    internal_context = handlers.project_service._require_project(project["project_id"]).latest_context
    assert internal_context is not None
    plan_additions = " ".join(internal_context.strong_reference_continuation_plan["prompt_additions"]).lower()
    assert "appearance asset structure" not in plan_additions
    policy = context["resolved_reference_policy_package"]["policies"][0]
    assert policy["identity_geometry"] == "hard"
    assert policy["wardrobe_structure"] == "prompt_owned"


def test_portrait_project_create_marks_uploaded_asset_as_face_reference() -> None:
    handlers = V3ProductRouteHandlers()
    project = handlers.post_projects(
        {
            "user_goal": "\u751f\u6210\u540c\u4e00\u4f4d\u4e1c\u65b9\u7f8e\u5973\u7684\u590f\u65e5\u5199\u771f",
            "uploaded_asset_ids": ["v3_asset_feedfacefeedface"],
        }
    )["project"]

    assert project["uploaded_asset_refs"][0]["asset_id"] == "v3_asset_feedfacefeedface"
    stored=handlers.project_service.project_store.get_project(project["project_id"])
    assert stored.uploaded_asset_refs[0]["role"] == "face_reference"


def test_removed_generated_reference_unselects_output_context() -> None:
    handlers = V3ProductRouteHandlers()
    install_offline_pixel_provider(handlers.service)
    project = handlers.post_projects({"user_goal": "Create a premium social cover"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Generate first cover"})
    generated = handlers.post_project_job_generate(project["project_id"], job["job_id"], {"quality_mode": "standard"})
    selected = handlers.post_project_job_select(
        project["project_id"],
        generated["job_id"],
        {"selected_candidate_id": generated["candidates"][0]["candidate_id"]},
    )
    reference_id = handlers.project_service.project_store.get_project(project["project_id"]).reference_assets[0].reference_id

    removed = handlers.post_project_reference_remove(project["project_id"], reference_id, {"plain_text": "不沿用这张"})
    context = handlers.get_project_context(project["project_id"])

    assert removed["reference"]["status"] == "inactive"
    assert removed["project"]["selected_output_refs"] == []
    assert removed["project"]["selected_output_states"][0]["selection_state"] == "unselected"
    assert context["selected_output_assets"] == []
    assert context["selected_reference_assets"] == []


def test_unselected_output_exits_positive_context_but_remains_history() -> None:
    handlers = V3ProductRouteHandlers()
    install_offline_pixel_provider(handlers.service)
    project = handlers.post_projects({"user_goal": "Create a clean campaign visual"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Generate first visual"})
    generated = handlers.post_project_job_generate(project["project_id"], job["job_id"], {"quality_mode": "standard"})
    selected = handlers.post_project_job_select(
        project["project_id"],
        generated["job_id"],
        {"selected_candidate_id": generated["candidates"][0]["candidate_id"]},
    )
    output_id = selected["project"]["selected_output_refs"][0]["output_id"]

    unselected = handlers.post_project_output_unselect(project["project_id"], output_id, {})
    context = handlers.get_project_context(project["project_id"])

    assert unselected["project"]["selected_output_refs"] == []
    assert unselected["project"]["selected_output_states"][0]["selection_state"] == "unselected"
    assert unselected["project"]["metadata"]["continuity_anchor"]["state"] == "unbound"
    assert handlers.project_service.project_store.get_project(project["project_id"]).reference_assets[0].status.value == "inactive"
    assert context["selected_output_assets"] == []
    assert context["metadata"]["unselected_candidates_excluded"] is True


def test_rejected_output_adds_negative_context() -> None:
    handlers = V3ProductRouteHandlers()
    install_offline_pixel_provider(handlers.service)
    project = handlers.post_projects({"user_goal": "Create a warm product style visual"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Generate visual"})
    generated = handlers.post_project_job_generate(project["project_id"], job["job_id"], {"quality_mode": "standard"})
    selected = handlers.post_project_job_select(
        project["project_id"],
        generated["job_id"],
        {"selected_candidate_id": generated["candidates"][0]["candidate_id"]},
    )
    output_id = selected["project"]["selected_output_refs"][0]["output_id"]

    rejected = handlers.post_project_output_reject(
        project["project_id"],
        output_id,
        {"plain_text": "不要暗色背景，保持明亮干净", "reason_tags": ["dark_background"]},
    )
    context = handlers.get_project_context(project["project_id"])

    assert rejected["project"]["selected_output_states"][0]["selection_state"] == "rejected"
    assert rejected["feedback"]["feedback_type"] == "avoid_direction"
    assert "不要暗色背景" in context["negative_direction_notes"][0]
    assert context["selected_output_assets"] == []


def test_unselected_candidate_does_not_enter_context() -> None:
    handlers = V3ProductRouteHandlers()
    install_offline_pixel_provider(handlers.service)
    project = handlers.post_projects({"user_goal": "Create a minimal event poster"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Generate options"})
    generated = handlers.post_project_job_generate(project["project_id"], job["job_id"], {"quality_mode": "standard"})

    context = handlers.get_project_context(project["project_id"])

    assert generated["candidates"]
    assert context["selected_output_assets"] == []
    assert context["selected_reference_assets"] == []
    assert context["metadata"]["unselected_candidates_excluded"] is True


def test_project_job_creation_reads_enriched_project_context(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    reference_asset_id = _ready_upload(handlers, tmp_path, role="style_reference", filename="mood.png")
    project = handlers.post_projects({"user_goal": "Create a bright summer campaign"})["project"]
    reference = handlers.post_project_reference(
        project["project_id"],
        {
            "asset_ref_id": reference_asset_id,
            "source_type": "uploaded",
            "label": "Mood board",
            "use_policy": "mood",
        },
    )["reference"]
    handlers.post_project_feedback(
        project["project_id"],
        {"feedback_type": "avoid_direction", "plain_text": "避免拥挤背景", "reason_tags": ["clutter"]},
    )

    job = handlers.post_project_job(project["project_id"], {"user_input": "继续同风格做封面", "uploaded_asset_ids": [reference_asset_id]})
    status = handlers.get_job(job["job_id"])

    job_record = handlers.service.get_job_record(job["job_id"])
    project_context = job_record.request.metadata["project_context_snapshot"]
    assert project_context["uploaded_reference_assets"][0]["reference_id"] == reference["reference_id"]
    assert "避免拥挤背景" in project_context["negative_direction_notes"][0]
    assert project_context["continuation_instruction"] == "继续同风格做封面"


def test_project_timeline_uses_plain_language_events(tmp_path) -> None:
    handlers = V3ProductRouteHandlers()
    reference_asset_id = _ready_upload(handlers, tmp_path, role="style_reference", filename="clean-style.png")
    project = handlers.post_projects({"user_goal": "Create a clean poster"})["project"]
    handlers.post_project_reference(
        project["project_id"],
        {"asset_ref_id": reference_asset_id, "source_type": "uploaded", "label": "Clean style"},
    )
    handlers.post_project_feedback(
        project["project_id"],
        {"feedback_type": "note", "plain_text": "希望整体更清爽", "reason_tags": []},
    )

    timeline = handlers.get_project_timeline(project["project_id"])
    visible_text = " ".join(f"{item['title']} {item['summary']}" for item in timeline["items"])

    assert "provider" not in visible_text.lower()
    assert "job id" not in visible_text.lower()
    assert "manifest" not in visible_text.lower()
    assert any(item["item_type"] == "reference_uploaded" for item in timeline["items"])
    assert any(item["item_type"] == "note_added" for item in timeline["items"])


def test_brand_memory_proposal_does_not_write_brand(tmp_path) -> None:
    handlers, brand_service = _project_handlers_with_brand_store(tmp_path)
    reference_asset_id = _ready_upload(handlers, tmp_path, role="style_reference", filename="cafe-style.png")
    project = handlers.post_projects({"user_goal": "Create a bright cafe poster", "title": "Cafe Style"})["project"]
    handlers.post_project_reference(
        project["project_id"],
        {"asset_ref_id": reference_asset_id, "source_type": "uploaded", "label": "Cafe style"},
    )

    proposal = handlers.post_project_brand_memory_proposal(project["project_id"], {"mode": "create"})

    assert proposal["proposal"]["project_id"] == project["project_id"]
    assert proposal["proposal"]["reference_asset_ids"] == [reference_asset_id]
    assert proposal["metadata"]["brand_memory_written"] is False
    assert brand_service.store.list_brand_ids() == []


def test_brand_memory_confirm_creates_new_brand(tmp_path) -> None:
    handlers, brand_service = _project_handlers_with_brand_store(tmp_path)
    reference_asset_id = _ready_upload(handlers, tmp_path, role="style_reference", filename="clean-drink.png")
    project = handlers.post_projects({"user_goal": "Create a clean beverage campaign", "title": "Clean Drink"})["project"]
    handlers.post_project_reference(project["project_id"], {"asset_ref_id": reference_asset_id, "source_type": "uploaded"})
    proposal = handlers.post_project_brand_memory_proposal(project["project_id"], {"mode": "create"})["proposal"]

    confirmed = handlers.post_project_brand_memory_confirm(
        project["project_id"],
        {
            "proposal_id": proposal["proposal_id"],
            "edited_brand_name": "Clean Drink Brand",
            "edited_style_summary": "Bright clean drink visuals",
            "edited_keep_notes": ["bright natural light", "clear product focus"],
            "edited_avoid_notes": ["dark clutter"],
            "edited_usage_scenes": ["social cover"],
        },
    )

    brand = brand_service.load_profile(confirmed["brand_id"])
    timeline = handlers.get_project_timeline(project["project_id"])
    assert confirmed["memory_update_applied"] is True
    assert brand is not None
    assert brand.brand_name == "Clean Drink Brand"
    assert "Bright clean drink visuals" in brand.visual_tone
    assert reference_asset_id in brand.successful_asset_ids
    assert "dark clutter" in brand.rejected_style_tags
    assert timeline["items"][-1]["item_type"] == "brand_memory_confirmed"


def test_brand_memory_confirm_appends_existing_brand(tmp_path) -> None:
    handlers, brand_service = _project_handlers_with_brand_store(tmp_path)
    reference_asset_id = _ready_upload(handlers, tmp_path, role="style_reference", filename="launch-style.png")
    handlers.post_brands(
        {
            "brand_id": "brand_existing_doc40",
            "brand_name": "Existing Brand",
            "visual_tone": ["existing tone"],
            "color_palette": ["#ffffff"],
        }
    )
    project = handlers.post_projects({"user_goal": "Continue a premium launch style"})["project"]
    handlers.post_project_reference(project["project_id"], {"asset_ref_id": reference_asset_id, "source_type": "uploaded"})
    proposal = handlers.post_project_brand_memory_proposal(
        project["project_id"],
        {"mode": "append", "target_brand_id": "brand_existing_doc40"},
    )["proposal"]

    handlers.post_project_brand_memory_confirm(
        project["project_id"],
        {
            "proposal_id": proposal["proposal_id"],
            "edited_brand_name": "Existing Brand",
            "edited_style_summary": "Premium launch direction",
            "edited_keep_notes": ["premium spacing"],
            "edited_avoid_notes": ["cheap props"],
            "edited_usage_scenes": ["launch poster"],
        },
    )

    brand = brand_service.load_profile("brand_existing_doc40")
    assert brand is not None
    assert "existing tone" in brand.visual_tone
    assert "Premium launch direction" in brand.visual_tone
    assert reference_asset_id in brand.successful_asset_ids
    assert "cheap props" in brand.rejected_style_tags


def test_unselected_outputs_excluded_from_brand_proposal(tmp_path) -> None:
    handlers, _brand_service = _project_handlers_with_brand_store(tmp_path)
    install_offline_pixel_provider(handlers.service)
    reference_asset_id = _ready_upload(handlers, tmp_path, role="style_reference", filename="active-style.png")
    project = handlers.post_projects({"user_goal": "Create a minimal project style"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Generate options"})
    generated = handlers.post_project_job_generate(project["project_id"], job["job_id"], {"quality_mode": "standard"})
    selected = handlers.post_project_job_select(
        project["project_id"],
        generated["job_id"],
        {"selected_candidate_id": generated["candidates"][0]["candidate_id"]},
    )
    output_id = selected["project"]["selected_output_refs"][0]["output_id"]
    handlers.post_project_output_unselect(project["project_id"], output_id, {})
    handlers.post_project_reference(project["project_id"], {"asset_ref_id": reference_asset_id, "source_type": "uploaded"})

    proposal = handlers.post_project_brand_memory_proposal(project["project_id"], {"mode": "create"})["proposal"]

    assert output_id not in proposal["reference_output_ids"]
    assert proposal["reference_asset_ids"] == [reference_asset_id]


def test_rejected_feedback_enters_avoid_notes_only_after_confirmation(tmp_path) -> None:
    handlers, brand_service = _project_handlers_with_brand_store(tmp_path)
    reference_asset_id = _ready_upload(handlers, tmp_path, role="style_reference", filename="clean-campaign.png")
    project = handlers.post_projects({"user_goal": "Create a clean campaign"})["project"]
    handlers.post_project_reference(project["project_id"], {"asset_ref_id": reference_asset_id, "source_type": "uploaded"})
    handlers.post_project_feedback(
        project["project_id"],
        {"feedback_type": "avoid_direction", "plain_text": "avoid dark clutter"},
    )

    proposal = handlers.post_project_brand_memory_proposal(project["project_id"], {"mode": "create"})["proposal"]
    assert "avoid dark clutter" in proposal["avoid_notes"]
    assert brand_service.store.list_brand_ids() == []

    confirmed = handlers.post_project_brand_memory_confirm(
        project["project_id"],
        {
            "proposal_id": proposal["proposal_id"],
            "edited_brand_name": "Clean Campaign Brand",
            "edited_style_summary": "Clean campaign style",
            "edited_keep_notes": ["clean spacing"],
            "edited_avoid_notes": proposal["avoid_notes"],
            "edited_usage_scenes": ["campaign poster"],
        },
    )

    brand = brand_service.load_profile(confirmed["brand_id"])
    assert brand is not None
    assert "avoid dark clutter" in brand.rejected_style_tags


def test_project_outputs_append_across_jobs_and_delete_hides_only_selected_image(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create a clean social campaign", "title": "Clean Campaign"})[
        "project"
    ]
    first_job = handlers.post_project_job(project["project_id"], {"user_input": "Create the first cover"})
    first_record = _save_project_output(
        handlers,
        job_id=first_job["job_id"],
        candidate_id="candidate_first_output",
        asset_id="asset_first_output",
        prompt="clean summer cover, bright product lighting",
    )
    second_job = handlers.post_project_job(project["project_id"], {"user_input": "Continue with a matching story image"})
    second_record = _save_project_output(
        handlers,
        job_id=second_job["job_id"],
        candidate_id="candidate_second_output",
        asset_id="asset_second_output",
        prompt="matching summer story image, same clean style",
    )

    detail_outputs = handlers.get_project(project["project_id"])["metadata"]["project_outputs"]
    history_outputs = handlers.get_project_outputs(limit=10)["items"]
    detail_ids = {item["output_id"] for item in detail_outputs}
    history_ids = {item["output_id"] for item in history_outputs if item["project_id"] == project["project_id"]}

    assert first_record.output_id in detail_ids
    assert second_record.output_id in detail_ids
    assert first_record.output_id in history_ids
    assert second_record.output_id in history_ids

    removed = handlers.post_project_output_unselect(project["project_id"], first_record.output_id, {})
    visible_ids_after_delete = {item["output_id"] for item in removed["metadata"]["project_outputs"]}
    history_ids_after_delete = {
        item["output_id"]
        for item in handlers.get_project_outputs(limit=10)["items"]
        if item["project_id"] == project["project_id"]
    }
    state_map = {item["output_id"]: item["selection_state"] for item in removed["project"]["selected_output_states"]}

    assert first_record.output_id not in visible_ids_after_delete
    assert second_record.output_id in visible_ids_after_delete
    assert first_record.output_id not in history_ids_after_delete
    assert second_record.output_id in history_ids_after_delete
    assert state_map[first_record.output_id] == "unselected"


def test_project_outputs_preserve_project_linked_history_when_batch_lookup_fails(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create a legacy project history"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create a legacy image"})
    record = _save_project_output(
        handlers,
        job_id=job["job_id"],
        candidate_id="candidate_legacy_project_link",
        asset_id="asset_legacy_project_link",
        metadata_override={"project_id": project["project_id"]},
    )

    stored_project = handlers.project_service.project_store.get_project(project["project_id"])
    stored_project.job_ids = []
    handlers.project_service.project_store.save_project(stored_project)

    original_output_store = handlers.service.output_store

    class BatchUnavailableOutputStore:
        def __getattr__(self, name):
            return getattr(original_output_store, name)

        def list_by_project_and_jobs(self, *_args, **_kwargs):
            raise OSError("synthetic batch catalog failure")

    handlers.service.output_store = BatchUnavailableOutputStore()
    payload = handlers.get_project_outputs(
        project_id=project["project_id"],
        limit=10,
        compact=True,
    )

    visible_ids = {
        item["output_id"]
        for key in ("items", "review_items", "history_items")
        for item in payload[key]
    }
    assert record.output_id in visible_ids, payload


def test_project_outputs_merge_project_linked_and_job_only_history_when_batch_lookup_fails(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create a mixed legacy project history"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create a legacy image"})
    project_linked = _save_project_output(
        handlers,
        job_id=job["job_id"],
        candidate_id="candidate_mixed_project_link",
        asset_id="asset_mixed_project_link",
        metadata_override={"project_id": project["project_id"]},
    )
    job_only = _save_project_output(
        handlers,
        job_id=job["job_id"],
        candidate_id="candidate_mixed_job_only",
        asset_id="asset_mixed_job_only",
    )

    original_output_store = handlers.service.output_store

    class BatchUnavailableOutputStore:
        def __getattr__(self, name):
            return getattr(original_output_store, name)

        def list_by_project_and_jobs(self, *_args, **_kwargs):
            raise OSError("synthetic batch catalog failure")

    handlers.service.output_store = BatchUnavailableOutputStore()
    payload = handlers.get_project_outputs(
        project_id=project["project_id"],
        limit=10,
        compact=True,
    )

    visible_ids = {
        item["output_id"]
        for key in ("items", "review_items", "history_items")
        for item in payload[key]
    }
    assert project_linked.output_id in visible_ids, payload
    assert job_only.output_id in visible_ids, payload


def test_doc73_auto_anchor_is_publicly_rebindable_and_excluded_from_review(tmp_path, monkeypatch) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects(
        {"user_goal": "Create a two-image realistic adult portrait set"}
    )["project"]
    job = handlers.post_project_job(
        project["project_id"],
        {
            "user_input": "Create two same-person portraits with natural daylight",
            "metadata": {"requested_image_count": 2},
        },
    )
    batch_digest = "a" * 64
    anchor_metadata = {
        "project_id": project["project_id"],
        "doc73_batch_plan_digest": batch_digest,
        "auto_batch_identity_anchor_policy": {"enabled": True},
    }
    skeleton = issue_doc73_auto_identity_anchor_source_skeleton(
        anchor_metadata,
        job_id=job["job_id"],
        project_id=project["project_id"],
        asset_id="asset_auto_anchor",
        plan_position=0,
        output_index=1,
        candidate_id="candidate_auto_anchor",
    )
    assert skeleton
    anchor = handlers.service.output_store.save_base64_output(
        job_id=job["job_id"],
        candidate_id="candidate_auto_anchor",
        asset_id="asset_auto_anchor",
        provider="test_provider",
        model="test-model",
        encoded_image=_png_base64(),
        metadata={
            **anchor_metadata,
            DOC73_AUTO_IDENTITY_ANCHOR_SKELETON_KEY: skeleton,
        },
    )
    assert DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY in anchor.metadata

    original_get_job = handlers.service.get_job
    base_status = original_get_job(job["job_id"])
    review_status = base_status.model_copy(
        update={
            "status": ProductJobStatusValue.GENERATED,
            "metadata": {
                **dict(base_status.metadata or {}),
                "post_generation_review": {
                    "inspections": [
                        {
                            "output_id": anchor.output_id,
                            "mode": "hybrid",
                            "status": "manual_review",
                            "verification_state": "unverified",
                        }
                    ]
                },
                "final_delivery": {
                    "final_delivery_status": "withheld_manual_confirmation",
                    "automatic_delivery_available": False,
                    "manual_confirmation_required": True,
                    "delivery_gate_applies": True,
                },
            },
        }
    )
    monkeypatch.setattr(
        handlers.service,
        "get_job",
        lambda target_job_id: review_status
        if target_job_id == job["job_id"]
        else original_get_job(target_job_id),
    )
    original_read_snapshot = _override_job_read_snapshot_status(
        handlers, job["job_id"], review_status, monkeypatch
    )

    detail=handlers.get_project(project["project_id"])
    assert "doc73_auto_identity_anchor" not in detail["project"]["metadata"]
    assert detail["project"]["metadata"]["continuity_anchor"]["active_continuity_anchor"] is None
    review=handlers.get_project_outputs(project_id=project["project_id"])
    assert anchor.output_id in {item["output_id"] for item in review["review_items"]}
    with pytest.raises(ValueError):
        handlers.project_service.bind_continuity_anchor(project["project_id"],{
            "output_id":anchor.output_id,"expected_job_id":job["job_id"],
            "expected_version":detail["project"]["metadata"]["continuity_anchor"]["version"],"confirm_binding":True})
    monkeypatch.setattr(handlers.service,"get_job",original_get_job)
    monkeypatch.setattr(handlers.service, "get_job_read_snapshot", original_read_snapshot)
    certify_output(handlers.service,anchor)
    before=handlers.project_service.get_continuity_anchor(project["project_id"])
    bound=handlers.project_service.bind_continuity_anchor(project["project_id"],{
        "output_id":anchor.output_id,"expected_job_id":job["job_id"],"expected_version":before["version"],"confirm_binding":True})
    assert bound["active_continuity_anchor"]["output_id"]==anchor.output_id
    unbound=handlers.project_service.unbind_continuity_anchor(project["project_id"],{"expected_version":bound["version"],"confirm_unbind":True})
    handlers.project_service.project_store.append_private_record(project["project_id"],"doc73_auto_identity_anchor_controls_v1",{
        "schema_version":"doc73_auto_identity_anchor_control_v1","project_id":project["project_id"],
        "job_id":job["job_id"],"output_id":anchor.output_id,"state":"bound","changed_at":"tampered","unexpected":True})
    assert handlers.project_service.get_continuity_anchor(project["project_id"]) == unbound
    assert unbound["state"]=="unbound" and unbound["auto_enabled"] is False


def test_project_outputs_separate_rejected_pixels_from_formal_delivery(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create a clean campaign", "title": "Review Boundary"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create one campaign image"})
    rejected = _save_project_output(
        handlers,
        job_id=job["job_id"],
        candidate_id="candidate_rejected_review",
        asset_id="asset_rejected_review",
        metadata_override={
            "visual_retry_reason_codes": ["exhausted_refine_budget", "reject_recommendation"],
        },
    )

    payload = handlers.get_project_outputs(project_id=project["project_id"], limit=10, compact=True)

    assert payload["items"] == []
    assert [item["output_id"] for item in payload["review_items"]] == [rejected.output_id]
    assert payload["review_items"][0]["review_only"] is True
    assert "自动精修次数已用完" in payload["review_items"][0]["review_reason"]
    summary = handlers.get_projects(limit=10)["projects"][0]
    assert summary["latest_thumbnail_urls"] == []
    assert summary["visible_output_count"] == 0


def test_project_outputs_keep_home_delivery_and_review_pixels_separate(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create a two-image campaign", "title": "Delivery Split"})["project"]
    good_job = handlers.post_project_job(project["project_id"], {"user_input": "Create the approved campaign image"})
    good = _save_project_output(
        handlers,
        job_id=good_job["job_id"],
        candidate_id="candidate_formal_delivery",
        asset_id="asset_formal_delivery",
    )
    rejected_job = handlers.post_project_job(project["project_id"], {"user_input": "Create the rejected campaign image"})
    rejected = _save_project_output(
        handlers,
        job_id=rejected_job["job_id"],
        candidate_id="candidate_review_only",
        asset_id="asset_review_only",
        metadata_override={
            "visual_retry_reason_codes": ["exhausted_refine_budget", "reject_recommendation"],
        },
    )

    payload = handlers.get_project_outputs(limit=10, compact=True)
    project_items = [item for item in payload["items"] if item["project_id"] == project["project_id"]]
    project_reviews = [item for item in payload["review_items"] if item["project_id"] == project["project_id"]]
    summary = next(item for item in handlers.get_projects(limit=10)["projects"] if item["project_id"] == project["project_id"])

    assert [item["output_id"] for item in project_items] == [good.output_id]
    assert [item["output_id"] for item in project_reviews] == [rejected.output_id]
    assert summary["latest_thumbnail_urls"] == [good.thumbnail_url]


def test_project_summary_reuses_the_loaded_project_for_its_anchor(tmp_path, monkeypatch) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create a clean campaign"})["project"]
    project_store = handlers.project_service.project_store
    original_get_project = project_store.get_project
    reads = 0

    def one_project_read(project_id):
        nonlocal reads
        reads += 1
        return original_get_project(project_id) if reads == 1 else None

    monkeypatch.setattr(project_store, "get_project", one_project_read)
    response = handlers.get_project(project["project_id"], view="summary")

    assert response["project"]["project_id"] == project["project_id"]
    assert reads == 1


def test_project_outputs_expose_terminal_withheld_pixels_only_in_review_items(tmp_path, monkeypatch) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create a reviewed professional set"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create a professional set"})
    withheld = _save_project_output(
        handlers,
        job_id=job["job_id"],
        candidate_id="candidate_withheld_review",
        asset_id="asset_withheld_review",
    )
    original_get_job = handlers.service.get_job
    base_status = original_get_job(job["job_id"])
    withheld_status = base_status.model_copy(
        update={
            "status": ProductJobStatusValue.GENERATED,
            "metadata": {
                **dict(base_status.metadata or {}),
                "specialized_execution_summary": {"final_delivery_withheld": True},
                "post_generation_review": {
                    "inspections": [
                        {
                            "output_id": withheld.output_id,
                            "mode": "hybrid",
                            "status": "manual_review",
                            "verification_state": "verified",
                        }
                    ]
                },
                "final_delivery": {
                    "final_delivery_status": "withheld_manual_confirmation",
                    "automatic_delivery_available": False,
                    "manual_confirmation_required": True,
                    "delivery_gate_applies": True,
                },
            },
        }
    )
    monkeypatch.setattr(
        handlers.service,
        "get_job",
        lambda target_job_id: withheld_status if target_job_id == job["job_id"] else original_get_job(target_job_id),
    )
    _override_job_read_snapshot_status(handlers, job["job_id"], withheld_status, monkeypatch)

    payload = handlers.get_project_outputs(project_id=project["project_id"], limit=10, compact=True)

    assert payload["items"] == []
    assert [item["output_id"] for item in payload["review_items"]] == [withheld.output_id]
    assert payload["review_items"][0]["review_only"] is True
    assert payload["review_items"][0]["certification_state"] == "manual_confirmation_required"


def test_full_project_detail_delivers_legacy_job_output_beyond_home_sentinel(tmp_path, monkeypatch) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create a reviewed image"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create a reviewed image"})
    eligible = _save_project_output(
        handlers,
        job_id=job["job_id"],
        candidate_id="candidate_legacy_eligible",
        asset_id="asset_legacy_eligible",
        metadata_override={"project_id": project["project_id"]},
    )
    eligible_dir = Path(eligible.file_path).parent
    eligible_path = eligible_dir / "output.json"
    eligible_payload = json.loads(eligible_path.read_text(encoding="utf-8"))
    eligible_payload["created_at"] = "2025-01-01T00:00:00+00:00"
    eligible_payload["metadata"].pop("project_id", None)
    eligible_path.write_text(json.dumps(eligible_payload), encoding="utf-8")

    # Fill the bounded home window with newer, non-reviewed outputs. The only
    # eligible result is an older declared-Job-only record beyond row 4097.
    for index in range(4097):
        output_id = f"v3_output_{index + 1:020x}"
        output_dir = handlers.service.output_store.storage_root / output_id
        shutil.copytree(eligible_dir, output_dir)
        payload_record = dict(eligible_payload)
        payload_record["output_id"] = output_id
        payload_record["candidate_id"] = f"candidate_filler_{index}"
        payload_record["asset_id"] = f"asset_filler_{index}"
        payload_record["created_at"] = f"2026-10-08T00:{index // 60:02d}:{index % 60:02d}+00:00"
        payload_record["metadata"] = {
            **eligible_payload["metadata"],
            "project_id": project["project_id"],
        }
        for path_key in ("file_path", "preview_path", "thumbnail_path"):
            if payload_record.get(path_key):
                payload_record[path_key] = str(output_dir / Path(payload_record[path_key]).name)
        (output_dir / "output.json").write_text(json.dumps(payload_record), encoding="utf-8")

    base_status = handlers.service.get_job(job["job_id"])
    reviewed_status = base_status.model_copy(
        update={
            "status": ProductJobStatusValue.GENERATED,
            "metadata": {
                **dict(base_status.metadata or {}),
                "post_generation_review": {
                    "recommended_output_ids": [eligible.output_id],
                    "inspections": [{
                        "output_id": eligible.output_id,
                        "mode": "hybrid",
                        "status": "pass",
                        "verification_state": "verified",
                    }],
                },
                "final_delivery": {
                    "final_delivery_status": "ready",
                    "automatic_delivery_available": True,
                    "manual_confirmation_required": False,
                    "delivery_gate_applies": True,
                },
            },
        }
    )
    _override_job_read_snapshot_status(handlers, job["job_id"], reviewed_status, monkeypatch)

    payload = handlers.get_project_outputs(project_id=project["project_id"], limit=10, compact=True)

    assert [item["output_id"] for item in payload["items"]] == [eligible.output_id]


def test_project_outputs_mark_retry_superseded_and_final_delivery_group(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create four portrait alternatives", "title": "Portrait Batch"})[
        "project"
    ]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create 4 matching portraits"})

    original_ids = _save_project_output_batch(
        handlers,
        job_id=job["job_id"],
        attempt=0,
        count=4,
        prefix="original",
    )
    retry_ids = _save_project_output_batch(
        handlers,
        job_id=job["job_id"],
        attempt=1,
        count=4,
        prefix="retry",
    )

    outputs = [
        item
        for item in handlers.get_project_outputs(limit=20, compact=True)["items"]
        if item["project_id"] == project["project_id"]
    ]
    final_outputs = [item for item in outputs if item["delivery_state"] == "final_delivery"]
    superseded_outputs = [item for item in outputs if item["delivery_state"] == "superseded"]

    # The project board is delivery-only.  Superseded retry attempts remain
    # append-only in the output store/audit metadata, not on the user board.
    assert len(outputs) == 4
    assert {item["output_id"] for item in final_outputs} == set(retry_ids)
    assert superseded_outputs == []
    assert {item["metadata"]["delivery_requested_image_count"] for item in outputs} == {4}
    assert all(item["metadata"]["delivery_final_attempt_index"] == 1 for item in outputs)
    assert all(item["metadata"]["retry_superseded"] is False for item in final_outputs)


def test_project_outputs_use_job_review_final_ids_over_stale_record_preference(tmp_path, monkeypatch) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create two reviewed portraits", "title": "Canonical Review"})[
        "project"
    ]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create two matching portraits"})
    original_ids = _save_project_output_batch(
        handlers,
        job_id=job["job_id"],
        attempt=0,
        count=2,
        prefix="stale_preference",
    )
    retry_ids = _save_project_output_batch(
        handlers,
        job_id=job["job_id"],
        attempt=1,
        count=2,
        prefix="canonical_review",
    )
    for output_id in original_ids:
        handlers.service.output_store.update_metadata(output_id, {"delivery_preferred_output": True})

    original_get_job = handlers.service.get_job
    base_status = original_get_job(job["job_id"])
    reviewed_status = base_status.model_copy(
        update={
            "status": ProductJobStatusValue.GENERATED,
            "metadata": {
                **dict(base_status.metadata or {}),
                "post_generation_review": {
                    "recommended_output_ids": retry_ids,
                    "inspections": [
                        {
                            "output_id": output_id,
                            "mode": "hybrid",
                            "status": "pass",
                            "verification_state": "verified",
                        }
                        for output_id in retry_ids
                    ],
                },
                "final_delivery": {
                    "final_delivery_status": "ready",
                    "automatic_delivery_available": True,
                    "manual_confirmation_required": False,
                    "delivery_gate_applies": True,
                },
            },
        }
    )
    monkeypatch.setattr(
        handlers.service,
        "get_job",
        lambda target_job_id: reviewed_status if target_job_id == job["job_id"] else original_get_job(target_job_id),
    )
    _override_job_read_snapshot_status(handlers, job["job_id"], reviewed_status, monkeypatch)

    payload = handlers.get_project_outputs(project_id=project["project_id"], limit=20, compact=True)
    visible_ids = {item["output_id"] for item in payload["items"]}
    review_ids = {item["output_id"] for item in payload["review_items"]}

    assert visible_ids == set(retry_ids)
    assert not visible_ids.intersection(original_ids)
    assert set(original_ids).issubset(review_ids)


def test_project_outputs_keep_canonical_mixed_attempt_winners_and_selected_anchor(tmp_path, monkeypatch) -> None:
    runtime = ScenarioRuntime(llm_brain_adapter=V3LLMBrainAdapter(provider=EcommerceRemoteBrainTestProvider()))
    product_service = V3ProductApiService(
        scenario_runtime=runtime,
        brand_profile_service=BrandProfileService(BrandProfileStore(tmp_path / "brand_memory")),
        output_store=V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs"),
    )
    product_service.asset_store = V3UploadedAssetStore(storage_root=tmp_path / "v3_uploads")
    handlers = V3ProductRouteHandlers(
        service=product_service,
        project_store=PersistentProjectStore(tmp_path / "v3_projects"),
    )
    project = handlers.post_projects({"user_goal": "Create a four-image portrait set"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create four matching portraits"})
    original_ids = _save_project_output_batch(
        handlers,
        job_id=job["job_id"],
        attempt=0,
        count=4,
        prefix="original_mixed_winners",
    )
    retry_ids = _save_project_output_batch(
        handlers,
        job_id=job["job_id"],
        attempt=1,
        count=4,
        prefix="retry_mixed_winners",
    )
    # The shared review can retain the successful hero and alternate-angle
    # images from attempt 0 while choosing detail/context images from retry 1.
    final_ids = [original_ids[0], original_ids[2], retry_ids[1], retry_ids[3]]
    original_get_job = handlers.service.get_job
    base_status = original_get_job(job["job_id"])
    reviewed_status = base_status.model_copy(
        update={
            "status": ProductJobStatusValue.GENERATED,
            "metadata": {
                **dict(base_status.metadata or {}),
                "post_generation_review": {
                    "recommended_output_ids": final_ids,
                    "inspections": [
                        {
                            "output_id": output_id,
                            "mode": "hybrid",
                            "status": "pass",
                            "verification_state": "verified",
                        }
                        for output_id in final_ids
                    ],
                },
                "final_delivery": {
                    "final_delivery_status": "ready",
                    "automatic_delivery_available": True,
                    "manual_confirmation_required": False,
                    "delivery_gate_applies": True,
                    "final_delivery_output_count": 4,
                },
            },
        }
    )
    monkeypatch.setattr(
        handlers.service,
        "get_job",
        lambda target_job_id: reviewed_status if target_job_id == job["job_id"] else original_get_job(target_job_id),
    )
    _override_job_read_snapshot_status(handlers, job["job_id"], reviewed_status, monkeypatch)
    # The original hero is also the project continuity anchor. It must stay on
    # the final result board even though anchors are omitted from review-only
    # history to avoid presenting the same image twice.
    monkeypatch.setattr(
        handlers.project_service,
        "_continuity_state",
        lambda _project: {
            "project_id": project["project_id"],
            "version": "mixed-attempt-delivery-test",
            "state": "active",
            "auto_enabled": True,
            "active_continuity_anchor": {
                "binding_id": "mixed-attempt-anchor",
                "output_id": original_ids[0],
                "source_job_id": job["job_id"],
                "source_candidate_id": "original_mixed_winners_candidate_0",
                "source_asset_id": "original_mixed_winners_asset_0",
                "binding_mode": "selected_output",
            },
        },
    )

    payload = handlers.get_project_outputs(project_id=project["project_id"], limit=20, compact=True)
    visible_ids = {item["output_id"] for item in payload["items"]}
    review_ids = {item["output_id"] for item in payload["review_items"]}

    assert visible_ids == set(final_ids)
    assert original_ids[0] in visible_ids
    assert all(item["delivery_state"] == "final_delivery" for item in payload["items"])
    assert review_ids == (set(original_ids + retry_ids) - set(final_ids) - {original_ids[0]})


def test_project_outputs_keep_complete_original_when_retry_is_incomplete(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create four complete images", "title": "Incomplete Retry"})[
        "project"
    ]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create 4 complete images"})

    original_ids = _save_project_output_batch(
        handlers,
        job_id=job["job_id"],
        attempt=0,
        count=4,
        prefix="complete_original",
    )
    retry_record = _save_project_output(
        handlers,
        job_id=job["job_id"],
        candidate_id="incomplete_retry_candidate",
        asset_id="incomplete_retry_asset",
        metadata_override={
            "requested_image_count": 4,
            "visual_auto_retry_attempt": 1,
            "visual_retry_reason_codes": ["provider_partial_retry"],
        },
    )

    outputs = [
        item
        for item in handlers.get_project_outputs(limit=20, compact=True)["items"]
        if item["project_id"] == project["project_id"]
    ]
    final_outputs = [item for item in outputs if item["delivery_state"] == "final_delivery"]
    process_outputs = [item for item in outputs if item["delivery_state"] == "process_only"]

    assert {item["output_id"] for item in final_outputs} == set(original_ids)
    assert process_outputs == []
    assert all(item["metadata"]["delivery_final_attempt_index"] == 0 for item in outputs)


def test_doc95_project_outputs_honor_reviewed_original_over_worse_complete_retry(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create two reviewed portraits", "title": "Reviewed Batch"})[
        "project"
    ]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create two matching portraits"})
    original_ids = _save_project_output_batch(
        handlers,
        job_id=job["job_id"],
        attempt=0,
        count=2,
        prefix="reviewed_original",
    )
    retry_ids = _save_project_output_batch(
        handlers,
        job_id=job["job_id"],
        attempt=1,
        count=2,
        prefix="worse_retry",
    )
    for output_id in original_ids:
        handlers.service.output_store.update_metadata(output_id, {"delivery_preferred_output": True})
    for output_id in retry_ids:
        handlers.service.output_store.update_metadata(output_id, {"delivery_preferred_output": False})

    outputs = [
        item
        for item in handlers.get_project_outputs(limit=20, compact=True)["items"]
        if item["project_id"] == project["project_id"]
    ]
    final_ids = {item["output_id"] for item in outputs if item["delivery_state"] == "final_delivery"}
    superseded_ids = {item["output_id"] for item in outputs if item["delivery_state"] == "superseded"}

    assert final_ids == set(original_ids)
    assert superseded_ids == set()
    assert all(item["metadata"]["reviewed_best_attempt"] is True for item in outputs)


def test_project_output_history_is_scoped_by_account_owner(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    first_project = handlers.post_projects(
        {
            "user_goal": "Create account one campaign",
            "title": "Account One",
            "metadata": {"veyra_user_id": 101},
        }
    )["project"]
    second_project = handlers.post_projects(
        {
            "user_goal": "Create account two campaign",
            "title": "Account Two",
            "metadata": {"veyra_user_id": 202},
        }
    )["project"]
    first_job = handlers.post_project_job(
        first_project["project_id"],
        {
            "user_input": "Create first user image",
            "metadata": {"veyra_user_id": 202},
        },
    )
    second_job = handlers.post_project_job(second_project["project_id"], {"user_input": "Create second user image"})
    first_job_record = handlers.service.get_job_record(first_job["job_id"])
    second_job_record = handlers.service.get_job_record(second_job["job_id"])
    assert first_job_record.request.metadata["veyra_user_id"] == 101
    assert second_job_record.request.metadata["veyra_user_id"] == 202
    first_record = _save_project_output(
        handlers,
        job_id=first_job["job_id"],
        candidate_id="candidate_owner_one",
        asset_id="asset_owner_one",
        owner_user_id=101,
    )
    second_record = _save_project_output(
        handlers,
        job_id=second_job["job_id"],
        candidate_id="candidate_owner_two",
        asset_id="asset_owner_two",
        owner_user_id=202,
    )

    first_projects = handlers.get_projects(limit=10, owner_user_id=101)["projects"]
    first_outputs = handlers.get_project_outputs(limit=10, owner_user_id=101)["items"]
    second_outputs = handlers.get_project_outputs(limit=10, owner_user_id=202)["items"]

    assert [item["project_id"] for item in first_projects] == [first_project["project_id"]]
    assert {item["output_id"] for item in first_outputs} == {first_record.output_id}
    assert {item["output_id"] for item in second_outputs} == {second_record.output_id}


def test_project_timeline_reconciles_outputs_written_after_background_disconnect(tmp_path, monkeypatch) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects(
        {
            "user_goal": "Generate a marketplace product suite",
            "title": "Recovered product suite",
            "primary_template_id": "ecommerce_template",
        }
    )["project"]
    job_id = "job-disconnected-output-recovery"
    stored_project = handlers.project_service._require_project(project["project_id"])
    stored_project.job_ids.append(job_id)
    handlers.project_service.project_store.save_project(stored_project)
    record = _save_project_output(
        handlers,
        job_id=job_id,
        candidate_id="candidate_recovered_1",
        asset_id="asset_recovered_1",
        prompt="clean marketplace product image",
    )

    output_store = handlers.service.output_store
    batch_reads = 0
    job_scoped_reads = 0
    original_batch_read = output_store.list_by_project_and_jobs
    original_job_read = output_store.list_by_job

    def counted_batch_read(*args, **kwargs):
        nonlocal batch_reads
        batch_reads += 1
        return original_batch_read(*args, **kwargs)

    def counted_job_read(*args, **kwargs):
        nonlocal job_scoped_reads
        job_scoped_reads += 1
        return original_job_read(*args, **kwargs)

    monkeypatch.setattr(output_store, "list_by_project_and_jobs", counted_batch_read)
    monkeypatch.setattr(output_store, "list_by_job", counted_job_read)

    timeline = handlers.get_project_timeline(project["project_id"])
    generated_items = [
        item for item in timeline["items"] if item["item_type"] == "job_generated" and item["job_id"] == job_id
    ]
    review_items = [
        item for item in timeline["items"] if item["item_type"] == "visual_review" and item["job_id"] == job_id
    ]
    outputs = timeline["metadata"]["project_outputs"]

    assert generated_items == []
    assert review_items == []
    assert outputs == []
    assert batch_reads == 1
    assert job_scoped_reads == 0
    recovery_outputs = handlers.get_project_outputs(project_id=project["project_id"])
    assert recovery_outputs["items"] == []
    assert [item["output_id"] for item in recovery_outputs["review_items"]] == [record.output_id]
    assert recovery_outputs["review_items"][0]["review_only"] is True
    recovery_notes = [
        item
        for item in timeline["items"]
        if item["item_type"] == "note_added"
        and item["job_id"] == job_id
        and item["metadata"].get("output_store_restore_state") == "needs_recovery"
    ]
    assert len(recovery_notes) == 1
    assert recovery_notes[0]["metadata"]["review_only"] is True

    timeline_again = handlers.get_project_timeline(project["project_id"])
    generated_again = [
        item for item in timeline_again["items"] if item["item_type"] == "job_generated" and item["job_id"] == job_id
    ]
    review_again = [
        item for item in timeline_again["items"] if item["item_type"] == "visual_review" and item["job_id"] == job_id
    ]

    assert generated_again == []
    assert review_again == []
    recovery_notes_again = [
        item
        for item in timeline_again["items"]
        if item["item_type"] == "note_added"
        and item["job_id"] == job_id
        and item["metadata"].get("output_store_restore_state") == "needs_recovery"
    ]
    assert len(recovery_notes_again) == 1


def test_project_outputs_omit_private_prompt_metadata_in_all_modes(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects(
        {
            "user_goal": "Create compact history payload",
            "title": "Compact History",
        }
    )["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create a clean image"})
    record = _save_project_output(
        handlers,
        job_id=job["job_id"],
        candidate_id="candidate_compact",
        asset_id="asset_compact",
        prompt="very long provider prompt that should not be sent to the V3 home history",
    )

    full = handlers.get_project_outputs(limit=10, compact=False)["items"][0]
    compact = handlers.get_project_outputs(limit=10, compact=True)
    compact_item = compact["items"][0]

    assert full["output_id"] == record.output_id
    assert "final_provider_prompt" not in full["metadata"]
    assert "compiled_visual_direction" not in full["metadata"]
    assert compact["metadata"]["compact"] is True
    assert compact_item["output_id"] == record.output_id
    assert compact_item["thumbnail_url"]
    assert compact_item["preview_url"]
    assert "final_provider_prompt" not in compact_item["metadata"]
    assert "compiled_visual_direction" not in compact_item["metadata"]
    assert compact_item["metadata"]["compact"] is True


def test_project_outputs_project_safe_certified_review_projection(tmp_path, monkeypatch) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Create a verified project output"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create one verified image"})
    record = _save_project_output(
        handlers,
        job_id=job["job_id"],
        candidate_id="candidate_verified",
        asset_id="asset_verified",
    )
    original_get_job = handlers.service.get_job
    base_status = original_get_job(job["job_id"])
    reviewed_status = base_status.model_copy(
        update={
            "status": ProductJobStatusValue.GENERATED,
            "metadata": {
                **dict(base_status.metadata or {}),
                "post_generation_review": {
                    "inspections": [
                        {
                            "output_id": record.output_id,
                            "mode": "hybrid",
                            "status": "pass",
                            "verification_state": "verified",
                        }
                    ]
                },
                "final_delivery": {
                    "final_delivery_status": "ready",
                    "automatic_delivery_available": True,
                    "manual_confirmation_required": False,
                    "delivery_gate_applies": True,
                },
            },
        }
    )

    monkeypatch.setattr(
        handlers.service,
        "get_job",
        lambda target_job_id: reviewed_status if target_job_id == job["job_id"] else original_get_job(target_job_id),
    )
    _override_job_read_snapshot_status(handlers, job["job_id"], reviewed_status, monkeypatch)

    full = handlers.get_project_outputs(project_id=project["project_id"], limit=10, compact=False)["items"]
    compact = handlers.get_project_outputs(project_id=project["project_id"], limit=10, compact=True)["items"]

    assert len(full) == len(compact) == 1
    for item in [full[0], compact[0]]:
        assert item["review_mode"] == "hybrid"
        assert item["review_status"] == "pass"
        assert item["verification_state"] == "verified"
        assert item["certification_state"] == "certified"
        assert item["public_delivery_state"] == "ready"
        assert item["metadata"]["certification_state"] == "certified"
        assert "_final_delivery_recorded" not in item
        assert "_final_delivery_recorded" not in item["metadata"]
    assert "final_provider_prompt" not in compact[0]["metadata"]


def test_project_outputs_hide_modern_withheld_review_candidate(tmp_path, monkeypatch) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    project = handlers.post_projects({"user_goal": "Do not deliver an unconfirmed result"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create one image"})
    record = _save_project_output(
        handlers,
        job_id=job["job_id"],
        candidate_id="candidate_withheld",
        asset_id="asset_withheld",
    )
    original_get_job = handlers.service.get_job
    base_status = original_get_job(job["job_id"])
    withheld_status = base_status.model_copy(
        update={
            "status": ProductJobStatusValue.GENERATED,
            "metadata": {
                **dict(base_status.metadata or {}),
                "post_generation_review": {
                    "inspections": [
                        {
                            "output_id": record.output_id,
                            "mode": "hybrid",
                            "status": "manual_review",
                            "verification_state": "verified",
                        }
                    ]
                },
                "final_delivery": {
                    "final_delivery_status": "withheld_manual_confirmation",
                    "automatic_delivery_available": False,
                    "manual_confirmation_required": True,
                    "delivery_gate_applies": True,
                },
            },
        }
    )
    monkeypatch.setattr(
        handlers.service,
        "get_job",
        lambda target_job_id: withheld_status if target_job_id == job["job_id"] else original_get_job(target_job_id),
    )
    _override_job_read_snapshot_status(handlers, job["job_id"], withheld_status, monkeypatch)

    visible = handlers.get_project_outputs(project_id=project["project_id"], limit=10, compact=True)["items"]
    review_items = handlers.get_project_outputs(project_id=project["project_id"], limit=10, compact=True)["review_items"]
    stored = handlers.service.output_store.list_by_job(job["job_id"])

    assert visible == []
    assert [item["output_id"] for item in review_items] == [record.output_id]
    assert review_items[0]["review_only"] is True
    assert [item.output_id for item in stored] == [record.output_id]


def test_project_output_board_discloses_safe_shared_review_state() -> None:
    source = (Path(__file__).resolve().parents[2] / "src_skeleton" / "app" / "static" / "app.js").read_text(
        encoding="utf-8"
    )

    assert "function v3ProjectOutputReviewNotice(item)" in source
    assert "const reviewNotice = v3ProjectOutputReviewNotice(item);" in source
    assert "function v3StoredProjectReviewOutputItems(project = v3State.currentProject)" in source
    assert "const reviewItems = Array.isArray(payload.review_items) ? payload.review_items : [];" in source
    assert "return v3CanonicalFinalDelivery(item);" in source
    assert "真实像素审查已认证" in source
    assert "需要人工确认" in source

    mobile = (Path(__file__).resolve().parents[2] / "src_skeleton" / "app" / "mobile_static" / "mobile.js").read_text(
        encoding="utf-8"
    )
    assert "function mobileV3ReviewOutputsForProject(projectId)" in mobile
    assert "function mobileV3CanonicalFinalDelivery(item)" in mobile
    assert 'mobileV3OutputDeliveryState(item) !== "final_delivery"' in mobile
    assert "mobileV3MergeProjectOutputs(projectId, outputs, reviewOutputs, historyOutputs);" in mobile


def test_v3_template_catalog_rerenders_after_initial_loading_settles() -> None:
    """A refreshed V3 home must replace the catalog loading placeholder."""

    source = (Path(__file__).resolve().parents[2] / "src_skeleton" / "app" / "static" / "app.js").read_text(
        encoding="utf-8"
    )
    shell_start = source.index("async function initV3Shell")
    shell_end = source.index("\nfunction handleV3ScenarioClick", shell_start)
    shell = source[shell_start:shell_end]

    cleanup = shell[shell.index("} finally {"):]
    assert cleanup.index("v3State.projectsLoading = false;") < cleanup.index("renderV3HomeTemplateChooser();")


def test_v3_photography_generation_count_is_fixed_by_delivery_mode() -> None:
    """Photography modes own their deliverable count, not the generic range input."""

    source = (Path(__file__).resolve().parents[2] / "src_skeleton" / "app" / "static" / "app.js").read_text(
        encoding="utf-8"
    )
    helper_start = source.index("function v3FixedGenerationCountForSelectedScenario()")
    helper_end = source.index("\nfunction syncV3GenerationCountControl()", helper_start)
    helper = source[helper_start:helper_end]
    current_start = source.index("function v3CurrentGenerationSettings()")
    current_end = source.index("\nfunction v3AdvancedReferenceControlsPayload()", current_start)
    current = source[current_start:current_end]

    assert 'scenarioId !== "photography"' in helper
    assert 'v3State.selectedPreset === "professional_set" ? 3 : 1' in helper
    assert "const fixedCount = v3FixedGenerationCountForSelectedScenario();" in current
    assert "const count = fixedCount ??" in current
    assert "els.v3CountInput.disabled = fixedCount !== null;" in current


def test_v3_terminal_failure_never_uses_successful_image_ready_copy() -> None:
    """A no-pixel terminal run must not look like a ready image in the workspace."""

    source = (Path(__file__).resolve().parents[2] / "src_skeleton" / "app" / "static" / "app.js").read_text(
        encoding="utf-8"
    )
    renderer_start = source.index("function renderV3OutcomeItems(entries)")
    renderer_end = source.index("\nfunction v3ProgressElapsedLabel()", renderer_start)
    renderer = source[renderer_start:renderer_end]

    footnote_branch = renderer.index("els.v3SummaryFootnote.textContent = deliveryWithheld")
    withheld_copy = renderer.index("v3JobFinalDeliveryNotice(v3State.currentJob)", footnote_branch)
    success_copy = renderer.index("图片已准备好，下一步可以挑选满意方向。")
    no_delivery_copy = renderer.index("本次没有交付图片，项目记录已保留；不会自动重复提交。")

    assert footnote_branch < withheld_copy < no_delivery_copy < success_copy


def test_ownerless_v3_projects_and_outputs_are_hidden_from_authenticated_accounts(tmp_path) -> None:
    handlers = _project_handlers_with_output_store(tmp_path)
    public_project = handlers.post_projects(
        {
            "user_goal": "Create public V3 validation images",
            "title": "Public V3 Validation",
        }
    )["project"]
    private_project = handlers.post_projects(
        {
            "user_goal": "Create private account images",
            "title": "Private V3 Validation",
            "metadata": {"veyra_user_id": 202},
        }
    )["project"]
    public_job = handlers.post_project_job(public_project["project_id"], {"user_input": "Create shared image"})
    private_job = handlers.post_project_job(private_project["project_id"], {"user_input": "Create private image"})
    public_record = _save_project_output(
        handlers,
        job_id=public_job["job_id"],
        candidate_id="candidate_public",
        asset_id="asset_public",
        owner_user_id=None,
    )
    private_record = _save_project_output(
        handlers,
        job_id=private_job["job_id"],
        candidate_id="candidate_private",
        asset_id="asset_private",
        owner_user_id=202,
    )

    first_projects = {item["project_id"] for item in handlers.get_projects(limit=10, owner_user_id=101)["projects"]}
    first_outputs = {item["output_id"] for item in handlers.get_project_outputs(limit=10, owner_user_id=101)["items"]}
    second_projects = {item["project_id"] for item in handlers.get_projects(limit=10, owner_user_id=202)["projects"]}
    second_outputs = {item["output_id"] for item in handlers.get_project_outputs(limit=10, owner_user_id=202)["items"]}

    assert public_project["project_id"] not in first_projects
    assert public_project["project_id"] not in second_projects
    assert private_project["project_id"] not in first_projects
    assert private_project["project_id"] in second_projects
    assert public_record.output_id not in first_outputs
    assert public_record.output_id not in second_outputs
    assert private_record.output_id not in first_outputs
    assert private_record.output_id in second_outputs

    local_projects = {
        item["project_id"] for item in handlers.get_projects(limit=10, owner_user_id=None)["projects"]
    }
    local_outputs = {
        item["output_id"] for item in handlers.get_project_outputs(limit=10, owner_user_id=None)["items"]
    }
    assert public_project["project_id"] in local_projects
    assert public_record.output_id in local_outputs


def test_general_project_job_preserves_requested_image_count_and_size() -> None:
    handlers = V3ProductRouteHandlers()
    project = handlers.post_projects({"user_goal": "Create a bright summer portrait set"})["project"]

    job = handlers.post_project_job(
        project["project_id"],
        {
            "user_input": "Continue with three same-style portraits",
            "template_id": "general_template",
            "metadata": {
                "requested_image_count": 3,
                "requested_image_size": "1024x1536",
                "variation_mode": "delivery_suite",
                "effective_variation_mode": "delivery_suite",
            },
        },
    )

    assert job["metadata"]["scenario_parameters"]["requested_image_count"] == 3
    assert job["metadata"]["scenario_parameters"]["requested_image_size"] == "1024x1536"


def test_general_project_job_infers_explicit_wide_canvas_from_user_input() -> None:
    handlers = V3ProductRouteHandlers()
    project = handlers.post_projects({"user_goal": "Create a landscape image"})["project"]

    job = handlers.post_project_job(
        project["project_id"],
        {
            "user_input": "Create exactly one wide 3:2 landscape photograph, 1536 by 1024.",
            "template_id": "general_template",
            "metadata": {"requested_image_count": 1},
        },
    )

    assert job["metadata"]["scenario_parameters"]["requested_image_count"] == 1
    assert job["metadata"]["scenario_parameters"]["requested_image_size"] == "1536x1024"
    record = handlers.service.job_store.get(job["job_id"])
    assert record is not None
    assert record.request.metadata["requested_image_count"] == 1
    assert record.request.metadata["requested_image_size"] == "1536x1024"



@pytest.mark.parametrize("removed_from", ["image_card", "mobile_project_output"])
def test_retained_variation_history_respects_real_remove_route(tmp_path, monkeypatch, removed_from):
    handlers = _project_handlers_with_output_store(tmp_path)
    svc = handlers.project_service
    project = handlers.post_projects({"user_goal": "Photograph the same artist in a garden"})["project"]
    pid = project["project_id"]
    job = handlers.post_project_job(pid, {"user_input": "Photograph the same artist in a garden"})
    records = [
        _save_project_output(
            handlers, job_id=job["job_id"], candidate_id=f"candidate_retained_{i}",
            asset_id=f"asset_retained_{i}", metadata_override={
                "project_id": pid,
                "mode_role_recipe": {"role_key": "portrait", "metadata": {"mode": "delivery_suite"}},
                "retained_variation_elements": [{"axis": "viewpoint", "value": "planned_only"}],
            },
        )
        for i in range(2)
    ]
    # Use a finished review receipt while exercising the real disk output store,
    # project state, normal unselect route, and next-job history builder.
    saved = handlers.service.get_job_record(job["job_id"])
    saved.generation_result = saved.planning_result.model_copy(deep=True)
    saved.generation_result.metadata["post_generation_review_package"] = {
        "inspections": [
            {"job_id": record.job_id, "output_id": record.output_id, "mode": "hybrid",
             "verification_state": "verified", "evidence": {"provider_pixel_result_certified": True,
                                                             "observed_shot": {"viewpoint": "raised_side"}}}
            for record in records
        ]
    }
    handlers.service.job_store.save(saved)
    monkeypatch.setattr(svc, "_canonical_final_delivery_output_ids",
                        lambda _job: {record.output_id for record in records})

    def retained():
        p = svc.project_store.get_project(pid)
        return svc._project_general_suite_role_plan(
            project=p, template_id="general_template", continuation_instruction=p.user_goal,
            metadata={"variation_mode": "delivery_suite", "requested_image_count": 2},
            include_creative_history=True,
        )["metadata"]["retained_variation_history"]["used"]

    assert retained() == {"viewpoint": ["raised_side"]}
    handlers.post_project_output_unselect(pid, records[0].output_id, {"metadata": {
        "removed_from": "mobile_reference_board",
    }})
    assert retained() == {"viewpoint": ["raised_side"]}
    for i, record in enumerate(records):
        handlers.post_project_output_unselect(pid, record.output_id, {"metadata": {"removed_from": removed_from}})
        assert retained() == ({"viewpoint": ["raised_side"]} if i == 0 else {})
        assert any(item.output_id == record.output_id for item in handlers.service.output_store.list_by_job(job["job_id"]))

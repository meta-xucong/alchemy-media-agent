"""Private Doc270 E31 policy and evidence ports for Professional E-Commerce.

This module has no public route and no Provider dependency.  A deployment may
enable it only with a server-controlled policy source and an evidence adapter.
Without both, E31 stays disabled and existing Doc263 behaviour is unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Any, Protocol

from .source_library import canonical_digest
from ..model_routing import v3_vision_gateway
from .source_evidence import (
    DEFAULT_VISION_SECONDS,
    OpenAICompatibleSourceEvidenceAnalyzer, SourceAnalysisFailure,
    semantic_response_is_valid as _semantic_response_is_valid,
    SOURCE_EVIDENCE_OUTPUT_TOKEN_BUDGET as E31_SOURCE_ANALYSIS_OUTPUT_TOKEN_BUDGET,
)


PHASE4_CAPABILITY = {
    "schema_version": "doc270_ecommerce_view_activation_capability_v1",
    "issuer": "v3_doc270_ecommerce_activation_registry",
    "capability_id": "doc270_ecommerce_view_activation",
    "capability_version": "doc270_phase4_ecommerce_view_activation_v1",
    "template_id": "ecommerce_template",
    "enabled": True,
}
REQUIREMENT_KINDS = frozenset(
    {"object_front_presentation", "object_rear_structure", "object_detail"}
)
_ANALYZER_IDENTITY = {
    "authority": "v3_server_image_evidence",
    "schema_version": "doc270_image_evidence_analyzer_v1",
    "version": "doc270_server_image_evidence_v1",
}


class EcommerceSourceEvidenceAnalyzer(Protocol):
    """Return semantic observations for one already verified product source.

    The entry includes ``analysis_bytes`` only for the duration of this call.
    An analyzer never supplies or echoes project/reference/asset/SHA bindings;
    the issuer constructs and verifies those server-owned facts itself.
    """

    def analyze(self, *, project_id: str, entries: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
        ...


class EcommerceViewActivationIssuer(Protocol):
    """Private composition-root contract for the E31 enablement boundary."""

    def capability(self, *, project_id: str) -> dict[str, Any] | None:
        ...

    def supports_output_count(self, *, expected_output_count: int) -> bool:
        ...

    def issue(
        self,
        *,
        project_id: str,
        expected_output_count: int,
        entries: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        ...


class DisabledEcommerceViewActivationIssuer:
    """Production-safe default: no matching or policy assertion occurs."""

    def capability(self, *, project_id: str) -> dict[str, Any] | None:
        return None

    def supports_output_count(self, *, expected_output_count: int) -> bool:
        return False

    def issue(
        self,
        *,
        project_id: str,
        expected_output_count: int,
        entries: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        return None


@dataclass(frozen=True)
class ConfiguredEcommerceViewActivationIssuer:
    """A server-owned policy resolver paired with a typed evidence adapter."""

    # Only explicitly injected historical contracts can resolve a fixed set.
    # New commands supply observations to the existing creative planner.
    requirements_by_output_count: dict[int, tuple[dict[str, Any], ...]] | None
    analyzer: EcommerceSourceEvidenceAnalyzer
    policy_authority: str = "v3_ecommerce_deliverable_policy"
    policy_version: str = "doc270_ecommerce_view_policy_v1"
    enabled: bool = True

    def capability(self, *, project_id: str) -> dict[str, Any] | None:
        return dict(PHASE4_CAPABILITY) if self.enabled else None

    @property
    def uses_brain_selection(self) -> bool:
        return self.requirements_by_output_count is None

    def supports_output_count(self, *, expected_output_count: int) -> bool:
        if type(expected_output_count) is not int or expected_output_count < 1:
            return False
        if self.requirements_by_output_count is None:
            return True
        requirements = self.requirements_by_output_count.get(expected_output_count)
        if not requirements or len(requirements) != expected_output_count:
            return False
        normalized = [dict(item) for item in requirements]
        indexes = [item.get("output_index") for item in normalized]
        return (
            set(indexes) == set(range(1, expected_output_count + 1))
            and len(indexes) == expected_output_count
            and all(str(item.get("kind") or "") in REQUIREMENT_KINDS for item in normalized)
        )

    def issue(
        self,
        *,
        project_id: str,
        expected_output_count: int,
        entries: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        if (
            self.capability(project_id=project_id) is None
            or not self.supports_output_count(expected_output_count=expected_output_count)
        ):
            return None
        requirements = (self.requirements_by_output_count or {}).get(expected_output_count, ())
        normalized_requirements = [dict(item) for item in requirements]
        evidence_profiles: list[dict[str, Any]] = []
        unavailable_entries = 0
        invalid_response = False
        # Bound each source-analysis invocation to one admitted original. The
        # adapter never receives prompt, browser data, history, or a broad
        # all-upload fallback set.
        for entry in entries:
            try:
                analyzed = self.analyzer.analyze(project_id=project_id, entries=[dict(entry)])
            except SourceAnalysisFailure:
                # A failed observation cannot be repaired by substituting a
                # different original. Do not spend another analysis call.
                raise
            except Exception:
                unavailable_entries += 1
                continue
            if (
                not isinstance(analyzed, list)
                or len(analyzed) != 1
                or not isinstance(analyzed[0], dict)
            ):
                unavailable_entries += 1
                continue
            profile = _bound_observed_profile(project_id=project_id, entry=entry, semantic=analyzed[0])
            if profile is None:
                invalid_response = True
                continue
            evidence_profiles.append(profile)
        if invalid_response:
            # A malformed response cannot be used as negative evidence. Close
            # operationally and let a later explicit submit obtain a fresh,
            # schema-valid observation rather than blaming the source image.
            return {"outcome": "source_analysis_unavailable"}
        if not evidence_profiles:
            # A malformed analyzer response is not evidence that the user's
            # original is wrong. Treat it like an unavailable observation so
            # no durable product-input closure blocks a later manual retry.
            return {"outcome": "source_analysis_unavailable"}
        return {
            "outcome": "ready",
            "analysis_complete": unavailable_entries == 0,
            "capability": dict(PHASE4_CAPABILITY),
            "requirements": normalized_requirements,
            "evidence_profiles": [dict(item) for item in evidence_profiles if isinstance(item, dict)],
            "provenance": {
                "authority": self.policy_authority,
                "version": self.policy_version,
            },
        }


@dataclass(frozen=True)
class ConfiguredStaticEvidenceAnalyzer:
    """Controlled-test adapter, never selected by production environment config.

    This adapter is intentionally unavailable to ``issuer_from_environment``.
    Its fixture table must still name an exact current association, asset, and
    SHA; it cannot infer semantics from file names or upload ordering.
    """

    profiles: tuple[dict[str, Any], ...]
    authority: str = "v3_server_image_evidence"
    schema_version: str = "doc270_image_evidence_analyzer_v1"
    version: str = "doc270_server_image_evidence_v1"

    def analyze(self, *, project_id: str, entries: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
        if len(entries) != 1:
            return None
        current = {
            (str(item.get("reference_id") or ""), str(item.get("asset_id") or ""), str(item.get("content_sha256") or "")): item
            for item in entries
            if isinstance(item, dict)
        }
        result: list[dict[str, Any]] = []
        for profile in self.profiles:
            reference_id = str(profile.get("reference_id") or "")
            asset_id = str(profile.get("asset_id") or "")
            content_sha256 = str(profile.get("content_sha256") or "").lower()
            if (reference_id, asset_id, content_sha256) not in current:
                return None
            result.append(
                {
                    "evidence_state": "observed",
                    "subject_kind": profile.get("subject_kind"),
                    "view_kind": profile.get("view_kind"),
                    "affordances": profile.get("affordances"),
                }
            )
        return result


class OpenAICompatibleEcommerceSourceEvidenceAnalyzer(OpenAICompatibleSourceEvidenceAnalyzer):
    """Compatibility facade for callers expecting a missing result on error."""

    def analyze(self, *, project_id: str, entries: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
        try:
            return super().analyze(project_id=project_id, entries=entries)
        except SourceAnalysisFailure:
            return None


def issuer_from_environment() -> EcommerceViewActivationIssuer:
    """Build the only production configuration source for Phase4 activation.

    The bundled server-owned policy is used unless
    `ALCHEMY_DOC270_ECOMMERCE_VIEW_POLICY_PATH` selects an override. An
    unreadable, malformed, or disabled config returns a disabled issuer. Its
    content is never exposed through Project Mode APIs.
    """

    configured = str(os.getenv("ALCHEMY_DOC270_ECOMMERCE_VIEW_POLICY_PATH") or "").strip()
    policy_path = Path(configured) if configured else Path(__file__).with_name("policies") / "doc270_ecommerce_view_policy_v1.json"
    try:
        payload = json.loads(policy_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return DisabledEcommerceViewActivationIssuer()
    allowed_policy_fields = {
        "enabled",
        "requirements_by_output_count",
        "policy_authority",
        "policy_version",
    }
    if (
        not isinstance(payload, dict)
        or set(payload) - allowed_policy_fields
        or payload.get("enabled") is not True
    ):
        return DisabledEcommerceViewActivationIssuer()
    # Read old deployment files without ever deriving a view from a count.
    if "requirements_by_output_count" in payload and not isinstance(payload["requirements_by_output_count"], dict):
        return DisabledEcommerceViewActivationIssuer()
    analyzer = _configured_production_analyzer()
    if analyzer is None:
        return DisabledEcommerceViewActivationIssuer()
    return ConfiguredEcommerceViewActivationIssuer(
        requirements_by_output_count=None,
        analyzer=analyzer,
        policy_authority=str(payload.get("policy_authority") or "v3_ecommerce_deliverable_policy"),
        policy_version=str(payload.get("policy_version") or "doc270_ecommerce_view_policy_v1"),
    )


def ecommerce_view_activation_health() -> dict[str, str | bool]:
    """Return a safe deployment-readiness summary without testing a remote call."""

    issuer = issuer_from_environment()
    capability = issuer.capability(project_id="healthcheck")
    return {
        "component": "doc270_ecommerce_source_analysis",
        "configured": isinstance(issuer, ConfiguredEcommerceViewActivationIssuer),
        "enabled": bool(isinstance(capability, dict) and capability.get("enabled") is True),
        "network_checked": False,
    }


def _configured_production_analyzer() -> EcommerceSourceEvidenceAnalyzer | None:
    """Build the repository-owned dynamic analyzer from deployment settings.

    The policy file enables observation independently of output count. It never
    contains per-project references, assets, SHA values, or semantic profiles.
    Missing credentials/model/endpoint makes the E31 capability unavailable.
    """

    try:
        timeout_seconds = float(os.getenv(
            "ALCHEMY_DOC270_ECOMMERCE_SOURCE_ANALYSIS_TIMEOUT_SECONDS", str(DEFAULT_VISION_SECONDS),
        ))
    except ValueError:
        return None
    api_key, base_url, model = v3_vision_gateway()
    analyzer = OpenAICompatibleSourceEvidenceAnalyzer(
        api_key=api_key, base_url=base_url, model=model, timeout_seconds=timeout_seconds,
    )
    return analyzer if analyzer.available() else None


def _bound_observed_profile(
    *,
    project_id: str,
    entry: dict[str, Any],
    semantic: dict[str, Any],
) -> dict[str, Any] | None:
    if not _semantic_response_is_valid(semantic):
        return None
    reference_id = str(entry.get("reference_id") or "").strip()
    asset_id = str(entry.get("asset_id") or "").strip()
    content_sha256 = str(entry.get("content_sha256") or "").strip().lower()
    if not reference_id or not asset_id or len(content_sha256) != 64:
        return None
    profile = {
        "schema_version": "doc270_source_evidence_profile_v2",
        "analyzer": dict(_ANALYZER_IDENTITY),
        "project_id": project_id,
        "reference_id": reference_id,
        "asset_id": asset_id,
        "content_sha256": content_sha256,
        **semantic,
    }
    profile["profile_digest"] = canonical_digest(profile)
    return profile

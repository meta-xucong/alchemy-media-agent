"""No session, renderer or model calls. Exercise the actual quantity contract."""
import asyncio
from types import SimpleNamespace

import pytest

from app.services import alchemy_lab as lab


def test_all_feasible_manual_allocations_cover_every_style_without_extra_images():
    cases = 0
    for n in range(1, 9):
        styles = [SimpleNamespace(id=f"S{i}") for i in range(n)]
        for total in range(n, min(n * 4, 12) + 1):
            cases += 1
            for cap in range((total + n - 1) // n, 5):
                body = lab.ExplorationRequest(idea="fixture", selected_style_ids=[s.id for s in styles],
                                              target_count=total, images_per_style=cap)
                lab._validate_batch(body, styles)
                counts = list(lab._variant_counts_by_style(body, styles).values())
                assert sum(counts) == total
                assert min(counts) >= 1 and max(counts) <= cap
                assert counts == [total // n + int(i < total % n) for i in range(n)]
    assert cases == 56


def test_too_few_images_rejected_before_planning_or_building_variants(monkeypatch):
    def no_planner(**kwargs):
        pytest.fail("An impossible selection must stop before planning")

    monkeypatch.setattr(lab, "plan_lab_intent", no_planner)
    req = lab.ExplorationRequest(idea="fixture", selected_style_ids=["M001", "M002"], target_count=1)
    with pytest.raises(ValueError, match="at least one image"):
        asyncio.run(lab._build_exploration_session(req))


def test_canonical_duplicate_and_implicit_quantity_preserve_existing_defaults():
    req = lab.ExplorationRequest(idea="fixture", selected_style_ids=["M001", "M001", "M002"], images_per_style=2)
    styles = lab._resolve_styles(req)
    lab._validate_batch(req, styles)
    assert list(lab._variant_counts_by_style(req, styles).values()) == [2, 2]

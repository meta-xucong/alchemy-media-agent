import asyncio
from pathlib import Path

import httpx
import pytest
from app import main


@pytest.mark.parametrize("enabled", [False, True])
def test_live_face_gate_is_only_attested_by_the_container_process(monkeypatch, enabled):
    header = {"X-Alchemy-Readiness": "face-integrity"}
    monkeypatch.setenv("V3_DOC276_FACE_INTEGRITY_DELIVERY_ENABLED", "true" if enabled else "false")

    async def check():
        for host in ("127.0.0.1", "172.18.0.1"):
            transport = httpx.ASGITransport(app=main.app, client=(host, 2345))
            async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
                basic = await client.get("/healthz")
                assert basic.status_code == 200 and basic.json()["ok"]
                proxy = await client.get("/healthz", headers={**header, "X-Forwarded-For": "127.0.0.1"})
                assert proxy.json() == basic.json()
                probe = await client.get("/healthz", headers=header)
                if host == "127.0.0.1":
                    assert probe.status_code == (204 if enabled else 503)
                    assert probe.content == b""
                else:
                    assert probe.status_code == 200 and probe.json() == basic.json()
    asyncio.run(check())


def test_candidate_still_imports_the_real_class_before_admission():
    workflows = Path(__file__).resolve().parents[1] / ".github/workflows"
    assert "V3ProductApiService._doc276_face_integrity_delivery_enabled()" in (
        workflows / "guarded-vps-candidate.yml").read_text(encoding="utf-8")

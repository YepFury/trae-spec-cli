from __future__ import annotations

from pathlib import Path

import pytest


async def test_spa_fallback_and_api_404(client):
    repo_root = Path(__file__).resolve().parents[3]
    dist_index = repo_root / "frontend" / "dist" / "index.html"
    if not dist_index.exists():
        pytest.skip("frontend/dist not built; run npm run build first")
    r = await client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers.get("content-type", "")
    assets = list((repo_root / "frontend" / "dist" / "assets").glob("*.js"))
    if assets:
        r = await client.get(f"/assets/{assets[0].name}")
        assert r.status_code == 200 and "javascript" in r.headers.get("content-type", "")
    r = await client.get("/api/does-not-exist")
    assert r.status_code == 404
    body = r.json()
    assert body["error"]["code"] == "RESOURCE_NOT_FOUND"
    assert body["error"]["request_id"]

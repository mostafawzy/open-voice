"""Tests for the 18 plushie character portraits, persona sheets, animated expressions, and API."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from open_voice.api.app import create_app
from open_voice.config import Settings

REPO_ROOT = Path(__file__).resolve().parent.parent
CHARACTERS_JSON = REPO_ROOT / "src" / "open_voice" / "curriculum" / "characters.json"
EXPECTED_EXPRESSION_IDS = {
    "idle",
    "greeting",
    "listening",
    "thinking",
    "hint",
    "celebrate",
    "surprised",
    "retry",
}


def test_all_18_characters_have_portraits_sheets_and_bilingual_expressions() -> None:
    data = json.loads(CHARACTERS_JSON.read_text(encoding="utf-8"))
    assert data["count"] == 18
    assert len(data["characters"]) == 18
    assert {e["id"] for e in data["expressions"]} == EXPECTED_EXPRESSION_IDS

    seen_ids: set[str] = set()
    for ch in data["characters"]:
        cid = ch["id"]
        assert cid not in seen_ids
        seen_ids.add(cid)

        # Cropped 418x418 portrait exists
        portrait = REPO_ROOT / "dist" / ch["avatar"]
        assert portrait.exists(), f"Missing portrait for {cid}"

        # Markdown character sheet exists
        md_sheet = REPO_ROOT / "docs" / "characters" / f"{cid}.md"
        assert md_sheet.exists(), f"Missing markdown sheet for {cid}"

        # Bilingual persona fields + all 8 animated reactions
        assert ch["role_en"] and ch["role_masri"]
        assert ch["tagline_en"] and ch["tagline_masri"]
        assert set(ch["reactions"].keys()) == EXPECTED_EXPRESSION_IDS
        for en_line, ar_line in ch["reactions"].values():
            assert en_line and ar_line


@pytest.mark.asyncio
async def test_characters_api_and_static_studio_served() -> None:
    settings = Settings(
        llm_provider="local",
        db_path=Path(":memory:"),
        checkpoint_path=Path(":memory:"),
    )
    app = create_app(settings=settings)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/api/v1/curriculum/characters")
            assert res.status_code == 200
            payload = res.json()
            assert payload["count"] == 18
            assert any(c["id"] == "noor" for c in payload["characters"])
            assert any(c["id"] == "husky" for c in payload["characters"])

            page = await client.get("/characters.html")
            assert page.status_code == 200
            assert "characters-studio.js" in page.text

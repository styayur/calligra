import base64
from hashlib import sha256
import json
from pathlib import Path
import sys

import pytest

from app.providers.pack_v1 import PackProviderV1, PackV1
from app.services.asset_store import AssetStore
from app.services.glyph_importer import GlyphImporter

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from build_regional_packs import PAGES, page, records


def example():
    key = "wang-epitaph"
    meta, scan = page(key, False)
    return dict(schema_version=1, id="museum-study", version="1", source=meta["record_uri"],
                name=PAGES[key][0], glyphs=list(records(key, meta, scan)))


class ExamplePlugin:
    def chunks(self):
        yield json.dumps(example()).encode()


@pytest.mark.parametrize("pack_id", ["review-cn-012", "museum-study"])
def test_unreviewed_pack_requires_explicit_selection(tmp_path, pack_id):
    from fastapi.testclient import TestClient
    from app.config import Settings
    from app.main import create_app

    class ReviewPlugin:
        def chunks(self):
            yield json.dumps(dict(example(), id=pack_id)).encode()

    settings = Settings(database_url=f"sqlite:///{(tmp_path / 'review.db').as_posix()}",
                        assets_dir=tmp_path / "assets", seed_demo=False, seed_fonts=False,
                        seed_cursive=False, auto_index_embeddings=False, fetch_remote_hanzi=False)
    app = create_app(settings)
    with TestClient(app) as client:
        importer = GlyphImporter(AssetStore(settings.assets_dir), app.state.db)
        assert importer.import_provider(PackProviderV1(ReviewPlugin())).imported == 3
        request = {"text": "君墓銘", "writing_tradition": "Chinese", "work": example()["glyphs"][0]["source"]["work"]}
        assert client.post("/api/v1/works", json=request).json()["resolved_characters"] == 0
        request["dataset"] = example()["name"]
        assert client.post("/api/v1/works", json=request).json()["resolved_characters"] == 3


def test_real_historical_extension_and_work(client):
    app = client.app
    importer = GlyphImporter(AssetStore(app.state.settings.assets_dir), app.state.db)
    provider = PackProviderV1(ExamplePlugin())
    assert importer.import_provider(provider).imported == 3
    assert importer.import_provider(provider).skipped == 3
    result = client.get("/api/v1/glyphs", params={"character": "君", "dataset": example()["name"]}).json()
    assert result["total"] == 1
    item = result["items"][0]
    assert client.get("/api/v1/glyphs/" + item["id"]).json() == item
    assert item["source"]["source_checksum"] == example()["glyphs"][0]["source"]["source_checksum"]
    assert item["metadata"]["source_bbox"] == [259, 230, 70, 72]
    assert item["metadata"]["history_unverified"] is True
    request = {"text": "君墓\n君銘□", "writing_tradition": "Chinese", "dataset": example()["name"]}
    response = client.post("/api/v1/works", json=request)
    assert response.status_code == 200, response.text[:200]
    data = response.json()
    assert data["missing"] == ["□"] and data["resolved_characters"] == 4 and data["total_characters"] == 5
    project = data["project"]
    assert project["version"] == 2 and project["text"] == request["text"]
    a, b, c, d = project["glyphs"]
    assert a["transform"]["x"] > c["transform"]["x"] and a["transform"]["y"] < b["transform"]["y"]
    assert a["glyph_id"] == c["glyph_id"] and a["id"] != c["id"]
    assert d["character"] == "銘"
    for glyph in project["glyphs"]:
        raw = base64.b64decode(glyph["asset"]["url"].split(",")[1])
        assert sha256(raw).hexdigest() == glyph["asset"]["checksum"]
    assert client.post("/api/v1/works", json={**request, "work": "Other"}).json()["resolved_characters"] == 0
    assert client.post("/api/v1/works", json={**request, "writing_tradition": "Korean"}).json()["resolved_characters"] == 0


def test_openapi_and_variants(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert paths["/api/v1/works"]["post"]["operationId"] == "create_artwork_v1"
    assert "/api/search" in paths and "/api/compose/batch" in paths
    def lookup(text):
        return client.get("/api/v1/variants", params={"character": text}).json()["relations"]
    assert "國" in lookup("国")["kTraditionalVariant"]
    assert set(lookup("发")["kTraditionalVariant"]) >= {"發", "髮"}
    assert lookup("国\U000e0100") == {}
    assert lookup("나") == {}


@pytest.mark.parametrize("text", [" ", "山" * 200, "山" * 1001])
def test_work_limits(client, text):
    assert client.post("/api/v1/works", json={"text": text, "writing_tradition": "Chinese"}).status_code == 422


@pytest.mark.parametrize("mutation", [
    lambda g: g["source"]["rights"].update(derivatives_allowed=False),
    lambda g: g["source"].update(source_uri="file:///invalid"),
    lambda g: g["asset"].update(checksum="0" * 64),
    lambda g: g["asset"].update(url="https://example.org/image.png"),
    lambda g: g["provenance"].update(type="font"),
    lambda g: g.pop("provenance"),
    lambda g: g["provenance"].pop("type"),
    lambda g: g["variant"].update(type="font-alternate"),
    lambda g: g["source"].update(source_role="coverage-fallback"),
    lambda g: g["source"].update(license="CC BY-SA 4.0", license_url="https://creativecommons.org/licenses/by-sa/4.0/"),
    lambda g: g["source"]["rights"].update(attribution_required=False),
    lambda g: g["metadata"].update(source_bbox=[1, 1, 0, 1]),
])
def test_invalid_plugin_record(mutation):
    value = example()
    mutation(value["glyphs"][-1])
    with pytest.raises(ValueError):
        PackV1.model_validate_json(json.dumps(value), strict=True)

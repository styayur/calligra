"""Exercise the browser bridge, archive checks and QC with a tiny offline fixture."""
import base64
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from app.providers.base import RawGlyphRecord
from app.providers.codh import CODH_RIGHTS
from app.providers.pack_v1 import LocalChunks, PackProviderV1, PackV1

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import build_codh_pack as codh
import historical_packs as packs
import import_codh


def image_bytes(format, width=32, mark=True):
    image = Image.new("L", (width, 32), 226)
    if mark:
        image.paste(26, (2, 2, 12, 24))
    buffer = io.BytesIO()
    image.save(buffer, format=format)
    return buffer.getvalue()


def record():
    return RawGlyphRecord(
        character="天", dataset="fixture", work="Test", license="CC-BY-SA-4.0",
        license_url="https://creativecommons.org/licenses/by-sa/4.0/",
        source_uri="https://example.org/work", rights=CODH_RIGHTS.copy(),
        culture={"writing_tradition": "Korean"}, variant={"id": "한글:1", "type": "historical"},
        metadata={"page": "1", "source_bbox": [0, 0, 32, 32], "attribution": "Test",
                  "source_checksum": "1" * 64},
    )


@pytest.mark.parametrize("field, invalid", [
    ("provenance_type", "font"), ("character", "天地"), ("source_uri", "file:///tmp/fake"),
    ("rights", {"redistribution_allowed": True}), ("license", " "), ("variant", {}),
])
def test_historical_pack_requires_a_licensed_occurrence(field, invalid):
    item = record()
    setattr(item, field, invalid)
    with pytest.raises(ValueError):
        packs.make_glyph(item, png=image_bytes("PNG"), changes="Test")


def test_bounded_chunks_and_atomic_install(tmp_path, monkeypatch):
    args = dict(pack_id="test-pack", name="試", source="fixture", version="1")
    raw = record()
    glyph = packs.make_glyph(raw, png=image_bytes("PNG"), changes="Test")
    assert glyph["source"]["writing_tradition"] == "Korean"
    assert glyph["variant"]["id"] == "한글:1"
    assert glyph["metadata"]["history_unverified"] is True
    out = tmp_path / "pack"
    with pytest.raises(ValueError, match="Duplicate"):
        packs.write_pack(out, [glyph, glyph], **args)
    assert not out.exists()
    items = [dict(glyph, id=str(i), variant={"id": str(i), "type": "historical"}) for i in range(257)]
    result = packs.write_pack(out, items, **args)
    assert [part["count"] for part in result["chunks"]] == [256, 1]
    assert len(list(PackProviderV1(LocalChunks([out])).iter_records())) == 257
    with pytest.raises(FileExistsError):
        packs.write_pack(out, items, **args)
    monkeypatch.setattr(packs, "MAX_BYTES", result["chunks"][1]["bytes"])
    result = packs.write_pack(tmp_path / "smaller", items[255:], **args)
    assert [part["count"] for part in result["chunks"]] == [1, 1]


def test_codh_pack_checks_source_page_and_reports_exclusions(tmp_path, monkeypatch):
    book, page = "12345", "12345_001"
    archive = tmp_path / f"{book}.zip"
    corrected = image_bytes("JPEG", width=96)
    crop = image_bytes("JPEG")
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr(f"{book}/images/{page}.jpg", corrected)
        csv = "Unicode,Image,X,Y,Width,Height,Char ID\n"
        for i, data in enumerate((crop, crop, image_bytes("JPEG", mark=False))):
            x = i * 32
            csv += f"U+3042,{page},{x},0,32,32,C{i}\n"
            z.writestr(f"{book}/characters/U+3042/U+3042_{page}_X{x:04d}_Y0000.jpg", data)
        z.writestr(f"{book}/{book}_coordinate.csv", csv)
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    monkeypatch.setitem(codh.BOOKS, book, ("fixture", 3, checksum))
    output = tmp_path / "out"
    audit = codh.build(tmp_path, output, [book])
    assert audit["rejections"] == {"duplicate-mask": 1, "low-contrast": 1}
    assert audit["count"] == audit["characters"] == audit["pages"] == 1
    index = (output / "pack/index.json").read_bytes()
    assert audit["index_sha256"] == hashlib.sha256(index).hexdigest()
    chunk, = json.loads(index)["chunks"]
    data = (output / "pack" / chunk["file"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == chunk["sha256"]
    pack = PackV1.model_validate_json(data, strict=True)
    assert pack.glyphs[0].source.dataset == pack.name
    assert pack.glyphs[0].metadata["upstream_dataset"] == "CODH Kuzushiji"
    glyph, = json.loads(data)["glyphs"]
    png = base64.b64decode(glyph["asset"]["url"].split(",")[1], validate=True)
    assert hashlib.sha256(png).hexdigest() == glyph["asset"]["checksum"]
    assert glyph["source"]["rights"]["share_alike_required"] is True
    assert glyph["source"]["source_checksum"] == checksum
    assert glyph["metadata"]["page_sha256"] == hashlib.sha256(corrected).hexdigest()
    assert glyph["metadata"]["original_crop_checksum"] == hashlib.sha256(crop).hexdigest()
    assert glyph["metadata"]["review_status"] == "automated"
    archive.write_bytes(b"wrong")
    with pytest.raises(ValueError, match="checksum"):
        codh.build(tmp_path, tmp_path / "bad", [book])
    assert not (tmp_path / "bad/pack").exists()


def test_archive_resume_checks_ranges_and_digest(tmp_path, monkeypatch):
    destination = tmp_path / "book.zip"
    url = codh.archive_url("200003803")
    checksum = hashlib.sha256(b"abcdef").hexdigest()
    requests = []
    responses = iter([
        (200, {"Content-Length": "6"}, b"abc"),
        (206, {"Content-Range": "bytes 2-5/6"}, b"cdef"),
        (206, {"Content-Range": "bytes 3-5/6"}, b"def"),
        (200, {"Content-Length": "6"}, b"broken"),
    ])

    def respond(request, timeout):
        requests.append(request.get_header("Range"))
        status, headers, data = next(responses)
        response = io.BytesIO(data)
        response.status, response.headers, response.url = status, headers, url
        return response

    monkeypatch.setattr(import_codh, "urlopen", respond)
    with pytest.raises(OSError, match="Incomplete"):
        import_codh.download(url, checksum, destination)
    with pytest.raises(ValueError, match="range"):
        import_codh.download(url, checksum, destination)
    assert not destination.exists()
    import_codh.download(url, checksum, destination)
    import_codh.download(url, checksum, destination)
    assert requests == [None, "bytes=3-", "bytes=3-"]
    with pytest.raises(ValueError, match="checksum"):
        import_codh.download(url, "f" * 64, destination)
    assert destination.read_bytes() == b"abcdef"
    assert not list(tmp_path.glob("*.part"))


@pytest.mark.parametrize("damage", ["payload", "filename", "duplicate", "version", "count"])
def test_indexed_directory_requires_matching_receipt(tmp_path, damage):
    out = tmp_path / "pack"
    item = packs.make_glyph(record(), png=image_bytes("PNG"), changes="Test")
    index = packs.write_pack(out, [item], pack_id="test-pack", name="試", source="fixture", version="1")
    if damage == "payload":
        file = out / index["chunks"][0]["file"]
        file.write_bytes(file.read_bytes().replace(b"Test", b"Tess"))
    elif damage == "filename":
        index["chunks"][0]["file"] = "../part-00001.json"
    elif damage == "duplicate":
        index["chunks"] *= 2
        index["count"] *= 2
    elif damage == "version":
        index["version"] = "different"
    elif damage == "count":
        index["count"] += 1
    (out / "index.json").write_text(json.dumps(index), encoding="utf-8")
    with pytest.raises(ValueError):
        list(LocalChunks([out]).chunks())


def test_agent_read_requires_identifier():
    from calligra_tools import invoke
    for token in ("..", "path?x=1", "../test", "/test", "a#b", ""):
        with pytest.raises(ValueError, match="glyph_id"):
            invoke(0, {"tool": "read_glyph_v1", "arguments": {"glyph_id": token}})

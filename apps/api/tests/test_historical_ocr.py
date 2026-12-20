"""Decoder fixtures exercise the optional route without downloading any models."""
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import json
import sys
from types import SimpleNamespace

import numpy as np
from PIL import Image
import pytest
from fastapi.testclient import TestClient

from app.services import extraction_ocr, historical_ocr as ocr
from launch_companion import create_companion


def crop(size=64):
    image = Image.new("L", (size, size), "white")
    image.paste(30, (12, 4, 21, 55))
    output = BytesIO()
    image.save(output, "PNG")
    return b64encode(output.getvalue()).decode()


def test_crop_validation_and_empty_ink():
    assert ocr._normalize(Image.new("L", (64, 64), 80)) is None
    assert ocr._normalize(Image.new("L", (64, 64), 255)) is None
    assert extraction_ocr.decode_crop(crop()).size == (64, 64)
    for invalid in (crop(385), "!", "A" * 600001):
        with pytest.raises(ValueError):
            extraction_ocr.decode_crop(invalid)


def test_script_and_agreement_rules():
    korean = ocr.PROFILES["hanmun_ko"]
    for text in ("音", "이", "ᄊᆞ"):
        assert ocr._suggestion(korean, text, .9)["suggestion"] == text
    for text in ("ᅟᅵ", "가가", "い", "."):
        assert ocr._suggestion(korean, text, .99)["suggestion"] is None
    assert ocr._suggestion(ocr.PROFILES["ppocr_zh"], "時", .6499)["suggestion"] is None
    assert ocr._suggestion(ocr.PROFILES["koten_ja"], "は", .7999)["suggestion"] is None


def test_brush_profiles_are_local_optional_and_preserve_existing_mobile():
    mobile = ocr.PROFILES["ppocr_zh"]
    ink = ocr.PROFILES["ppocr_ink_zh"]
    server = ocr.PROFILES["ppv5_srv_zh"]
    assert mobile.model == ink.model != server.model
    assert mobile.alphabet == ink.alphabet == server.alphabet
    for profile, threshold in ((mobile, 65), (ink, 85), (server, 75)):
        assert ocr._suggestion(profile, "時", (threshold - 1) / 100)["suggestion"] is None
        assert ocr._suggestion(profile, "時", threshold / 100)["suggestion"] == "時"
        assert ocr._suggestion(profile, "時時", 1.0)["suggestion"] is None

    red = Image.new("RGB", (64, 64), (220, 200, 180))
    red.paste((220, 30, 10), (8, 4, 24, 60))
    assert ocr._normalize(red) is not None
    assert ocr._brush(red) is None
    red.paste((25, 25, 25), (36, 8, 46, 56))
    snapshot = red.tobytes()
    assert ocr._brush(red).getextrema() == (0, 255)
    assert red.tobytes() == snapshot


def test_vertical_line_consensus_and_ctc():
    image = Image.new("L", (64, 64), "white")

    def session(indices):
        raw = np.eye(3)[indices][None]
        return SimpleNamespace(run=lambda *_: [raw * 20], get_inputs=lambda: [SimpleNamespace(name="images")])

    assert ocr._koten(session([0]), image, "あい") == ("", 0)
    assert ocr._koten(session([2] * 7 + [1, 0]), image, "あい") == ("い", 7/8)
    assert ocr._koten(session([2] * 4 + [0]), image, "あい") == ("い", .5)
    assert ocr._paddle(session([1, 1, 0]), image, "易山")[0] == "易"
    assert ocr._paddle(session([1, 0, 1]), image, "易山")[0] == ""


def test_verified_assets_and_status_without_tesseract(tmp_path, monkeypatch):
    def asset(name, data):
        (tmp_path / name).write_bytes(data)
        return ocr.Asset(name, len(data), sha256(data).hexdigest())

    alphabet = json.dumps({"초성": ["ᄊ"], "중성": ["ᆞ"], "종성": [""]}).encode()
    profile = ocr.Profile("fixture", asset("test.onnx", b"fixture"), asset("test.json", alphabet),
                          ocr.PROFILES["hanmun_ko"].script, 65)
    monkeypatch.setitem(ocr.PROFILES, "hanmun_ko", profile)
    monkeypatch.setattr(extraction_ocr, "find_spec", lambda name: name == "onnxruntime")
    loads = []

    def fake_session(model, *, sess_options, providers):
        loads.append((model, providers))
        return SimpleNamespace(run=lambda *_: [np.array([[9, 0]])] + [np.array([[1]])] * 4)

    monkeypatch.setitem(sys.modules, "onnxruntime",
                        SimpleNamespace(InferenceSession=fake_session, SessionOptions=SimpleNamespace, __version__="fixture"))
    token = "a0" * 32
    app = create_companion(token, ["http://127.0.0.1"], ocr_model_dir=tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))
    auth = {"Authorization": "Bearer " + token}
    assert client.get("/api/workbench/status", headers=auth).json()["ocr_models"] == ["hanmun_ko"]
    path = "/api/workbench/scan-recognition"
    body = {"language": "hanmun_ko", "crops": [crop()]}
    assert client.post(path, json=body).status_code == 403
    result = client.post(path, json=body, headers=auth)
    assert result.status_code == 200
    assert result.json()["suggestions"][0]["suggestion"] == "ᄊᆞ"
    assert result.json()["alphabet_sha256"] == profile.alphabet.digest
    assert result.headers["cache-control"] == "no-store"
    (tmp_path / "test.onnx").write_bytes(b"changed")
    assert client.post(path, json=body, headers=auth).status_code == 422
    (tmp_path / "test.onnx").write_bytes(b"fixture")
    (tmp_path / "test.json").write_bytes(b" " * len(alphabet))
    assert client.post(path, json=body, headers=auth).status_code == 422
    assert loads == [(b"fixture", ["CPUExecutionProvider"])]

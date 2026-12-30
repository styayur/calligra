"""Opt-in single-glyph OCR. Predictions are tentative annotations."""
import base64
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path

import numpy as np
from app.utils import raster
import regex

from app.services import historical_ocr

MODELS = {
    "chi_sim": r"\p{Script=Han}",
    "chi_tra": r"\p{Script=Han}",
    "jpn": r"[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]",
    "kor": r"\p{Script=Hangul}",
}
MIN_CONFIDENCE = 65
MODEL_SIZE_LIMIT = 80 * 1024 * 1024


def available_models(root: Path | None) -> list[str]:
    if root is None or not root.is_dir():
        return []
    present = historical_ocr.installed(root) if find_spec("onnxruntime") else []
    if not find_spec("tesserocr"):
        return present
    for language in MODELS:
        path = root / f"{language}.traineddata"
        try:
            if path.is_file() and 0 < path.stat().st_size <= MODEL_SIZE_LIMIT:
                present.append(language)
        except OSError:
            continue
    return present


def decode_crop(encoded: str) -> np.ndarray:
    if len(encoded) > 600_000:
        raise ValueError("OCR crop bytes exceed the supported limit")
    payload = base64.b64decode(encoded, validate=True)
    pixels = raster.decode(payload, ("PNG",), limit=384).astype(np.uint16)
    alpha = pixels[:, :, 3:]
    return ((pixels[:, :, :3] * alpha + 255 * (255 - alpha) + 127) // 255).astype(np.uint8)


def recognize_glyphs(images: list[str], language: str, model_root: Path):
    if language in historical_ocr.PROFILES:
        return historical_ocr.recognize(map(decode_crop, images), language, model_root)
    if language not in MODELS:
        raise ValueError("Unsupported OCR language")
    try:
        from tesserocr import OEM, PSM, PyTessBaseAPI, tesseract_version
    except ImportError as error:
        raise ValueError("Install the optional local OCR dependencies") from error
    model = model_root / f"{language}.traineddata"
    if not model.is_file() or not 0 < model.stat().st_size <= MODEL_SIZE_LIMIT:
        raise ValueError("The selected local OCR model is absent or excessive")
    model_checksum = sha256(model.read_bytes()).hexdigest()
    suggestions = []
    script = MODELS[language]
    try:
        with PyTessBaseAPI(path=str(model_root), lang=language, psm=PSM.SINGLE_CHAR, oem=OEM.LSTM_ONLY) as engine:
            for encoded in images:
                crop = decode_crop(encoded)
                height, width, _ = crop.shape
                engine.SetImageBytes(crop.tobytes(), width, height, 3, width * 3)
                engine.SetSourceResolution(300)
                text = engine.GetUTF8Text().strip()
                score = engine.MeanTextConf()
                accepted = score >= MIN_CONFIDENCE and regex.fullmatch(script, text)
                suggestions.append({"suggestion": text if accepted else None, "confidence": score})
    except RuntimeError as error:
        raise ValueError("Could not initialize the selected local OCR model") from error
    return {
        "engine": tesseract_version().splitlines()[0],
        "language": language,
        "model_sha256": model_checksum,
        "suggestions": suggestions,
    }

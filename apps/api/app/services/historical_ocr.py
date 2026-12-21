"""Opt-in single-crop recognizers. No downloads, training or persistence at runtime."""
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
from threading import Lock
import unicodedata

from PIL import Image, ImageOps, ImageStat
import regex


@dataclass(frozen=True)
class Asset:
    name: str
    size: int
    digest: str

    def read(self, root: Path) -> bytes:
        path = root / self.name
        if path.is_file() and path.stat().st_size == self.size:
            with path.open("rb") as source:
                data = source.read(self.size + 1)
            if sha256(data).hexdigest() == self.digest:
                return data
        raise ValueError(f"Missing or unverified historical OCR file: {self.name}")


@dataclass(frozen=True)
class Profile:
    name: str
    model: Asset
    alphabet: Asset
    script: str
    threshold: int


PROFILES = {
    "hanmun_ko": Profile(
        "Old Hangul OCR (Hanmun)",
        Asset("korean.onnx", 27024221, "ee803e67fd36ceecd082762a1a2aa879047f6d1c45528d0119921b6a114624ae"),
        Asset("korean.json", 74098, "0d252ed07b34e8d7e792eb58ea6119a4ecd45a2618a1ffd9476b6667ab9bdb76"),
        r"\p{Script=Han}|[\uac00-\ud7a3]|[\u1100-\u115e][\u1161-\u11a7][\u11a8-\u11ff]?", 65,
    ),
    "koten_ja": Profile(
        "NDL Kotenseki OCR-Lite 1.4.3 (8 tiles)",
        Asset("ndl.onnx", 42442247, "fd75b2c435d053fab9f9e563393ee5b6654a41434b2358b50fb63498a2c85b79"),
        Asset("NDLmoji.yaml", 42426, "775eb37e6b09ad0a97b762d48c916c60e7ce8879a4628ddb190ce037d0a15772"),
        r"[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]", 80,
    ),
    "ppocr_zh": Profile(
        "PP-OCRv5 mobile (Nakamura ONNX)",
        Asset("PP-OCRv5_mobile_rec.onnx", 16537064, "1205c2e14cc3ecaf7a57fe14736521ded32489603c40d98e36fe4212a70d8be5"),
        Asset("PP-OCRv5_mobile_rec.dict.json", 110781, "02c0a0121c577dfa211f11de21084e3abd23478a77ea4fbdf71ee7a3e990a717"),
        r"\p{Script=Han}", 65,
    ),
}
# The brush profiles share the mobile alphabet. The upstream server model's
# character_dict has the same 18,383 entries in the same order.
PROFILES["ppocr_ink_zh"] = replace(
    PROFILES["ppocr_zh"], name="PP-OCRv5 mobile (brush, Nakamura ONNX)", threshold=85,
)
PROFILES["ppv5_srv_zh"] = replace(
    PROFILES["ppocr_ink_zh"], name="PP-OCRv5 server (brush, PaddlePaddle ONNX)", threshold=75,
    model=Asset("PP-OCRv5_server_rec.onnx", 84503027, "d9dc333c9c7b042c6dffb8e33d72b6f65c9c1d463d0a3c2f78174fea55e94752"),
)

# Keep simultaneous local requests from creating many model sessions.
_inference = Lock()


def installed(root: Path) -> list[str]:
    """Avoid loading weights during the status probe. Always verify before inference."""
    found = []
    for key, profile in PROFILES.items():
        try:
            if all((root / a.name).is_file() and (root / a.name).stat().st_size == a.size
                   for a in (profile.model, profile.alphabet)):
                found.append(key)
        except OSError:
            continue
    return found


def _normalize(image: Image.Image) -> Image.Image | None:
    gray = image.convert("L")
    low, high = gray.getextrema()
    if high - low < 24 or min(gray.size) < 4:
        return None
    # Contrast varies with aged paper. Estimate polarity relative to the crop's range.
    gray = ImageOps.autocontrast(gray, cutoff=(1, 5))
    if ImageStat.Stat(gray).median[0] < 128:
        gray = ImageOps.invert(gray)
    gray = gray.point(lambda x: min(255, int(x * 1.12)))
    return ImageOps.expand(gray, border=max(1, round(max(image.size) * .06)), fill=255)


def _brush(image: Image.Image) -> Image.Image | None:
    # Vermilion marks are close to paper in red. Use a steeper contrast
    # curve for the remaining ink without changing the saved original.
    gray = _normalize(image.convert("RGB").getchannel("R"))
    return gray.point(lambda x: max(0, min(255, (x - 64) * 1.67))) if gray is not None else None


def _probability(logits):
    import numpy as np
    return 1 / np.exp(logits - logits.max()).sum()


def _hanmun(session, image, alphabet):
    import numpy as np
    pixels = np.asarray(image.resize((64, 64)), dtype=np.float32)[None, None] / 127.5 - 1
    kind, initial, medial, final, han = session.run(None, {"x": pixels})
    if kind.argmax() == 1:
        return alphabet["한자"][han.argmax()], min(_probability(kind), _probability(han))
    jamo = "".join(alphabet[name][head.argmax()] for name, head in
                   (("초성", initial), ("중성", medial), ("종성", final)))
    return unicodedata.normalize("NFC", jamo), min(map(_probability, (kind, initial, medial, final)))


def _koten(session, image, alphabet):
    """Adapt the vertical line recognizer to one isolated occurrence without surrounding text."""
    import numpy as np
    tiles = 8
    line = Image.new("L", (image.width, image.height * tiles))
    for i in range(tiles):
        line.paste(image, (0, i * image.height))
    strip = line.transpose(Image.Transpose.ROTATE_90).resize((384, 32)).convert("RGB")
    pixels = np.asarray(strip, dtype=np.float32).transpose(2, 0, 1)[None] / 127.5 - 1
    logits = session.run(None, {"images": pixels})[0][0]
    decoded = []
    for position in logits:
        index = position.argmax()
        if not index:
            break
        decoded.append(alphabet[index - 1])
    if not decoded:
        return "", 0.
    text, count = Counter(decoded).most_common(1)[0]
    agreement = count / max(tiles, len(decoded))
    score = sum(_probability(logits[i]) for i, value in enumerate(decoded) if value == text) / count
    return text, min(score, agreement)


def _paddle(session, image, alphabet):
    import numpy as np
    width = min(320, max(1, round(48 * image.width / image.height)))
    pixels = np.zeros((1, 3, 48, 320), dtype=np.float32)
    resized = image.convert("RGB").resize((width, 48))
    pixels[0, :, :, :width] = np.asarray(resized, dtype=np.float32).transpose(2, 0, 1) / 127.5 - 1
    sequence = session.run(None, {session.get_inputs()[0].name: pixels})[0][0]
    # CTC collapses only consecutive repeats, with class zero as the blank.
    previous = 0
    tokens = []
    for position in sequence:
        index = position.argmax()
        if index and index != previous:
            tokens.append((alphabet[index - 1], position[index]))
        previous = index
    return tokens[0] if len(tokens) == 1 else ("", 0.)


def _suggestion(profile: Profile, text: str, score: float):
    confidence = int(100 * score)
    accepted = confidence >= profile.threshold and regex.fullmatch(profile.script, text)
    return {"suggestion": text if accepted else None, "confidence": confidence}


def recognize(images: Iterable[Image.Image], language: str, root: Path):
    profile = PROFILES[language]
    try:
        import onnxruntime as ort
    except ImportError as error:
        raise ValueError("Install the optional historical OCR runtime") from error
    raw = profile.alphabet.read(root)
    normalize = _normalize
    if language == "koten_ja":
        # The pinned YAML stores the entire charset on one JSON-quoted line.
        alphabet = json.loads(raw.decode("utf-8").split("charset_train: ", 1)[1])
        decode = _koten
    else:
        alphabet = json.loads(raw)
        decode = _hanmun
        if language in ("ppocr_zh", "ppocr_ink_zh", "ppv5_srv_zh"):
            alphabet.append(" ")
            decode = _paddle
            if language != "ppocr_zh":
                normalize = _brush
    with _inference:
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        options.log_severity_level = 3
        session = ort.InferenceSession(profile.model.read(root), sess_options=options,
                                       providers=["CPUExecutionProvider"])
        suggestions = []
        for image in images:
            normalized = normalize(image)
            text, score = decode(session, normalized, alphabet) if normalized is not None else ("", 0.)
            suggestions.append(_suggestion(profile, text, score))
    return {
        "engine": f"{profile.name} / ONNX Runtime {ort.__version__}",
        "language": language,
        "model_sha256": profile.model.digest,
        "alphabet_sha256": profile.alphabet.digest,
        "suggestions": suggestions,
    }

"""Install explicitly selected historical OCR models and their notices for local use."""
import argparse
from hashlib import sha256
from http.client import IncompleteRead
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from urllib.parse import quote
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/api"))
from app.services.historical_ocr import Asset, PROFILES

RAW = "https://raw.githubusercontent.com/"
NDL = RAW + "ndl-lab/ndlkotenocr-lite/008c09838cfefec8fdcac72982d5d54a5051aefc/"
KOREAN = RAW + "ysjbserver/old-hangul-OCR/2a9257c9437aaf5109af1e3af82777a408b7dc58/"
HANMUN = KOREAN + quote("모델/근대 국한문/")
PP = "https://huggingface.co/nakamura196/ppocrv5-mobile-web-onnx/resolve/dc7e2271c00d961a4c0a38dcebe23beb735ba33e/"
SERVER = "https://huggingface.co/PaddlePaddle/PP-OCRv5_server_rec_onnx/resolve/b70df217f4fd99d14f970bad092cebe7d74cc4d1/"
SOURCES = {
    "hanmun_ko": [
        (KOREAN + "LICENSE", Asset("korean.LICENSE", 1077, "1cb25d737414b22cfe3b2883802f05272b295b69684fb3c2ff4c2c78000d84cb")),
        (KOREAN + "README.md", Asset("korean.README.md", 8570, "a77dd3aebb50ee68ed308f2789aa175922b7835e0c57006f96d7f6a5022f6bdf")),
        (HANMUN + quote("글자표.json"), PROFILES["hanmun_ko"].alphabet),
        (HANMUN + quote("국한문모델.onnx"), PROFILES["hanmun_ko"].model),
    ],
    "koten_ja": [
        (NDL + "LICENCE", Asset("ndl.LICENCE", 18653, "12538e73c4a1e05fc0c0b75d9d4de657f139d94ebc5f44b03a84cc1f793358f0")),
        (NDL + "src/config/NDLmoji.yaml", PROFILES["koten_ja"].alphabet),
        (NDL + "src/model/parseq-ndl-32x384-tiny-10.onnx", PROFILES["koten_ja"].model),
    ],
    "ppocr_zh": [
        (RAW + "PaddlePaddle/PaddleOCR/v3.0.0/LICENSE",
         Asset("ppocr.LICENSE", 11376, "3840c5c0c61c294264d2dd77b8777be6ddd90121ef4e0e64abcd22edea581d6e")),
        (PP + "README.md", Asset("ppocr.README.md", 1986, "9cf2d5c8f09f5702b6c13310c870db5aae874d4558bbb9374b325098b243e75d")),
        (PP + "PP-OCRv5_mobile_rec.dict.json", PROFILES["ppocr_zh"].alphabet),
        (PP + "PP-OCRv5_mobile_rec.onnx", PROFILES["ppocr_zh"].model),
    ],
}
SOURCES["ppocr_ink_zh"] = SOURCES["ppocr_zh"]
SOURCES["ppv5_srv_zh"] = [
    *SOURCES["ppocr_zh"][:-1],  # Apache licence, dictionary credit and verified character table
    (SERVER + "README.md", Asset("server.README.md", 1770, "806a481f4c15a38feb7103a64ec0e14f83f6a211abb4b0a345bdc3b13145c821")),
    (SERVER + "inference.yml", Asset("server.yml", 148345, "2c719dba044c4e2228aef8ff92f5f575394d75d24c16de096a33b7cfd902f66d")),
    (SERVER + "inference.onnx", PROFILES["ppv5_srv_zh"].model),
]


def fetch(url, asset, directory):
    target = directory / asset.name
    if target.exists():
        asset.read(directory)
        return
    data = bytearray()
    for attempt in range(8):
        headers = {"Range": f"bytes={len(data)}-"} if data else {}
        try:
            with urlopen(Request(url, headers=headers), timeout=60) as response:
                if response.status == 200:
                    data.clear()
                elif response.status != 206 or not response.headers.get("Content-Range", "").startswith(
                        f"bytes {len(data)}-"):
                    raise ValueError("Unexpected range response")
                while len(data) <= asset.size:
                    block = response.read(min(65536, asset.size + 1 - len(data)))
                    if not block:
                        break
                    data.extend(block)
        except (OSError, IncompleteRead):
            if attempt == 7:
                raise
        if len(data) >= asset.size:
            break
    if len(data) != asset.size or sha256(data).hexdigest() != asset.digest:
        raise ValueError(f"Incomplete or unverified download: {asset.name}")
    with NamedTemporaryFile(dir=directory, delete=False) as tmp:
        tmp.write(data)
    Path(tmp.name).rename(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("profiles", nargs="+", choices=SOURCES)
    args = parser.parse_args()
    args.models.mkdir(parents=True, exist_ok=True)
    for name in args.profiles:
        print(PROFILES[name].name, flush=True)
        for url, asset in SOURCES[name]:
            fetch(url, asset, args.models)
            print(f"{asset.digest}  {asset.name}", flush=True)


if __name__ == "__main__":
    main()

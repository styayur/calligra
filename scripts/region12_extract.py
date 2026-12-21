"""Extract provisional Han occurrences from the pinned PDF facsimiles."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from http.client import IncompleteRead
from io import BytesIO
import json
from pathlib import Path
from time import sleep
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image
from pypdf import PdfReader

from region12_segment import Consensus, LIGHT_PAPER, ROOT, korean_boxes


# Commons file page ID, byte size, digest, original upload path, first and last
# PDF page (1-based). Never accept a replacement based on a filename alone.
SOURCES = {
    "164465791": (55628373, "e52c482a2af3a97da3383670f8e87b25ff3dcc35690b31c657e2634925dc0a10",
                  "6/6c/CNTS-00082399945_1_高麗史.pdf", 6, 126),
    "164465860": (61574263, "99f74174d4e88db975ee25fe28d49300cf380a2b2a422a06a45c585aba9275ac",
                  "a/a1/CNTS-00082399945_2_高麗史.pdf", 6, 140),
    "200335315": (37727414, "05e85ffcc2c18d36335aebec74ab46f6a4a4545edbc2374d7f93931d3149a045",
                  "6/6d/NPM-故書000230_明文震孟書金剛般若波羅蜜經_冊.pdf", 1, 30),
    "200326982": (49535212, "ce7f6564832cc47edc6c7c9f17c504c49f9b753c90ab3669de9fc252ad2f61d6",
                  "7/7e/NPM-中書000069_清金士松金剛般若波羅蜜經_冊.pdf", 1, 40),
    "200351280": (18551927, "98b64a1f20ce32837fa221b7db8674221a03b234c26fa08b0294d2e571e4c714",
                  "3/33/NPM-故書000810_清錢維城臨蘇軾書金剛般若波羅蜜經_冊.pdf", 1, 17),
    "200325808": (29808006, "f7d988ebe80d0baff85f3f6f5a3ca682f1811337a88030bc9842eb104ac1ad8c",
                  "d/d5/NPM-中書000027_元人金剛般若波羅蜜經_冊.pdf", 1, 19),
    "200353385": (50017887, "3a912d57fa092346ab91606b769534e604930e6f467d1146b7cf2cc758cea5ad",
                  "a/ab/NPM-故書000903_清錢陳群書金剛般若波羅蜜經_冊.pdf", 1, 49),
    "200350720": (13378137, "d0ea8c9212bd7e49ba0b48f1b77adc621470946ade1dbcebb489f4012dc92569",
                  "8/8b/NPM-贈拓000309_唐柳公權小楷書故左街僧錄大達法師玄秘塔碑銘墨拓本_冊.pdf", 1, 7),
    "200351946": (28561765, "46e46cd4112fa0cc847b0eccad0475dd8a69f59b4a1c807c8ba720c0c9358a76",
                  "f/f3/NPM-贈拓000343_唐裴休圭峰禪師碑明拓本_冊.pdf", 3, 29),
    "200352400": (44176887, "009ad313197fad46b0ac0cea7048f15b012b2a9f83f58fe7d3cc74f7435eace9",
                  "e/e0/NPM-贈拓000365_明拓唐顏真卿多寶塔墨拓本_冊.pdf", 2, 33),
    "200351494": (38326765, "2c215dfc7810971cfc17575db6985e78710c430a26fd43861fb1d42b79d5870d",
                  "e/ec/NPM-贈拓000332_唐歐陽詢九成宮醴泉銘宋拓本_冊.pdf", 2, 21),
}


def image_uri(key):
    return "https://upload.wikimedia.org/wikipedia/commons/" + quote(SOURCES[key][2])


def download(key, size):
    """Continue interrupted transfers only at the requested source byte."""
    data = bytearray()
    for attempt in range(20):
        if attempt:
            sleep(min(attempt, 8))
        req = Request(image_uri(key), headers={
            "User-Agent": "Calligra (https://github.com/styayur/calligra)",
            "Range": f"bytes={len(data)}-", "Accept-Encoding": "identity",
        })
        try:
            with urlopen(req, timeout=60) as incoming:
                if incoming.status == 200:
                    data.clear()
                elif (incoming.status != 206 or not incoming.headers.get("Content-Range", "").startswith(
                        f"bytes {len(data)}-")):
                    raise ValueError("Unexpected partial response")
                while chunk := incoming.read(min(size + 1 - len(data), 256 * 1024)):
                    data.extend(chunk)
                    if len(data) > size:
                        raise ValueError(f"Oversize source {key}")
        except HTTPError:
            raise
        except (OSError, IncompleteRead):
            if attempt == 19:
                raise
        if len(data) == size:
            return data
    raise ValueError(f"Incomplete source {key}")


def pdf(key: str, cache: Path, fetch: bool = False):
    size, checksum, _, _, _ = SOURCES[key]
    target = cache / f"{key}.pdf"
    if fetch and not target.exists():
        cache.mkdir(parents=True, exist_ok=True)
        data = download(key, size)
        if len(data) != size or sha256(data).hexdigest() != checksum:
            raise ValueError(f"Incomplete or changed upstream file {key}")
        with target.open("xb") as output:
            output.write(data)
    if target.stat().st_size != size or sha256(target.read_bytes()).hexdigest() != checksum:
        raise ValueError(f"Checksum mismatch for {key}")
    return PdfReader(target)


def page_image(reader, number):
    images = reader.pages[number - 1].images
    if len(images) != 1:
        raise ValueError(f"Unexpected PDF composition on page {number}")
    raw = images[0].data
    with Image.open(BytesIO(raw), formats=["JPEG"]) as source:
        if max(source.size) > 8192 or source.width * source.height > 16_000_000:
            raise ValueError("Oversize locator")
        return raw, np.asarray(source.convert("L"))


def extract(key, args):
    reader = pdf(key, args.cache, args.fetch)
    recognizer = Consensus(args.models)
    first, last = SOURCES[key][3:]
    result = []
    total = 0
    for number in range(first, last + 1):
        raw, pixels = page_image(reader, number)
        uses_catalogue = key.startswith("2")
        if uses_catalogue:
            from region12_segment import chinese_boxes
            boxes = chinese_boxes(pixels, key)
        else:
            boxes = korean_boxes(pixels)
        polarity = None if key in LIGHT_PAPER else uses_catalogue
        labels, counts = recognizer.extract(pixels, boxes, polarity, uses_catalogue)
        result.append(dict(number=number, page_sha256=sha256(raw).hexdigest(), counts=counts, labels=labels))
        total += sum(bool(label and label[0] and label[0] == label[2] and label[3] >= 75)
                     for label in labels) if uses_catalogue else len(labels)
        if number % 10 == 0 or number == last:
            print(key, number, "/", last, total, flush=True)
    path = args.cache / f"{key}.labels.json"
    with path.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(result, file, ensure_ascii=False, separators=(",", ":"))
        file.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="+", choices=list(SOURCES))
    parser.add_argument("--models", type=Path, default=ROOT / "work/ocr-fetched")
    parser.add_argument("--cache", type=Path, default=ROOT / "work/v12/regional")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    if len(args.source) != len(set(args.source)):
        parser.error("Duplicate document")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(lambda key: extract(key, args), args.source))


if __name__ == "__main__":
    main()

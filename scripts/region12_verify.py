"""Check a locally built regional ZIP without extracting it or starting the app."""
from __future__ import annotations

import argparse
from base64 import b64decode
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from PIL import Image


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify(path: Path):
    with path.open("rb") as stream:
        digest = sha256()
        while block := stream.read(1024 * 1024):
            digest.update(block)
    expected = f"{digest.hexdigest()}  {path.name}\n"
    check(path.with_suffix(".zip.sha256").read_text(encoding="ascii") == expected, "ZIP digest")
    with ZipFile(path) as bundle:
        names = set(bundle.namelist())
        check(len(names) == len(bundle.infolist()) <= 1000, "Duplicate or excessive ZIP members")
        check(all(not item.is_dir() and item.file_size <= 32 * 1024 * 1024 for item in bundle.infolist()),
              "Unexpected directory or uncompressed size")
        report = json.loads(bundle.read("manifest.json"))
        index = json.loads(bundle.read("pack/index.json"))
        cn = index["id"] in {"review-cn-012", "review-jcg-012"}
        check(cn or index["id"] == "review-kr-012", "Pack identity")
        allowed = {"README.md", "manifest.json", "pack/index.json"}
        if cn:
            allowed.add("CC-BY-4.0.txt")
        sums = {}
        for line in bundle.read("SHA256SUMS").decode().splitlines():
            value, name = line.split("  ", 1)
            check(name not in sums, "Duplicate receipt")
            sums[name] = value
        check(set(sums) | {"SHA256SUMS"} == names, "Unlisted ZIP member")
        pages = {}
        for name, value in sums.items():
            data = bundle.read(name)
            check(sha256(data).hexdigest() == value, f"Digest mismatch {name}")
            if re.fullmatch(r"pages/\d{9}-\d{3}\.jpg", name):
                with Image.open(BytesIO(data), formats=["JPEG"]) as scan:
                    pages[name] = scan.size
            else:
                check(not re.search(rb"(?:[a-zA-Z]:\\\\|file:///|/Users/|/home/|github_pat_)", data),
                      f"Unexpected local path or credential marker in {name}")
        seen, art, labels, used = set(), set(), set(), set()
        evidence, material, per_source = Counter(), Counter(), Counter()
        for i, chunk in enumerate(index["chunks"], 1):
            filename = f"pack/part-{i:05}.json"
            allowed.add(filename)
            check("pack/" + chunk["file"] == filename and chunk["sha256"] == sums[filename], "Chunk receipt")
            data = bundle.read(filename)
            rows = json.loads(data)
            check(all(rows[k] == index[k] for k in ("id", "name", "source", "version")), "Chunk identity")
            check(len(data) == chunk["bytes"] and len(rows["glyphs"]) == chunk["count"], "Chunk size")
            for row in rows["glyphs"]:
                meta, source, asset = row["metadata"], row["source"], row["asset"]
                page = "pages/" + meta["page_member"]
                used.add(page)
                width, height = pages[page]
                x, y, w, h = meta["source_bbox"]
                check(0 <= x < x + w <= width and 0 <= y < y + h <= height, "Outside page")
                check((w, h) == (asset["width"], asset["height"]), "Crop resized")
                check(sums[page] == meta["page_sha256"], "Page digest")
                key = Path(page).name.split("-")[0]
                record = report["sources"][key]
                check(all(source[k] == record[k] for k in ("source_checksum", "work", "source_uri",
                                                            "attribution", "license", "license_url")), "Credit")
                check(meta["glyph_review"] == "pending" and meta["history_unverified"] is True, "Review")
                matches = [score if proposal == row["character"] else 0
                           for proposal, score in (meta["hanmun_ko"], meta["ppocr_zh"])]
                kind = meta["evidence"]
                if kind == "two-model":
                    minimum = (90, 90) if cn else (80, 75)
                    check(all(a >= b for a, b in zip(matches, minimum)), "Unconfirmed model agreement")
                else:
                    check(cn and kind in {"catalogue+one", "catalogue+two"}, "Unknown evidence")
                    check(meta["matching_neighbours"] >= 4 and meta["transcription_index"] >= 0, "Anchors")
                    check(sum(score >= 80 for score in matches) == (2 if kind == "catalogue+two" else 1),
                          "Model and transcription agreement")
                per_source[key, kind] += 1
                occurrence = (meta["page_sha256"], x, y, w, h)
                check(occurrence not in seen and asset["checksum"] not in art, "Duplicate crop")
                png = b64decode(asset["url"].split(",", 1)[1], validate=True)
                check(sha256(png).hexdigest() == asset["checksum"], "Asset digest")
                art.add(asset["checksum"])
                seen.add(occurrence)
                labels.add(row["character"])
                evidence[meta["evidence"]] += 1
                material[meta["material_class"]] += 1
        check(used == set(pages) and allowed | used == set(sums), "Unreferenced or unknown file")
        check(len(seen) == index["count"] == report["count"], "Occurrence total")
        check(len(labels) == index["characters"] == report["characters"], "Character total")
        removed = 0
        for key, source in report["sources"].items():
            for kind in ("two-model", "catalogue+one", "catalogue+two"):
                check(per_source[key, kind] == source["counts"].get(kind, 0), "Source count")
            removed += source["counts"].get("crossing", 0)
        if index["version"] == "2":
            check(report["initial_count"] == removed + len(seen), "Refinement total")
        print(json.dumps(dict(pack=index["id"], occurrences=len(seen), labels=len(labels), locators=len(pages),
                              evidence=evidence, material=material, chunks=len(index["chunks"]),
                              bytes=path.stat().st_size, sha256=digest.hexdigest())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    verify(parser.parse_args().path)

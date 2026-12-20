"""Filter likely clipped strokes in the candidate packs using original page pixels."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

from historical_packs import ROOT, write_pack
from region12_pack import archive, digest


def crossing(page, box, check_rules=False):
    """Detect a stroke that continues through a crop edge, in either direction."""
    x, y, w, h = box
    if x < 3 or y < 3 or x+w+3 > page.shape[1] or y+h+3 > page.shape[0]:
        return True
    area = page[y-3:y+h+3, x-3:x+w+3]
    for view in (area, area[::-1], area.T, area.T[::-1]):
        edge = view[2, 3:-3] & view[3, 3:-3] & (view[1, 3:-3] | view[4, 3:-3])
        # Ignore isolated flecks. Require three adjacent tracks crossing the
        # boundary and extending by at least one further pixel on either side.
        if (edge[:-2] & edge[1:-1] & edge[2:]).any():
            return True
        if check_rules:
            # A fine border can run alongside a complete character without
            # crossing the box boundary. Inspect a separate interior strip.
            inset = max(4, round(.09 * (view.shape[0] - 6)))
            if view[3:3+inset, 3:-3].mean(axis=1).max() > .63:
                return True
    return False


def select(source, folder, index, report):
    last = None
    counts = {key: Counter() for key in report["sources"]}
    for i, chunk in enumerate(index["chunks"], 1):
        path = source / "pack" / f"part-{i:05}.json"
        if digest(path) != chunk["sha256"]:
            raise ValueError("Chunk changed")
        for row in json.loads(path.read_bytes())["glyphs"]:
            meta = row["metadata"]
            page = meta["page_member"]
            if not re.fullmatch(r"\d{9}-\d{3}\.jpg", page):
                raise ValueError("Unexpected locator name")
            key = page[:9]
            if page != last:
                raw = (source / "pages" / page).read_bytes()
                if sha256(raw).hexdigest() != meta["page_sha256"]:
                    raise ValueError("Locator changed")
                with Image.open(BytesIO(raw), formats=["JPEG"]) as image:
                    pixels = np.asarray(image.convert("L"))
                light_ink = meta["material_class"] == "rubbing" or key in {"200326982", "200351280"}
                ink = pixels > (102 if meta["material_class"] == "rubbing" else 120) if light_ink else pixels < 125
                last = page
                saved = False
            if crossing(ink, meta["source_bbox"], index["id"] != "review-kr-012"):
                counts[key]["crossing"] += 1
                continue
            if not saved:
                (folder / "pages" / page).write_bytes(raw)
                counts[key]["locators"] += 1
                saved = True
            counts[key][meta["evidence"]] += 1
            yield row
        if i % 10 == 0:
            print(index["id"], i, "/", len(index["chunks"]), flush=True)
    for key, values in counts.items():
        record = report["sources"][key]
        record["before_edge_check"] = record["counts"]
        record["counts"] = dict(values)


def refine(source, target):
    folder = target / source.name
    folder.mkdir(parents=True)
    (folder / "pages").mkdir()
    index = json.loads((source / "pack/index.json").read_bytes())
    report = json.loads((source / "manifest.json").read_bytes())
    if index["version"] != "1" or index["id"] not in {"review-cn-012", "review-kr-012", "review-jcg-012"}:
        raise ValueError("Expected the local first-stage candidate build")
    if index["id"] != "review-kr-012":
        (folder / "CC-BY-4.0.txt").write_bytes((source / "CC-BY-4.0.txt").read_bytes())
    checked = write_pack(folder / "pack", select(source, folder, index, report), pack_id=index["id"],
                         name=index["name"], source=index["source"], version="2")
    report.update(count=checked["count"], characters=checked["characters"],
                  initial_count=index["count"], initial_index_sha256=digest(source / "pack/index.json"))
    note = ("\nAdditional check against native page margins. Likely crossing strokes were excluded. "
            "Version 2 candidates still require visual review.\n")
    (folder / "README.md").write_bytes((source / "README.md").read_bytes() + note.encode())
    (folder / "manifest.json").write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode())
    print(checked["count"], checked["characters"], len(checked["chunks"]), flush=True)
    archive(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "work/v12/refined")
    args = parser.parse_args()
    refine(args.source, args.output)

"""Build a discovery-only index of direct Unihan relationships from a pinned archive."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIGEST = "4c93ea9c1f636451729a840978f1667a53886af37ba854fdcce109721c63d43e"
OUTPUT = ROOT / "samples/unihan.json"
PROPERTIES = ("kTraditionalVariant", "kSimplifiedVariant", "kJapaneseNewVariant",
              "kJapaneseOldVariant", "kZVariant", "kSemanticVariant")


def build(path: Path):
    if sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Unexpected Unihan.zip digest")
    with ZipFile(path) as z:
        raw = z.read("Unihan_Variants.txt")
    rows = {}
    for line in raw.decode().splitlines():
        if not line.startswith("U+"):
            continue
        key, prop, targets = line.split("\t")
        if prop not in PROPERTIES:
            continue
        char = chr(int(key[2:], 16))
        # Preserve direction and the exact property. No transitive closure or normalization.
        values = [chr(int(token.partition("<")[0][2:], 16)) for token in targets.split()]
        related = "".join(dict.fromkeys(x for x in values if x != char))
        if related:
            rows.setdefault(char, {})[prop] = related
    return {"source_uri": "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip",
            "license": "Unicode-3.0", "source_sha256": DIGEST,
            "member_sha256": sha256(raw).hexdigest(), "variants": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = build(args.archive)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
    if args.check:
        if OUTPUT.read_text(encoding="utf-8") != payload:
            raise SystemExit("Unihan lookup is stale")
    else:
        OUTPUT.write_text(payload, encoding="utf-8", newline="\n")
    print(len(data["variants"]), "keys", sum(len(s) for row in data["variants"].values() for s in row.values()),
          "directed property links", sha256(payload.encode()).hexdigest())

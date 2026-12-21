"""Split verified CODH builds into independently installable, additive browser v1 volumes."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from historical_packs import PackV1


def digest(path):
    with path.open('rb') as source:
        import hashlib
        return hashlib.file_digest(source, "sha256").hexdigest()


def compact(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def write_archive(path, parts, index, source, labels, report):
    local = dict(index, chunks=parts, count=sum(p["count"] for p in parts), characters=len(labels))
    with ZipFile(path, 'x', compression=ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("pack/index.json", compact(local))
        z.write(source / "audit.json", "audit.json")
        z.write(source / "CC-BY-SA-4.0.txt", "CC-BY-SA-4.0.txt")
        z.writestr("NOTICE.txt", "\n".join([
            report["attribution"], report["changes"], "https://creativecommons.org/licenses/by-sa/4.0/",
            "https://codh.rois.ac.jp/char-shape/", "Archive and page references in audit.json and each glyph.",
            "Install all JSON files inside pack/ together. Each volume is independent.",
            "audit.json describes the parent build, pack/index.json describes this volume.",
            "Keep the original archives to locate page images. Transcriptions may use modern spellings.",
            "解压后在素材中单独选择本卷 pack/ 内全部 JSON。各卷可独立安装，彼此叠加。", ""]))
        for part in parts:
            raw = (source / "pack" / part["file"]).read_bytes()
            if sha256(raw).hexdigest() != part["sha256"]:
                raise ValueError("Changed during packaging")
            z.writestr("pack/" + part["file"], raw)
    with ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError("ZIP CRC mismatch")
    return dict(file=path.name, bytes=path.stat().st_size, sha256=digest(path),
                count=local["count"], parts=len(parts), index_sha256=sha256(compact(local)).hexdigest())


def volumes(sources, output, max_bytes):
    if output.exists():
        raise FileExistsError(output)
    ids, masks, pages, labels = set(), set(), set(), Counter()
    entries = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / 'volumes'
        stage.mkdir()
        for source in sources:
            audit = json.loads((source / 'audit.json').read_bytes())
            raw = (source / "pack/index.json").read_bytes()
            if sha256(raw).hexdigest() != audit["index_sha256"] or audit["license"] != "CC-BY-SA-4.0":
                raise ValueError("Unverified build")
            index = json.loads(raw)
            if index["id"] != "codh-kuzushiji" or index["version"] != "v2-ink1":
                raise ValueError("Unexpected collection")
            books = '-'.join(sorted(audit['books']))
            if not books or not all(name.isascii() and name.isdigit() for name in audit['books']):
                raise ValueError("Invalid book ID")
            batch, chars, size, accepted, number = [], set(), 0, 0, 1
            for part in index['chunks']:
                file = part['file']
                if len(file) != 15 or not file.startswith("part-") or not file.endswith(".json") or not file[5:10].isdigit():
                    raise ValueError("Unexpected filename")
                path = source / "pack" / file
                if path.stat().st_size != part["bytes"] or not 0 < part['bytes'] <= min(max_bytes, 32*1024**2):
                    raise ValueError("Bad chunk size")
                if batch and size + part['bytes'] > max_bytes:
                    entries.append(write_archive(stage / f"CODH-{books}-{number:02}.zip", batch, index, source, chars, audit))
                    batch, chars, size, number = [], set(), 0, number + 1
                data = path.read_bytes()
                if sha256(data).hexdigest() != part["sha256"]:
                    raise ValueError("Chunk hash mismatch")
                pack = PackV1.model_validate_json(data, strict=True)
                if len(pack.glyphs) != part["count"] or any(getattr(pack, k) != index[k] for k in ('id','name','source','version')):
                    raise ValueError("Mismatched chunk")
                for g in pack.glyphs:
                    if g.id in ids or g.asset.checksum in masks:
                        raise ValueError(f"Duplicate occurrence or image: {g.id}")
                    ids.add(g.id)
                    masks.add(g.asset.checksum)
                    pages.add(g.metadata['page_sha256'])
                    chars.add(g.character)
                    labels[g.character] += 1
                batch.append(part)
                accepted += part['count']
                size += part['bytes']
            if not batch or accepted != index['count'] or accepted != audit['count']:
                raise ValueError("Incomplete build")
            entries.append(write_archive(stage / f"CODH-{books}-{number:02}.zip", batch, index, source, chars, audit))
            print(books, accepted, number, flush=True)
        summary = dict(count=len(ids), distinct_images=len(masks), pages=len(pages), labels=len(labels),
                       singletons=sum(n == 1 for n in labels.values()), volumes=entries)
        (stage / 'CODH-volumes.json').write_bytes(compact(summary))
        (stage / 'SHA256SUMS.txt').write_bytes(''.join(
            f"{item['sha256']}  {item['file']}\n" for item in entries).encode())
        stage.rename(output)
        return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sources', type=Path, nargs='+', help="Build folders with audit.json and pack/")
    parser.add_argument('--output', required=True, type=Path, help="Fresh destination")
    parser.add_argument('--mib', type=int, choices=range(32, 1025), metavar='32..1024', default=96)
    args = parser.parse_args()
    result = volumes(args.sources, args.output, args.mib * 1024**2)
    print({k:v for k,v in result.items() if k != 'volumes'})

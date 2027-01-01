# Local extensions and API v1

This is the 0.12 contract for the full local Python service. It adds routes under `/api/v1`. The published 0.11.0 binaries predate these routes. Project v2, the original unversioned routes, IndexedDB schema 2 and existing browser chunks remain supported. Within v1, clients should ignore new response fields. A breaking wire-format change requires a new prefix or schema number.

Search can return study records. A historical source identifies the image. It does not authenticate the transcription. Check `metadata.glyph_review` and `metadata.review_status` before using it. Both batch composition and v1 artwork creation skip pending readings unless the caller supplies the corresponding `dataset`. A work title alone does not opt in. CODH automated processing retains upstream labels. Locally confirmed crops retain their separate unverified history flag.

## A working example

Install the API dependencies with Python 3.12. From the repository root, build a pack using the existing museum fixture. The second command needs a fresh output directory. Review the [museum terms and credits](DATA_SOURCES.md#regional-study-packs) before using the confirmation flag.

```sh
python -m pip install -r apps/api/requirements.txt
python scripts/build_regional_packs.py --page wang-epitaph --output work/tutorial
cd apps/api
python -m app.cli import-pack-v1 --rights-confirmed ../../work/tutorial/wang-epitaph/part-00001.json
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Wait for Uvicorn to report that startup is complete. On the first run the server may spend time preparing bundled glyphs and indexing the local store. In a second terminal, open the repository root for the examples below.

The CLI accepts one or more explicit chunk paths. Keep the index and licence adjacent for verification. The example uses the default local SQLite store. For an isolated run, use the same absolute database and asset paths in the CLI options `--db-url`, `--assets-dir` and the server environment `CALLISTUDIO_DATABASE_URL`, `CALLISTUDIO_ASSETS_DIR`. Stop the server before importing into its database. No startup downloads are required. Do not expose this service to the Internet. The editor's personal library is a separate browser store. The narrower authenticated OCR and document Companion has its [own setup](PWA_COMPANION.md).

### Tools for scripts and agents

From the repository root, send one UTF-8 JSON object on standard input to `python scripts/calligra_tools.py`. The optional `--port` argument changes the loopback port. Each line below is an independent invocation. Responses have `status` and `result`. A failure returns a nonzero process exit status. Input is limited to 64 KiB. No tool accepts shell code, a destination path, a network host or an executable plugin.

```jsonl
{"tool":"find_variants_v1","arguments":{"character":"国"}}
{"tool":"search_glyphs_v1","arguments":{"character":"君","provenance_type":"original","limit":5}}
{"tool":"read_glyph_v1","arguments":{"glyph_id":"replace-with-id-from-search"}}
{"tool":"create_artwork_v1","arguments":{"text":"君墓銘","writing_tradition":"Chinese","dataset":"北魏王君墓誌碑額墨拓本"}}
```

A Python client can save the returned project and open it in the browser, including when disconnected.

```python
import json
from pathlib import Path
from urllib.request import Request, urlopen

payload = dict(text="君墓銘", writing_tradition="Chinese", dataset="北魏王君墓誌碑額墨拓本")
request = Request("http://127.0.0.1:8000/api/v1/works",
                  data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
with urlopen(request, timeout=60) as response:
    result = json.load(response)
if result["missing"]:
    raise ValueError(result["missing"])
with Path("museum-study.json").open("x", encoding="utf-8") as file:
    json.dump(result["project"], file, ensure_ascii=False)
```

## HTTP contract

Use the local server's [OpenAPI schemas](http://127.0.0.1:8000/openapi.json) for field types and [interactive reference](http://127.0.0.1:8000/docs) for endpoint inspection. All responses are JSON. The default prefix is configurable.

| Method and path | Operation | Semantics |
| --- | --- | --- |
| GET `/api/v1/glyphs` | `search_glyphs_v1` | Returns `items,total,offset,limit`. Offset starts at 0. Limit defaults to 60 and ranges from 1 to 200. |
| GET `/api/v1/glyphs/{glyph_id}` | `read_glyph_v1` | One stored Glyph or 404. Asset paths starting with /assets are relative to the service origin. |
| GET `/api/v1/variants?character=国` | `find_variants_v1` | Direct property → character arrays and the Unihan archive URL and SHA-256. An unknown or variation-selector sequence has empty relations. |
| POST `/api/v1/works` | `create_artwork_v1` | A Project v2 object in `project`, distinct unresolved graphemes in `missing`, and `resolved_characters,total_characters` counts. No project is saved on the server. |

Search accepts exact `character`, `calligrapher`, `style`, `dynasty`, `work`, `dataset`, `language`, `locale`, `script`, `writing_tradition`, `variant_type`, `orthography`, `period`, `region`, `provenance_type` and `designer`. Use `q` for the existing free-text search, `commercial_only=true` to require a positive grant, and `mode=strict` (default), `related` or `cross-tradition`. For comparison, retain the IDs, work, variant, source checksum and page coordinates of each selected result. Query related forms separately. Neither discovery nor composition changes the transcription.

For works, require `text` (1–1,000 code points) and `writing_tradition` (`Chinese`, `Japanese` or `Korean`). Choose `provenance_type` (`original` by default or `font` explicitly), and optional exact `dataset`, `work`, `style` and `commercial_only` (default false). The first exact local match is used, so constrain the dataset to reproduce a study. Use `vertical-rtl` (default), `horizontal-ltr` or `grid` for `layout`. Newlines divide columns or rows. Grid flattens lines and wraps at `columns` (1–50, default 6). Other whitespace is ignored. The pixel options are `cell` (48–1024, default 160), `gap` (0–500, default 12) and `margin` (0–1000, default 64). Missing positions keep their space. The HTTP route uses the local batch layout. The editor offers optical adjustments and interactive replacement.

A work requires explicit derivative and redistribution rights and a verified PNG or JPEG from the local store. Demo glyphs are ineligible. Invalid inputs, incompatible rights, unsupported assets and canvases exceeding 8,000 pixels per side or 20 million pixels return 422. The embedded image budget is 24 MiB before base64 encoding (413 on overflow). The response carries source credits. Keep credits and licence obligations with derivative works. A licence declaration alone cannot authenticate a scan.

## Data-only plugins

The interchange is UTF-8 JSON. A provider emits one or more browser schema-1 chunks. The strict Python import profile is defined by [PackV1](../apps/api/app/providers/pack_v1.py). Export its structural JSON Schema with the following command from `apps/api`. Cross-field, rights and image checks still run in the validator.

```sh
python -c "import json; from app.providers.pack_v1 import PackV1; print(json.dumps(PackV1.model_json_schema()))"
```

| Field | Requirement |
| --- | --- |
| `schema_version,id,name,version,source` | 1, a lowercase ASCII slug beginning with a letter (2–48 characters), a unique name (1–96), an ASCII version (1–32 letters, digits, dots, underscores or hyphens) and source (1–256). Keep the same header across all chunks. |
| `glyphs` | 1–256 Glyphs, up to 32 MiB per JSON file. Include the standard transform, appearance, identity, asset, source, metadata, variant, character, ID and provenance fields for browser compatibility. |
| Identity | One grapheme preserving the exact Unicode sequence. Set provenance type to original, variant type to historical, and assign a stable unique occurrence ID. Font or generated assets cannot enter this profile. |
| Source | Dataset matching the header name, work, attribution, HTTP(S) source and licence URLs without credentials, licence identifier, source SHA-256, rights booleans and writing tradition. Use canonical CC identifiers. Unknown rights stay unknown. Explicitly declare permitted derivatives, redistribution and applicable credit or share-alike requirements. |
| Asset | A still PNG as a data URI, byte SHA-256, width, height and local bbox. Maximum 16 MiB, 8192 pixels per side and 16 million pixels. Identify ink masks and other changes. |
| Metadata | Page identifier and source_bbox as integer [x,y,width,height] in the corrected source page. Pixel origin is top-left. Include page_sha256 for verified highlighting. Preserve processing, source and review history. Unverified provenance stays visible. |

An optional `index.json` repeats the header plus `count`, `characters` (distinct labels) and ordered `chunks` entries with `file,sha256,count,bytes`. Select it together with all chunks for integrity checks. Each valid browser chunk commits independently. Earlier chunks survive interruption. Repeat installation to resume. Keep receipts and licence copies. Verify the index against an independently trusted digest. The CLI validates individual chunks and checkpoints every 100 imports. Keep separate versions in different local stores or under distinct dataset names.

Use the existing [regional builder](../scripts/build_regional_packs.py) as a complete example of turning a page, a rights record and boxes into a pack. A trusted Python application can implement the following protocol without registering a global loader.

```python
from pathlib import Path
from app.providers.pack_v1 import PackProviderV1

class ArchiveAdapter:
    def chunks(self):
        for path in sorted(Path("reviewed-pack").glob("part-*.json")):
            yield path.read_bytes()

provider = PackProviderV1(ArchiveAdapter())
for record in provider.iter_records():
    print(record.character, record.variant["id"], record.metadata["source_bbox"])
```

Pass that provider to the existing `GlyphImporter.import_provider` to persist it. Only run adapters you have reviewed. Neither the browser nor server evaluates scripts from packs. No remote plugin loader is provided.

## Reproduce an independent source import

The [Lanting adapter](../scripts/lanting_provider.py) implements the same chunks protocol outside the service. It combines the [Commons scan](https://commons.wikimedia.org/wiki/File:LantingXu.jpg) with the [pinned local annotation](../tests/fixtures/historical-page/lanting-manifest.json). Check the source and local rights before confirming. This is a historical copy, with disputed attribution. The 97 hand-selected boxes have provisional readings. Only the first command retrieves an image. Reuse the cached image offline.

```sh
python scripts/lanting_provider.py --fetch --output work/lanting-example
python scripts/lanting_provider.py
cd apps/api
python -m app.cli import-pack-v1 --rights-confirmed ../../work/lanting-example
python -m app.cli import-pack-v1 --rights-confirmed ../../work/lanting-example
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a fresh store the first pass imports 97 records with 73 labels. A repeat skips 97. Leave the server running. Use these tool calls from a second terminal at the repository root, replacing the detail ID with an actual returned item ID. Expect 15 occurrences of 之 and a four-glyph project containing embedded PNGs.

```jsonl
{"tool":"search_glyphs_v1","arguments":{"character":"之","dataset":"蘭亭序（神龍本，古摹本）","limit":5}}
{"tool":"read_glyph_v1","arguments":{"glyph_id":"replace-with-id-from-search"}}
{"tool":"create_artwork_v1","arguments":{"text":"惠風和暢","writing_tradition":"Chinese","dataset":"蘭亭序（神龍本，古摹本）"}}
```

Since 0.12.0-rc.1 an argument to `import-pack-v1` may also be the **directory containing index.json**. The loader follows the listed parts only. It checks bounds, filenames, byte counts, SHA-256, collection headers and counts. Verify the index independently before import. Explicit single-file arguments keep their old semantics. An interruption may leave committed records. Rerun the same verified input to resume by occurrence ID.

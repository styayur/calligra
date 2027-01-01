# Architecture

See the [historical workbench evaluation](WORKBENCH_EVALUATION.md) for comparative scope, deployment boundaries and measured limitations.

## Core invariant

Version 0.7.0 extended the existing layers with semantic identity, cultural policy and Japanese providers. The current workbench retains React/Konva, Zustand, offline packs, Visual Profile workers/cache, composition, beam search and existing Chinese providers.

```mermaid
flowchart TD
  T[Unicode / grapheme input] --> I[CharacterIdentity + GlyphVariant]
  I --> P[Tradition / locale / script policy]
  P --> F[FontManifestProvider / HarfBuzz]
  P --> H[JapaneseHistoricalProvider / CODH]
  F --> G[Glyph + asset + source rights]
  H --> G
  G --> V[Visual Profile / content cache]
  V --> C[Candidate policy + compatibility weights]
  C --> E[Existing composition / long-roll engine]
  E --> O[Project v2 / PDF / PNG / ZIP + attribution]
```

`Glyph.character` remains plain text; `identity` captures semantic Unicode while `variant` captures visual occurrence/font identity. Indexed tradition/language/locale/script/variant/period columns support paginated corpus search. Glyph uniqueness uses identity + source + checksum, not character alone. Source/work authorship is distinct from a font designer and from the crop processing operation.

Font shapers are lazy: Python HB/FreeType for imported assets; local browser WASM HB plus canvas outlines for Japanese offline font candidates. New Chinese font imports also use HarfBuzz and FreeType. Existing stored crops retain their original pixels and provenance. Strict culture filters run before visual scoring. Explicit weights cover visual cost, locale, tradition, script, period, work and repeated-glyph variation; cross-tradition mode is opt-in. See [model](JAPANESE_GLYPH_MODEL.md), [migration](MIGRATIONS.md) and [asset tiers](asset-policy.md).

前端、项目文件和 API 永远操作 `Glyph`，而不是直接操作任意图片路径。

```ts
// Simplified view of the fields used by the editor
interface Glyph {
  id: string
  character: string
  source: { dataset, calligrapher?, style?, dynasty?, work?, license?, rights? }
  asset: { type, url, width, height, bbox }
  transform: { x, y, scaleX, scaleY, rotation, skewX, skewY }
  appearance: { opacity, blendMode }
  provenance: { type: "original" | "font" | "fallback" | "generated", confidence? }
}
```

项目中的每个字形实例额外保存 `glyph_id`，因此同一原始字形可以在一幅作品中出现多次，而几何变换不会污染字形库。

## Layers

```text
DatasetProvider
  ├── MCCDLmdbProvider
  ├── MCCDManifestProvider
  ├── NCCUCursiveProvider
  ├── CODHKuzushijiProvider
  ├── PackProviderV1
  ├── FontManifestProvider (OFL / open / non-commercial fonts)
  ├── HanziWriterProvider (fallback)
  └── future: PublicDomain / Licensed / UserUpload / Generated
             ↓
GlyphImporter + AssetStore
             ↓
SQLite Glyph Store + visual embeddings
             ↓
FastAPI Glyph / Search / Similarity / Batch API
             ↓
React + Konva 2D Composition Engine
             ↓
Project JSON + PNG + PDF + paginated PNG archive
```

Provider 只负责读取原始数据；Importer 负责校验、复制、checksum、维度、bbox、元数据 upsert。前端不知道数据来自 LMDB、字体文件、目录还是 URL。字体字形拥有独立 `font` provenance，不能与历史真迹混为一谈。

## Rights model

`glyph_sources` 保存：

- dataset
- work
- license / license_url
- source_uri
- rights：商业使用、演绎、再分发、研究使用

这是一项硬边界。后续 `GeneratedProvider` 在读取参考字形前必须检查 `derivatives_allowed`，而不是只读取图像 URL。

## Storage

MVP 使用 SQLite 与本地目录：

```text
data/calligraphy.db
data/hanzi-writer/<character>.json
samples/fonts/ofl/<family>/<font>.ttf
storage/assets/<dataset>/<first-two-checksum-digits>/<safe-name>-<first-12-checksum-digits>.ext
```

扩展路径：

- SQLite → PostgreSQL
- local assets → S3-compatible object storage
- simple LIKE search → PostgreSQL FTS / Meilisearch
- float32 BLOB embedding → pgvector

这些替换不会改变 Glyph API 的语义。

## Editor

Konva 明确用于 2D layer composition，而不是通用矢量绘图：

- `BackgroundLayer`
- `GlyphLayer`
- `SelectionLayer`（Transformer）

每个 Glyph 图片节点使用 `globalCompositeOperation`，所以 Multiply、Screen、Overlay 可以直接投影到项目 JSON。批量排版先由后端解析文字，再一次性生成多个 `GlyphInstance`，因此整批操作只占一个撤销步骤。

## Phase 1.5 structural fallback

Hanzi Writer 只提供字符结构，不承担书法风格。后端把 stroke paths 转成 SVG，写入 Glyph Store，并把 provenance 固定为 `fallback`。真正的历史字保持 `original`，AI 输出必须为 `generated`。

## Phase 2 visual similarity

`visual-geometry-256-v1` 对裁切、极性归一化后的字形计算 8×8 单元的 ink/edge 统计，生成 256 维 L2 向量。向量随 `glyph_id + model_name + source_checksum` 持久化，cosine similarity 只作为推荐信号，不修改 Glyph provenance。

该版本是离线、可复现的工程基线，不是深度语义模型。未来学习式 encoder 必须使用新的 model name，并保留旧向量以便回滚和对比。

## Deliberate non-goals before phase 3

- 不把 Hanzi Writer 冒充书法生成
- 不把相似字直接伪装成目标字
- 不把 MCCD 作为不可替换核心
- 不实现未经授权的生成式演绎
- 不实现协作和云端权限系统

## Canonical product boundaries

Calligraphy Studio is a multi-surface product with one shared project model.

| Boundary | Contract |
| --- | --- |
| Core domain | Glyph records, projects, visual profiles, long-roll composition, and deterministic exports |
| UI | `apps/web/src` React + Konva coordinates projects; extraction, feature, schema, and export rules stay shared |
| Platforms | Web/Pages, Windows PWA, Capacitor Android, and the optional local FastAPI service reuse the same domain model |
| Persistence | Browser storage/IndexedDB and optional SQLite/API storage are compatibility surfaces requiring migration or versioning |
| Assets | Source assets, generated derivatives, runtime stores, and caches remain separate; every bundled asset records source, license, rights, and checksum |
| External services | Normal editor use is local; provider acquisition is build/import-time, not a runtime cloud dependency |
| Release | A `vX.Y.Z` tag must match all platform manifests; automation builds exact tags and publishes stable assets plus `SHA256SUMS.txt` |

## Extension rules

The [local v1 contract](EXTENSIONS.md) adds versioned discovery and portable
artwork endpoints, plus a data-only adapter that feeds the existing importer.
It preserves Project v2, IndexedDB schema 2 and existing API paths.
The [historical pack pipeline](CORPUS.md) uses the same chunks in the
browser and local Python service. Exact character queries use IndexedDB cursors
and stop after the requested page. Personal-only backups omit re-installable packs.
The Unihan lookup remains separate from editorial substitutions.
See [optical placement measurements](visual-profiles.md) and the
[historical OCR evaluation](HISTORICAL_OCR.md) for the scope of development results.

- New glyph providers identify source/license/checksum and return the shared Glyph model.
- New visual features require a feature version and cache-invalidation strategy.
- New export fields require manifest/schema documentation.
- New platform shells reuse the web build and document native-only capabilities.


## Local material and typesetting workspaces

- Scan extraction works in the browser and native WebViews. The original scan is stored as a local blob keyed by SHA-256. A reviewed crop is a normal Glyph with a source checksum, image checksum, original page coordinates, processing options and explicit review status. User-supplied historical labels are unverified.
- IndexedDB library schema 2 retains private glyphs and scans from schema 1. A pack index separates installed pack metadata from per-character glyph records. Each authorized JSON chunk installs in one transaction and can be re-imported, disabled or removed. The standard Glyph fields are used for project export, composition, and font work.
- The opt-in FastAPI companion compiles outline fonts with fontTools and transforms selected DOCX/ODT text. Requests use an explicit loopback destination. The core editor, static Pages, and offline exports do not require this service.
- Office processing edits only supported XML in the main document, copies other ZIP entries unchanged, and reports missing characters and skipped complex content. Optional LibreOffice is a local renderer for screened packages. Install the target font locally for its use in generated PDFs.

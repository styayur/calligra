# Data Sources and License Audit

This file records what was actually integrated and why other links were not treated as importable data.

## Integrated

### Corpus & Aesthetics candidate

The [six-book CODH audit](CORPUS.md) includes source URLs, SHA-256 pins, rejected crops, attribution and reuse conditions. The 229,619 surviving PNGs represent 3,205 transcription labels from 951 corrected pages. All 22 local volumes retain the original book identifiers, CC BY-SA 4.0 notice and crop history.

The [Lanting adapter](EXTENSIONS.md#reproduce-an-independent-source-import) reads the [Commons image and public-domain record](https://commons.wikimedia.org/wiki/File:LantingXu.jpg#Licensing) of the [Palace Museum object](https://www.dpm.org.cn/collection/handwriting/228279.html). This is the Shenlong copy. Attribution to Feng Chengsu is disputed. The 97 manually selected coordinates, page digest and attribution are in the [annotation file](../tests/fixtures/historical-page/lanting-manifest.json). Red-channel paper and seal suppression changes the pixels. Retain the source image and consult local reuse rules for faithful reproductions. The [Cold Food test](HISTORICAL_OCR.md) is reserved for evaluation.

The [regional audit](REGIONAL_012.md) separates Chinese calligraphy and rubbings from a Korean woodblock edition in literary Chinese. Keep each archive's manifest, credits, page references and derivative notices with its crops. Both collections carry provisional machine readings. The browser installs them disabled. Enabling them permits search and comparison. Choose their dataset explicitly for automatic composition. The Python v1 works route also requires that selection.

No material from the [TKH and MTH research datasets](https://github.com/HCIILAB/TKH_MTH_Datasets_Release) was redistributed because of noncommercial research terms. An [AI Hub catalogue entry](https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&dataSetSn=504&topMenu=100) alone does not establish redistribution rights for this project. Model code, weights and training data have separate provenance. See [local recognition profiles](HISTORICAL_OCR.md#upstream-options-and-rights).

### Regional study packs

Development builds provide four optional historical studies for review. Run
`python scripts/build_regional_packs.py --fetch` from the repository root with the API
requirements installed. The command uses a fresh `work/regional` directory and verifies
the three optional Commons downloads against the SHA-256 pins below. For an offline build,
place the files in `work/snow.jpg`, `work/eonhae.jpg` and `work/korean-brush.jpg` and omit `--fetch`.
Each subdirectory contains one chunk and its index. Select both under Materials after
reviewing the rights. The built-in 20 Japanese samples stay separate.

| Record | Material and limits | Rights and source page SHA-256 |
| --- | --- | --- |
| [北魏王君墓誌碑額墨拓本](https://digitalarchive.npm.gov.tw/Collection/Detail/33675?dep=P) | Three existing labels from the left column. Seal script rubbing. White strokes inverted to black ink. | 國立故宮博物院，台北，CC BY 4.0 @ www.npm.gov.tw · `1f612ca1fa0d096a01bdc8d2efb53d9c176052e7007b3d644fdf4cdf16c55fb2` |
| [晉王羲之快雪時晴帖 冊](https://digitalarchive.npm.gov.tw/Collection/Detail/19?dep=P) · [file record](https://commons.wikimedia.org/wiki/File:晉王羲之快雪時晴帖_冊.jpg) | 21 selected provisional boxes from the right leaf. The [Palace Museum discusses its attribution and copying history](https://www.dpm.org.cn/lemmas/242518.html). The study uses a red-channel mask with partial median filtering. | 國立故宮博物院，臺北，CC BY 4.0 @ www.npm.gov.tw · retain museum credit even though the mirror identifies the scan as CC0 · `60797ad6c2f966efcf174fe7587be0404bf88f48fd3ca7d438e9378f7bee3be5` |
| [훈민정음 언해본](https://commons.wikimedia.org/wiki/File:Hunminjeongeum_Eonhae_01.jpg) · [museum record](https://archives.hangeul.go.kr/ko/M000000600/archv/ar/item/view?rcrdId=19079) | 26 selected Hanja and Hangul occurrences, 22 labels. Government of Joseon, 1568 reprint, 월인석보 vol. 1. A historical printed page. The modern ruler and blank-page label are excluded. | National Hangeul Museum via Wikimedia Commons. Public domain in the Republic of Korea and US per the file record, PD-South Korea and PD-US-expired · `75856a05ab8bfefe712112d10eee3dd2eb95c2d1eb69c120551a996f38fcfaae` |
| [金正喜 實事求是箴](https://gongu.copyright.or.kr/gongu/wrt/wrt/view.do?wrtSn=13361179&menuNo=200018) · [scan and transcription](https://commons.wikimedia.org/wiki/File:Chusa-Silsa_gusijang.jpg) | Kim Jeong-hui, Korean brush calligraphy in literary Chinese. 32 text and 5 title occurrences, 34 labels. The first character retains 攷. | Korea Data Agency via Korea Copyright Commission, GongU Madang 13361179, expired copyright, 자유이용 만료. Commons PD-Art and PD-old-100 · `392886f821a222bcd62744645e7ac0f2068260f10189d97544c63272d62c8f48` |

For the 4604 × 3525 Kim scan, choose the generated `korean-brush-locator.png`
in the page viewer. Its independently verified overview fits the browser's existing
16-million-pixel limit. Crops and coordinates retain their full source resolution.
The Korean records are separate from the Chinese studies irrespective of the script.

The [National Palace Museum terms](https://digitalarchive.npm.gov.tw/collection) distinguish
low-resolution CC0 images from higher-resolution and text materials. Both museum studies
retain [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) attribution and changes.
These packs permit adaptation and redistribution with applicable obligations. Font export
is disabled for these studies. No catalogue entry asserts an autograph or authenticates
a private scan. See [source boxes](../tests/fixtures/historical-page/), [recognition
results](HISTORICAL_OCR.md), and the [Japanese corpus](CORPUS.md).

### Variant links

The [Unicode 18.0 Unihan archive](https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip)
has SHA-256 `4c93ea9c1f636451729a840978f1667a53886af37ba854fdcce109721c63d43e`.
The discovery index preserves 19,118 directed, non-self property links on 16,422 keys.
It includes traditional, simplified, Japanese old and new, semantic and Z variants.
[UAX #38](https://www.unicode.org/reports/tr38/) explains their distinct meanings.
The index drops reference tags. Semantic relationships can depend on context.
No link authorizes automatic replacement. Check a local copy with
`python scripts/build_unihan.py work/Unihan.zip --check`.
Redistribution and modification follow the [Unicode licence](../third_party/unicode/18.0.0/LICENSE.txt).

### Yuji Japanese font pack

Official source: [Kinutafontfactory/Yuji](https://github.com/Kinutafontfactory/Yuji), commit `efec977b14b57c19eb85d468edcfbbad13139e67`; all five files report **Version 3.002**. Yuji Syuku, Mai, Boku cover kanji/hiragana/katakana and punctuation; Akari/Akebono provide historical kana font alternates in modern hiragana slots. Designer: Yuji Kataoka / Kinuta Font Factory. License: OFL-1.1. Exact paths, authorship, checksums, copyright, original OFL text and source URLs are in `third_party/japanese/yuji/provenance.json` and `samples/fonts/japanese/manifest.json`. All glyphs have `font` provenance. These fonts are not historical originals.

Reproduce source files with `python scripts/fetch_japanese_fonts.py`, then `python scripts/build_browser_fonts.py`. Each download is pinned to the reviewed commit and checksum; no upstream scripts run. Browser compressed fonts retain exact original font bytes; all platforms ship the same manifest and independently visible licences.

### CODH Japanese historical sample

Authoritative resource: [CODH / ROIS character shapes](https://codh.rois.ac.jp/char-shape/), **v2, 2019-11-11**, DOI [10.20676/00000340](https://doi.org/10.20676/00000340). Source attribution: 日本古典籍くずし字データセット (国文研所蔵／CODH加工). CC BY-SA 4.0; not MIT. Dataset transcriptions can merge kyūjitai with modern kanji and hentaigana with modern hiragana. Preserve source transcriptions and occurrence identity rather than claiming unique historical semantic mappings.

Bundled subset: 20 upstream display crops from book `200006663` (ぢぐち), selected from official [v2 archive](https://codh.rois.ac.jp/char-shape/dataset/v2/200006663.zip). Archive SHA-256: `3e47c4f1f4b12dec83732dad8e398780851751bd225114395d420857d2bb3671`. The original archive is roughly 7.71 MB; full upstream dataset ZIP is roughly 7.35 GB, which is unsuitable for platform packaging. [Provenance receipt](../third_party/japanese/codh/provenance.json) and [sample manifest](../samples/japanese/historical/sample/manifest.json) retain each original checksum, book/page/bbox, source URI and Unicode mapping. Period, language and calligrapher are unknown. Writing tradition identifies the Japanese collection, not necessarily the language of every text.

`python scripts/build_japanese_sample.py` reproducibly generates transparent masks with explicit processing notices and CC-BY-SA-4.0 derivative licence. Artwork exports containing adapted CODH glyphs include JSON/TXT attribution and complete licence; share-alike obligations stay attached. No KMNIST, Kuzushiji-49, Kuzushiji-Kanji, Kaggle mirrors or unofficial reuploads are bundled.

### Japanese historical corpus installation

Normal offline editing requires no corpus download. The default distribution includes the small historical sample. There are two optional local installation paths.

**Offline browser packs in development.** The [CODH pack builder](../scripts/build_codh_pack.py) converts three reviewed books to [schema-1 chunks](../apps/web/src/lib/glyphPacks.ts) for the workbench. After building, the editor reads those files without a running API. For a small trial, select two transcriptions from one book.

```sh
python -m pip install -r apps/api/requirements.txt
python scripts/build_codh_pack.py --download --book 200003803 --characters 御時 --output work/codh-trial
```

Verify the source and licence. In the library's optional packs section, select `index.json` together with all `part-*.json` files in `work/codh-trial/pack/`. Keep `audit.json`, the licence and source archives alongside your backups. See the [corpus guide and measured coverage](CORPUS.md) for a full build, quality exclusions and page verification.

**SQLite installation.** To retain the original upstream JPEGs in the local glyph service, import an official book directly.

```sh
pip install -r apps/api/requirements.txt
python scripts/import_codh.py --url https://codh.rois.ac.jp/char-shape/dataset/v2/200006663.zip --sha256 3e47c4f1f4b12dec83732dad8e398780851751bd225114395d420857d2bb3671 --book-id 200006663 --work ぢぐち
```

For another official v2 book/archive, supply its independently reviewed SHA-256. Do not reuse the sample checksum or invent an upstream release checksum. For fully offline import, create a schema-2 receipt next to downloaded archives and use `--manifest data/imports/receipt.json`:

```json
{"schema_version":2,"dataset_version":"v2","archives":[{"file":"200006663.zip","sha256":"3e47c4f1f4b12dec83732dad8e398780851751bd225114395d420857d2bb3671","books":{"200006663":{"work":"ぢぐち"}}}]}
```

Use `--characters あい国` or `--limit 100` for a small local corpus. Override destinations with `--db-url` and `--assets-dir`. Ctrl+C leaves committed checkpoints. Repeating the same command skips existing identity/source/checksum records. The development downloader in both paths retains incomplete transfers in checksum-specific `.part` files. Run the same command again to resume. A server returning the full file restarts the transfer. The entire ZIP must match the pinned SHA-256 before use. The importer reads archives in place and paginates local API results. No network is needed after installation.

Raw archives/receipts live under ignored `data/imports/`; runtime images under ignored `storage/assets/`. Historical original crops are `original` source records; any mask/composition records its changes. Never assign source period or calligrapher without evidence.

### NCCU Cursive Chinese Calligraphy Dataset

- Repository: https://github.com/nccuviplab/CursiveChineseCalligraphyDataset
- Images: downstream redistribution and derivative rights are unverified.
- Attribution: VIPLab, Department of Computer Science, National Chengchi University, Taipei. The publisher credits permission to reorganize and redistribute images from shufa.supfree.net.
- Local integration: obtain and authorize the files independently, then use the opt-in provider with `python -m app.cli import-cursive-nccu --root <local-directory>`. Legacy startup seeding only runs when explicitly enabled. Private import records withhold commercial, derivative and font permissions.

The repository MIT notice covers software and documentation. The earlier 30-image sample, its derived resources and its metadata are excluded from the v0.8.0 distribution. The importer uses generated fixtures for its regression tests. [Publisher README](https://github.com/nccuviplab/CursiveChineseCalligraphyDataset) · [Repository MIT notice](https://github.com/nccuviplab/CursiveChineseCalligraphyDataset/blob/master/LICENSE)

### Google Fonts OFL Calligraphy Fonts

- Sources:
  - https://github.com/googlefonts/mashanzheng
  - https://github.com/m4rc1e/zhimangxing
  - https://github.com/googlefonts/liujianmaocao
- Font families:
  - Ma Shan Zheng: brush-style 楷书
  - Zhi Mang Xing: 行书
  - Liu Jian Mao Cao: 草书
- License: SIL Open Font License 1.1
- Integration: `FontManifestProvider` converts covered characters into transparent 768×768 PNG Glyphs.
- Bundled files: TTF and the corresponding OFL text are stored in `samples/fonts/`.
- Rights metadata: commercial use, derivatives and redistribution are marked allowed, with attribution and the font-license obligations preserved.
- Provenance: these are labeled `font`, not historical originals and not AI output.

The OFL permits fonts to be used in documents without imposing OFL on the document. Distribution of modified font software or font derivatives still requires compliance with OFL terms, including reserved-name rules where applicable.

### User-provided non-commercial fonts

Non-commercial fonts are supported through the same manifest provider but are not bundled or downloaded unless their license explicitly permits redistribution.

Use `samples/fonts/noncommercial.example.json` as a template. The provider preserves fields such as:

- `commercial_use: false`
- `derivatives_allowed: false`
- `redistribution_allowed: false`
- `research_use: true`

`import-font-manifest --commercial-only` excludes entries whose license disallows commercial use. The UI displays an authorization warning for NC/ND sources. Because the source font is not redistributed, only the user-provided local path and metadata are stored in the manifest.

### Hanzi Writer Structural Data

- Repository: https://github.com/chanind/hanzi-writer-data
- Source project: Make Me A Hanzi / Arphic fonts
- Data license: ARPHIC PUBLIC LICENSE
- Integration: optional structure fallback that converts stroke paths into an SVG glyph marked `fallback`.
- License copy: `third_party/hanzi-writer/ARPHICPL.TXT`.
- Rights metadata: commercial use and redistribution are allowed by the license, but modified font/data redistributions must remain freely available under the same license and retain notices. Verify the exact obligations before distributing generated derivatives.

Hanzi Writer is not classified as AI and is never labeled as a historical original.

### MCCD

- Repository: https://github.com/SCUT-DLVCLab/MCCD
- Data license: CC BY-NC-ND 4.0, non-commercial research only.
- Integration: LMDB and manifest import providers only. No MCCD images are bundled in this repository.
- The [publisher's terms](https://github.com/SCUT-DLVCLab/MCCD/blob/main/README.md) require approved access for the archive password and limit use to non-commercial research. Its data licence restricts sharing derivatives. Existing providers are for approved local research use, and the built-in rights record forbids commercial use and derivative generation.

## Reviewed but not imported

### chenjiandongx/calligraphy and R3333333/Calligraphy-Dataset

The URLs supplied in the original brief returned HTTP 404 during the audit. No repository, release, license, or stable data format could be verified, so no code or images were imported from them.

### cnex.org.tw

At audit time this domain resolved to the CNEX documentary foundation, not the Taiwanese full-character library. The likely intended official source is CNS 11643 / 全字庫:

- https://www.cns11643.gov.tw/

It is a standards glyph resource, not specifically a cursive calligraphy corpus. Any font or glyph import should be implemented as a separate font-backed provider after checking the current Open Government Data terms.

### Kouzan Brush Font

- https://kouzan.info/
- The site did not provide a TLS connection during this audit, and no clear redistribution or commercial-use grant was verified.
- Kouzan is therefore treated as a user-supplied licensed font source, not bundled data.

### HCSU

- Repository: https://github.com/209-Tongji/HCSU
- Data license: CC BY-NC 4.0.
- The [dataset licence](https://github.com/209-Tongji/HCSU/blob/main/DATA_LICENSE) permits sharing and adaptation for non-commercial purposes with attribution, a licence link and notice of changes. Commercial use requires separate permission. The [publisher](https://github.com/209-Tongji/HCSU) also describes the data as provided for academic and non-commercial research. Calligra keeps HCSU out of public bundles and does not use it for font generation.

### BCSS

The public repository currently documents that the dataset will be released in the future and does not contain the image corpus. No dataset images were imported.


## Optional OCR models

The development Companion adds optional CPU profiles for Chinese, Japanese and Korean historical crops. See [historical OCR](HISTORICAL_OCR.md) for the pinned sources, model-specific licences, training-data caveats and observed transcription errors. The acquisition script installs upstream notices alongside the requested weights. No weights or user scans enter the public distribution.

The local OCR companion uses tesserocr 2.13.0 (MIT) with the Tesseract engine (Apache-2.0). Language weights come from [Tesseract tessdata_fast 4.1.0](https://github.com/tesseract-ocr/tessdata_fast/tree/4.1.0), Apache-2.0. Install the binding separately via apps/api/requirements-ocr.txt and configure local language files. The standard Web, Windows and Android bundles omit the OCR runtime and model files.

The single-character model is an experimental reference for modern print. Historical text still needs manual reading. Run scripts/evaluate_extraction_ocr.py to measure suggestions, accuracy and correction counts on eight synthetic Chinese glyphs and twenty CODH crops with source labels. The evaluation uses the pinned model revision 65727574dfcd264acbb0c3e07860e4e9e9b22185.

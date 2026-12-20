# Optional Japanese historical packs

This development tool builds an offline library from six books in the [CODH v2 character-shape collection](https://codh.rois.ac.jp/char-shape/). The default app still contains the [20-crop sample](DATA_SOURCES.md#codh-japanese-historical-sample) from a different book. No historical corpus, build cache or model download runs at startup.

## Build and install

The [0.12.0-rc.1 release](https://github.com/styayur/calligra/releases/tag/v0.12.0-rc.1) is the distribution point for the optional archives. The [pinned catalogue](../release/CODH-v0.12.0-rc.1.json) lists the exact volume digests and part counts. With Python 3.12 and curl available, list the volumes first. Request only the numbers you want. These examples select おらが春, the smallest new book. Repeating the command reuses matching archives and resumes incomplete transfers where the server permits it. The helper never extracts archives or imports them automatically.

```sh
python scripts/fetch_corpus_volumes.py
python scripts/fetch_corpus_volumes.py 19 --directory work/volumes
```

Volumes 1–11 carry the three original books, 12–18 carry 好色一代男, 19 contains おらが春 and 20–22 carry 椿説弓張月. If you already have the original three books you can skip volumes 1–11. The following source-build instructions work independently of release-asset availability.

Use Python 3.12 and the repository's API requirements. For a first try, the [two-character example](DATA_SOURCES.md#japanese-historical-corpus-installation) produced 170 occurrences of 御 and 時 across 47 corrected pages of 源氏物語. For the entire collection, run these commands from the repository root.

```sh
python -m pip install -r apps/api/requirements.txt
python scripts/build_codh_pack.py --download --output work/codh
```

The first three ZIPs total 621,169,009 bytes. The three additions require approximately 803 MB more. To build offline, place the files in a writable `data/imports/codh/` directory or select another directory with `--cache`. Omit `--download`. Use a new output directory for each build. Repeat `--book` to select volumes. The optional `--characters` filter matches exact upstream Unicode scalar values. For a mobile device or a short work, filter the pack before installation to save space.

1. Verify the archive URLs, expected hashes, licence and credit below. Keep the original archives for page inspection. The builder reads ZIP members in place and never executes downloaded code.
2. Keep `audit.json` and `CC-BY-SA-4.0.txt` with the generated `pack/` directory. Verify the SHA-256 of `pack/index.json` against a trusted build receipt. An index delivered by an unknown sender cannot authenticate that sender.
3. In the optional packs section of the library, confirm the rights and select every JSON file **inside** `pack/` together. The editor checks the index and validates each embedded PNG. A single part can also be installed independently, without index verification. Each part commits separately. After an interruption, reselect the same files to complete the install.
4. Choose **CODH くずし字** for search or composition. For page verification, open the source location and select the matching JPEG identified by `metadata.page_member` in its book ZIP. Coordinates use the top-left origin of CODH's corrected, split page image. A scan of the full spread may have different coordinates. The editor checks the selected JPEG against `metadata.page_sha256`.
5. Keep the original pack files separately from personal scans. The combined backup has a 192 MiB limit and a 20,000-row import limit per store. Use the personal-only option for a large installation and reinstall the pack after restoring your own material.

The [architecture](ARCHITECTURE.md) separates the browser store from the optional SQLite service. To import the processed chunks into SQLite, see the [v1 extension contract](EXTENSIONS.md). For original JPEGs and server-side indexing, follow the [source importer guide](DATA_SOURCES.md#japanese-historical-corpus-installation). Both paths retain the individual occurrence IDs.

## Provenance and rights

Each linked book page lists its data and rights. CODH publishes these character shapes under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Redistribution and adaptations are permitted, including commercial use, with credit, a licence link and change notices. Retain share-alike terms for adaptations. Credit **日本古典籍くずし字データセット (国文研所蔵／CODH加工)**, [doi:10.20676/00000340](https://doi.org/10.20676/00000340). These are historical book images. Authorship, date, handwriting style and unique historical character identity cannot be inferred from an occurrence alone. CODH's [transcription policy](https://codh.rois.ac.jp/char-shape/#notice) groups some older kanji and kana under modern labels.

The following SHA-256 values were measured on downloads from the linked official v2 endpoints. They are local pins. The publisher's DOI covers several versions.

| Volume and record | Archive | SHA-256 |
| --- | --- | --- |
| [源氏物語](https://codh.rois.ac.jp/char-shape/book/200003803/) | [200003803.zip](https://codh.rois.ac.jp/char-shape/dataset/v2/200003803.zip) | `8bff12c5e246cffb837b769fafe3e1ee30062d946c6ad8b5ccfc0a4a20daa9f0` |
| [雨月物語](https://codh.rois.ac.jp/char-shape/book/200014740/) | [200014740.zip](https://codh.rois.ac.jp/char-shape/dataset/v2/200014740.zip) | `ba9ca1cf827915ca3bdf33e5fd43dc4373a4b3e18e91e22fb9c15c69a3282aa6` |
| [浮世風呂](https://codh.rois.ac.jp/char-shape/book/200015779/) | [200015779.zip](https://codh.rois.ac.jp/char-shape/dataset/v2/200015779.zip) | `8047355dfc968bb9b664c2c6e3c870567e0bdd9c98f4c286187b715307d4115c` |
| [好色一代男](https://codh.rois.ac.jp/char-shape/book/200003076/) | [200003076.zip](https://codh.rois.ac.jp/char-shape/dataset/v2/200003076.zip) | `c9f708b136ed86e4b24fb824431e5969fcfeb0dca92b1ee0fb698bc1d19ff955` |
| [おらが春](https://codh.rois.ac.jp/char-shape/book/200003967/) | [200003967.zip](https://codh.rois.ac.jp/char-shape/dataset/v2/200003967.zip) | `bd764390f8a8a089ee7750b13d07ed2e7072131e37199e62585e056b5f7df02a` |
| [椿説弓張月](https://codh.rois.ac.jp/char-shape/book/200004148/) | [200004148.zip](https://codh.rois.ac.jp/char-shape/dataset/v2/200004148.zip) | `bbde34eb7d5cc38be62262b46405b2dcb4329e0696557ab2da443ea664220793` |

## Added in 0.12.0-rc.1

| Book | Coordinate rows | Accepted | Held | Corrected pages |
| --- | ---: | ---: | ---: | ---: |
| 好色一代男 | 63,959 | 63,885 | 74 | 282 |
| おらが春 | 11,197 | 11,178 | 19 | 73 |
| 椿説弓張月 | 38,565 | 38,318 | 247 | 124 |
| Additions | 113,721 | 113,381 | 340 | 479 |

The new builds excluded 338 small crops, one dense crop and one out-of-page box. The last is isolated by exact coordinates in the pinned 好色一代男 release. Any other out-of-page rectangle stops the build. For 椿説弓張月 the catalogue lists 38,572. Only the 38,565 rows present in the pinned coordinate file enter the denominator. Total accepted across both rounds is 229,619 of 230,066. Counts refer to occurrences. They exclude fonts, the built-in sample and all other collections.

For a smaller incremental download, repeat the first command for each desired book ID. Supply one or more non-overlapping build folders to the second command. A complete six-book build can be passed as a single folder.

```sh
python scripts/build_codh_pack.py --book 200003967 --download --output work/oraga
python scripts/corpus_volumes.py work/oraga --output work/mobile --mib 96
```

Each ZIP includes a volume-specific index and the complete parent audit, notice and licence. Check its SHA-256 against a trusted catalogue. Extract **one volume at a time** into a separate directory. Install all JSON files inside its pack folder together. Counters apply to the selected volume during installation and to the entire installed collection in the library. The 96 MiB target applies to the sum of uncompressed parts per ZIP. It is not a guarantee of device storage space. Use a smaller target or filter characters before building on constrained devices.

Pausing completes the current part. Selecting the same volume again hashes each part, including previously installed ones. The app skips decoding only when the index, hash, count and local transaction receipt agree. Deleting the collection clears its receipts. Backups contain no trusted installation receipts. The first indexed import after an older installation or a restore validates the images again. Updates within the same collection are additive. New versions or rights changes require a new ID or deliberate removal and replacement. Keep a personal-only backup first.

The Windows cross-book validation run checked 229,619 distinct occurrence IDs and 229,619 distinct PNG SHA-256 values, 951 source page digests and 3,205 labels including 620 singletons. The original build plus three new individual book builds generated 22 ZIPs totalling 1,135,115,762 bytes at the default target. ZIP timestamps and order may vary across rebuilds. Compare the embedded part hashes and pinned sources when reproducing. A second pass on a different crop of the same writing may have a different digest.

## Original three-book baseline

The local Windows build used Python 3.12.16 and Pillow 13.0.0. Each occurrence carried a distinct ID, original JPEG checksum and PNG checksum. The counts exclude the bundled sample and all fonts.

| Book | Coordinate rows | Accepted | Held for review |
| --- | ---: | ---: | ---: |
| 源氏物語 | 11,132 | 11,131 | 1 |
| 雨月物語 | 44,832 | 44,779 | 53 |
| 浮世風呂 | 60,381 | 60,328 | 53 |
| Total | 116,345 | 116,238 | 107 |

Across 472 corrected page images, the accepted occurrences represent **2,539 distinct transcription labels**. Of these, 203 appear in all three books, 957 in two books and 1,379 in one book. The accepted occurrences include 79,063 hiragana, 31,109 Han, 4,038 katakana and 2,028 outside those script categories. This measures Japanese collection coverage. Shared Han characters supply no evidence of Chinese or Korean origin.

The [builder](../scripts/build_codh_pack.py) compares every crop with the declared dimensions and page bounds. It derives a grayscale alpha mask at native size using the 2nd and 90th percentiles of intensity, reserving the brightest tenth of the contrast range for paper texture. It removes repeated source rectangles and identical mask hashes. This run found no exact duplicates. It held back 78 crops with an edge below 12 pixels, 26 with dark coverage above 72% and three with contrast below 48 levels. The audit retains each rejected occurrence and reason. The accepted records carry `review_status=automated`. Connected strokes, faint ink and marks from adjacent characters remain possible. Check a crop against the page before editorial use.

To check paper removal, we compared the first eight crops from parts 1, 24, 44, 90, 105, 219, 331 and 425 with the [fixed threshold used by the bundled sample](../scripts/build_japanese_sample.py). Across these 64 crops and 519,103 pixels, the fully transparent fraction rose from 0% to 54.23%. The fraction at alpha 128 or above changed from 23.84% to 23.99%. These measurements describe transparency on the selected crops. They cannot establish transcription accuracy, stroke completeness or artistic quality.

The [schema-1 writer](../scripts/historical_packs.py) packs at most 256 occurrences and 32 MiB per part. The complete three-book run produced 455 chunks, totalling 1,033,923,087 bytes. The largest part was 5,297,007 bytes. The index SHA-256 for this build is `8f1e8759083aed41f3547aa2eadb994687c39c51828f28cfa77adb978dfdb3be`. Re-encoding PNGs with different image libraries may change derived hashes. Check source ZIP pins independently.

## Recheck a generated pack

With the web dependencies, Python Playwright and Chromium installed, run the browser regression from the repository root. It bundles the workbench's pack parser and storage modules into a clean Chromium profile. No running server or network access is needed. This covers installation, reimport of the first part, bounded search and disabling and enabling the pack. It does not exercise the installed Android app.

```sh
python scripts/test_corpus_browser.py work/codh-trial/pack
```

For the 170-occurrence trial, Chromium returned 170 after both the initial installation and reimport. A separate SQLite run using `import-pack-v1` imported 170 records, then skipped all 170 on the second pass. Both SQLite runs recorded zero failures.

For the full run, the local Chromium 161.0.8219.4 harness installed all 455 parts into IndexedDB in 277.062 seconds. The count stayed at 116,238 after reinstalling part 1. A 12-result search for い included occurrences from all three books. An unfiltered page returned 24 records with a 24-record limit. Disabling the pack returned zero matches and re-enabling it restored the first result. Separately, the Python v1 validator decoded all 116,238 PNG records and the integrity check matched every part to the index. These are local module tests. Device storage quotas and installation times vary.

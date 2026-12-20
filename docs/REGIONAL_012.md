# Chinese and Korean research packs for 0.12

These optional collections contain **machine-labelled candidates awaiting review**. The underlying images come from historical documents. Labels can be wrong, and even a correctly labelled crop can include a ruling line, damaged strokes or parts of a neighbour. The packs are unsuitable as ground-truth OCR test sets. The counts below measure distinct source occurrences and proposed Unicode readings. Keep these figures separate from manually checked crops, the [Japanese collection](CORPUS.md) and modern fonts.

## Installation and inspection

1. Compare the ZIP hash with the independent release receipt. Unzip locally. Keep `README.md`, `manifest.json`, the licence and the `pages` directory together with the pack.
2. In the library, review the source terms and select `pack/index.json` and **all** the `pack/part-*.json` files together. Install each collection separately. The packs are intended for explicit study sessions. Use a private-only backup for your own scans and reinstall large packs separately.
3. Select a proposed character, open the source location and choose the JPEG named by `metadata.page_member`. The page digest is checked before drawing the box. Inspect its label, stroke boundaries and any adjacent traces. For a personal entry, open the original scan in Materials, adjust the box and confirm a reading before saving.

The [Pack V1 contract](EXTENSIONS.md) is unchanged. Each occurrence retains a Commons file ID, one-based PDF page, native top-left `[x,y,width,height]` rectangle, PDF hash, JPEG hash, processed PNG hash, source URL, attribution, changes and reuse terms. `glyph_review=pending` and `history_unverified=true` apply even when two recognizers and a catalogue agree. The ZIP includes only the source JPEGs referenced by accepted candidates. There are no model weights, scripts, full PDFs, private scans or accounts in the archive.

## Build observations

The first pass evaluated 35,810 proposed cells in two Korean volumes and 35,456 in eight Chinese albums. The counts include only the boxes returned by the layout detectors. A page that fails panel detection contributes no boxes. These ratios measure filtering yield. They do not measure recall over the original books.

| First-stage collection | Occurrences | Proposed characters | Locator pages | Evidence |
| --- | ---: | ---: | ---: | --- |
| Korea | 14,704 | 1,389 | 236 | 14,704 two-model |
| China | 12,447 | 911 | 214 | 6,888 catalogue + two models, 5,016 catalogue + one, 543 two-model only |
| Chinese supplement | 662 | 401 | 20 | 383 catalogue + two models, 268 catalogue + one, 11 two-model only |

The first-stage Chinese result comprised 10,261 brush occurrences and 2,186 rubbings. Checking source context on the initial samples revealed cropped ends on thin strokes even where two models agreed. The [second pass](../scripts/region12_refine.py) returns to the native JPEG and rejects likely continuations across any side of a box. It requires at least three adjacent pixels crossing the boundary, each with ink one more pixel inside or outside. On Chinese albums, a high-density rule parallel to the edge within the outer 9% also disqualifies a crop. This can discard authentic strokes close to a margin. Faint strokes, small fragments and damaged originals can still evade the test.

Version 2 is a strict subset of the initial build. It preserves the labels, source boxes and pixel data of surviving records. Both versions share the same pack IDs. Install only one version per library. Retain the first-stage archives separately for audit and compare `before_edge_check` with `counts` in the refined manifests. The two stages must never be added together.

| Refined pack | Occurrences | Proposed characters | Locator pages | Chunks | Evidence |
| --- | ---: | ---: | ---: | ---: | --- |
| `review-kr-012` | 10,145 | 1,252 | 236 | 40 | 10,145 two-model |
| `review-cn-012` | 9,847 | 842 | 213 | 39 | 5,750 catalogue + two, 3,622 catalogue + one, 475 two-model only |
| `review-jcg-012` | 593 | 372 | 20 | 3 | 348 catalogue + two, 235 catalogue + one, 10 two-model only |

The refined Korean pack consists of printed Hanja. The eight-album Chinese pack contains 8,012 brush occurrences and 1,835 rubbings. The margin test removed 4,559 and 2,600 candidates respectively.

The ninth album uses a separate detector for the bright vertical rules mounted around the text of 九成宮醴泉銘. The first generic panel detector found only 28 usable cells across its 20 selected pages and was rejected. Following the mounted rules yielded 1,120 proposed cells. The same margin check excluded 69 of the 662 first-stage candidates. Across both refined Chinese packs, the combined count is **10,440 occurrences with 992 proposed characters**. The combined records have 10,440 distinct occurrence IDs and 10,440 distinct PNG hashes. They include 8,012 brush crops and 2,428 rubbings. Of these, 9,955 have model support for a locally aligned catalogue reading, and 485 rely on two-model agreement alone.

An exploratory visual check of 40 refined records from each main pack found one fine stroke ending cut short per sample. The Chinese sample also had six instances of adjacent marks. Initial readings agreed with 40 of 40 Chinese suggestions and 38 of 40 Korean suggestions. These small, model-assisted checks do not establish recognition accuracy. The separate 九成宮 supplement was outside those two samples.

| Local version 2 ZIP | Bytes | SHA-256 |
| --- | ---: | --- |
| `calligra-review-kr-012.zip` | 143,347,577 | `b261a3ae1db653359f04a07f5cd626c24226eb7c62c1ab3da075f9f0597d458c` |
| `calligra-review-cn-012.zip` | 323,378,908 | `c8a76b48215c82eea36f63a467126fcd5d6b73fd5df83ef8c81fcc8f2121f90b` |
| `calligra-review-jcg-012.zip` | 48,638,564 | `ca45dd6f4865638a68036f4569edbf05d1465b4d23b9bcf03a18477f9e2da678` |

## Editions and rights

The [National Palace Museum's image and text terms](https://digitalarchive.npm.gov.tw/opendata/Pub/Detail/14560?dep=P&mode=full) cover its medium-resolution image tier and catalogue text under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This build uses that tier. The museum's item-level attribution has been checked against each Commons file and the rights appendix in the downloaded PDF. Keep the exact credit, licence link and changes notice with reuse. The underlying historic works and the digital publication have different provenance. The album titles below link to the museum's catalogue. Commons upload paths, byte sizes, selected pages and SHA-256 pins are in [the acquisition script](../scripts/region12_extract.py).

| File ID | Album | Material | PDF pages |
| --- | --- | --- | --- |
| 200335315 | [明文震孟書金剛般若波羅蜜經](https://digitalarchive.npm.gov.tw/opendata/Pub/Detail?id=2608&dep=P&mode=full) | brush | 1–30 |
| 200326982 | [清金士松金剛般若波羅蜜經](https://digitalarchive.npm.gov.tw/opendata/Pub/Detail?id=1588&dep=P&mode=full) | brush | 1–40 |
| 200351280 | [清錢維城臨蘇軾書金剛般若波羅蜜經](https://digitalarchive.npm.gov.tw/opendata/Pub/Detail?id=3017&dep=P&mode=full) | brush copy by 錢維城 | 1–17 |
| 200325808 | [元人金剛般若波羅蜜經](https://digitalarchive.npm.gov.tw/opendata/Pub/Detail?id=36412&dep=P&mode=full) | brush, maker unspecified | 1–19 |
| 200353385 | [清錢陳群書金剛般若波羅蜜經](https://digitalarchive.npm.gov.tw/opendata/Pub/Detail?id=3109&dep=P&mode=full) | brush | 1–49 |
| 200350720 | [唐柳公權小楷書故左街僧錄大達法師玄秘塔碑銘墨拓本](https://digitalarchive.npm.gov.tw/opendata/Pub/Detail?id=29090&dep=P&mode=full) | rubbing | 1–7 |
| 200351946 | [唐裴休圭峰禪師碑明拓本](https://digitalarchive.npm.gov.tw/opendata/Pub/Detail?id=20332&dep=P&mode=full) | rubbing | 3–29 |
| 200352400 | [明拓唐顏真卿多寶塔墨拓本](https://digitalarchive.npm.gov.tw/opendata/Pub/Detail?id=33063&dep=P&mode=full) | rubbing | 2–33 |
| 200351494 | [唐歐陽詢九成宮醴泉銘宋拓本](https://digitalarchive.npm.gov.tw/opendata/Pub/Detail?id=20595&dep=P&mode=full) | separate rubbing supplement | 2–21 |

The Chinese collection contains five versions of the same sutra. They provide comparisons of handwriting and distinctions between copies, with highly repetitive vocabulary. The Tang names and periods on the rubbings refer to their inscriptions. They do not date the paper impressions. The scripts exclude the calibration strips, target labels and catalogue pages from glyph extraction by using edition-specific geometry. The catalogue transcription can be partial. In particular, the 錢陳群 album points to an appendix for its continuation.

The Korean collection uses the [National Library of Korea record CNTS-00082399945](https://nl.go.kr/NL/contents/search.do?#viewKey=CNTS-00082399945&viewType=C), a 2002 facsimile of a historical woodblock edition of **高麗史** held at 프랑스동양언어문화학교. The Commons pages for [volume 1](https://commons.wikimedia.org/wiki/File:CNTS-00082399945_1_高麗史.pdf#Licensing) and [volume 2](https://commons.wikimedia.org/wiki/File:CNTS-00082399945_2_高麗史.pdf#Licensing) identify the mechanical scans as public domain under PD-scan and PD-South Korea. See the [edition history](https://www.kci.go.kr/kciportal/landing/article.kci?arti_id=ART001898033). The exact impression date remains unspecified. Reusers should check the public-domain status applicable in their jurisdiction. These are printed Korean historical Hanja. No Hangul or handwritten Korean claim follows from this source. The first volume uses PDF pages 6–126 and the second uses 6–140.

The [AI Hub collection](https://www.aihub.or.kr/aihubdata/data/view.do?aihubDataSe=ty&currMenu=116&dataSetSn=603&topMenu=100) requires controlled access. The [OKHC repository](https://github.com/seyoungsong/OKHC) concerns historical texts with noncommercial terms. Neither supplies scans for these packs. The optional recognition profiles retain their separate [model and training-source notices](HISTORICAL_OCR.md).

## Filtering and reproducibility

The [segmenter](../scripts/region12_segment.py) reads the embedded JPEG and uses the edition's panel positions, pitch, ink polarity and local whitespace. It rejects weak contrast, implausible density, clipped borders and low extent. Only a temporary OCR tile is squared. The stored alpha mask retains the native crop dimensions, with local contrast adjustment and limited removal of isolated vertical edge marks on the woodblock scans. Each pack rejects exact duplicate processed PNGs and duplicate occurrence identifiers. Similar handwriting and repeated words in distinct positions remain separate. No fuzzy deduplication or palaeographic authentication is claimed.

The two CPU recognizers use the pinned Hanmun and PP-OCRv5 mobile assets. PP-OCRv5 is run with a 48-pixel square on a 64-pixel-wide input, followed by greedy CTC decoding and rejection of multi-token results. The percentages stored with a candidate are model scores. They have no calibrated accuracy interpretation.

- Korean candidates require exact Han agreement with scores of at least 80 and 75 respectively.
- For the Chinese [catalogue check](../scripts/region12_catalogue.py), the normalized reference contains ideographs, lacunae and replacement characters from the PDF transcription. A candidate can match it only through a model reading scoring at least 80. A unique local offset requires agreement from at least four **other** cells among the ten before and ten after. A contradictory reading or already-used reference position is rejected. The zero-based `transcription_index` refers to this normalized sequence. `catalogue+two` and `catalogue+one` count the models supporting the exact catalogue character at that threshold.
- Where the alignment is ambiguous or unsupported, the Chinese `two-model` group requires identical readings with both scores at least 90. An additional margin check discards crowded edges. Neither the reference nor a model can supply pixels missing from the source.

Use a fresh Python 3.12 environment. These are optional local tooling dependencies. Run the following from the repository root, omitting an extraction or packaging command if you need only one region. The initial acquisition is explicit. For offline runs, supply the pinned PDFs as `work/v12/regional/<file-id>.pdf`, keep the verified models, and omit `--fetch`. Each completed extraction writes a local label file. Repeat only unfinished IDs. Use a fresh cache and output directory for a complete rebuild.

```sh
python -m pip install -r apps/api/requirements.txt -r apps/api/requirements-historical-ocr.txt pypdf==6.14.0
python scripts/fetch_historical_ocr.py --models work/ocr-fetched hanmun_ko ppocr_zh
python scripts/region12_extract.py --fetch 164465791 164465860
python scripts/region12_extract.py --fetch 200335315 200326982 200351280 200325808 200353385 200350720 200351946 200352400
python scripts/region12_extract.py --cache work/v12/regional/jcg --fetch 200351494
python scripts/region12_pack.py kr
curl --fail --location https://creativecommons.org/licenses/by/4.0/legalcode.txt --output work/v12/regional/CC-BY-4.0.txt
python scripts/region12_pack.py cn --cc work/v12/regional/CC-BY-4.0.txt
python scripts/region12_pack.py jcg --cache work/v12/regional/jcg --cc work/v12/regional/CC-BY-4.0.txt
python scripts/region12_refine.py work/v12/calligra-review-kr-012
python scripts/region12_refine.py work/v12/calligra-review-cn-012
python scripts/region12_refine.py work/v12/calligra-review-jcg-012
python scripts/region12_verify.py work/v12/refined/calligra-review-kr-012.zip
python scripts/region12_verify.py work/v12/refined/calligra-review-cn-012.zip
python scripts/region12_verify.py work/v12/refined/calligra-review-jcg-012.zip
```

The scripts pin original PDFs before parsing and the [builder](../scripts/region12_pack.py) checks the exact CC licence file. Local inference may differ across CPU kernels. Compare the label digests and filter counts in `manifest.json` as well as the final archive receipt. Build from trusted local intermediates. A checksum beside an unknown archive cannot authenticate its publisher. The [verifier](../scripts/region12_verify.py) checks archive contents, credits, page and asset digests, coordinates, occurrence uniqueness and totals. It cannot decide whether a historical reading is correct.

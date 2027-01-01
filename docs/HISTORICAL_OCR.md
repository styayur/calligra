# Historical extraction and OCR evaluation

Source builds now use libvips and NumPy for crop preparation. The results below describe the original runs. Interpolation can change confidence scores. For comparisons, retain the original crop bytes, model digests and thresholds.


Use the original scan, choose a text region and review each crop against the original before confirming a transcription. Regular inscription panels can be divided into rows and columns. For connected kana, use one region and confirm the full sequence. The personal library retains the scan digest, pixel coordinates, processing settings and transcription. The projection and guided grid tools produce unlabelled suggestions. Choose Original to preserve the crop pixels, or preview the mask before using it.

## Optional historical suggestions in development

The local Companion uses CPU inference for single-character crops. The v0.11.0 release supported the modern print route. Use the [0.12.0 source](../release/RELEASE_NOTES_0.12.0.md) for the historical profiles below. Install the weights separately.

From the repository root, using Python 3.12, install the optional runtime and download the desired profiles once. Omit profiles you do not need. Keep the downloaded licences, training-source credits and model files together for local use.

```sh
python -m pip install -r apps/api/requirements-companion.txt -r apps/api/requirements-historical-ocr.txt
python scripts/fetch_historical_ocr.py --models work/ocr-models koten_ja hanmun_ko ppocr_zh ppv5_srv_zh
python -I apps/api/launch_companion.py --ocr-model-dir work/ocr-models --origin http://127.0.0.1:5178
```

Use the exact origin serving your [local Web build](PWA_COMPANION.md). In Materials, open a scan, select the writing tradition, mark one glyph per crop and open the recognition controls. Enter the local connection code and select the historical material type. Each run skips labelled boxes and connected kana. Review the suggested text alongside the original. Accept, correct or type it, then move to the next unreviewed glyph. Only confirmed text is saved. A saved recognition record retains the engine, model and alphabet digests, original suggestion, score and whether the confirmed transcription differs. A null suggestion requires manual entry. Changing a crop discards its prediction.

The authenticated loopback `POST /api/workbench/scan-recognition` accepts the profile ID as `language` and a `crops` list of 1–200 base64 PNGs, at most 384 pixels per side and 32 MiB per request. The existing Tesseract IDs remain valid. The Companion checks each historical model and alphabet against [pinned SHA-256 values](../apps/api/app/services/historical_ocr.py) before inference. It loads local files only. All acquisition URLs and notice digests are in the [download script](../scripts/fetch_historical_ocr.py).

## Vertical scrolls and brush recognition in 0.12 development

For an upright landscape scan, choose vertical writing from right to left, then **Locate scroll columns**. Start with dark ink on paper. Auto assumes dark ink for this tool. Choose light ink explicitly for reversed scans. The locator suppresses many vermilion seals in the red channel, estimates column spacing from the autocorrelation of projected ink, and divides each column at low-ink rows using dynamic programming. It samples the long side at up to 2,000 pixels. Mixed column sizes, illustrations, continuous strokes and very small text can produce missing or extra boxes. The projection and local contrast tools remain available.

Each scroll section starts with at most 100 boxes in approximate reading order. Switching sections keeps edits in memory. Recognition and saving affect the selected section only. Check the original crop, use **Accept and continue** for a correct suggestion, or type the reading and press Enter to advance. Save each section before leaving Materials. Unconfirmed boxes are omitted. On a large scan the initial whole-page crop may exceed the single-glyph preview limit. Run the locator before previewing individual characters.

In Chinese historical mode the recognition model selector lists available profiles. The existing `ppocr_zh` remains the default where installed. Its 16.5 MB weights also enable `ppocr_ink_zh` with no second download. The optional `ppv5_srv_zh` uses 84.5 MB of weights and runs on the same local CPU. Both brush profiles normalize the red channel and apply stronger contrast. They accept a single Han character at 85 and 75 points respectively. Choose the larger model for more suggestions on the tested scrolls. The conservative mobile profile dropped many low-resolution glyphs. Compare traditional forms against the scan even at high scores.

### Evaluation of the two scrolls

The [Lanting preface](../tests/fixtures/historical-page/lanting-manifest.json) was a development page. The separate [Cold Food Observance](../tests/fixtures/historical-page/hanshi-manifest.json) by Su Shi was held out from model selection and locator tuning. We fixed its 50 boxes before running either algorithm. They follow the first six columns through 殊, counting written glyphs once at repetition marks. Small characters and clipped edges remain. Readings were checked visually against the [National Palace Museum catalogue, Taipei, CC BY 4.0](https://digitalarchive.npm.gov.tw/Collection/Detail?dep=P&id=14714). The [2007 Commons scan](https://commons.wikimedia.org/wiki/File:Su_Shi-_Huangzhou_hanshi_tie.jpg) is marked PD-Art. Check local reproduction rights. Only coordinates and readings are supplied. All reference labels still need independent human review.

Chromium on Windows, default ink settings. Each row reports one-to-one matches at IoU ≥ 0.5, assigning the largest overlaps first. The equal-budget column limits the scroll method to its first 50 proposals. The other scroll column uses every section. Both pages are partially annotated, so unmatched proposals cannot measure false positives.

| Page | Labels | Local contrast, 50 proposals | Scroll, first 50 | Scroll, all | Section sizes |
| --- | ---: | ---: | ---: | ---: | --- |
| Lanting, 4513 × 1480 | 97 | 9 | 15 | 92 | 100, 100, 100, 22 |
| Cold Food, 2090 × 295 | 50 | 5 | 20 | 20 | 100, 50 |

Every triplet below gives **exact / wrong / abstained**. The first four rows use reference boxes. The last two use the browser's matched proposals cropped from the original scans with Pillow. Misses appear separately and count against end-to-end accuracy. The three profiles reuse the same observations.

| Page and crop source | Missed | Original mobile | Brush mobile | Brush server |
| --- | ---: | ---: | ---: | ---: |
| Wang heading, reference | 0 | 0 / 0 / 3 | 0 / 0 / 3 | 0 / 0 / 3 |
| 快雪時晴帖, reference | 0 | 9 / 2 / 10 | 8 / 1 / 12 | 13 / 2 / 6 |
| Lanting, reference | 0 | 67 / 4 / 26 | 73 / 2 / 22 | 74 / 4 / 19 |
| Cold Food, reference | 0 | 18 / 5 / 27 | 13 / 2 / 35 | 20 / 2 / 28 |
| Lanting, automatic | 5 | 68 / 5 / 19 | 71 / 1 / 20 | 72 / 4 / 16 |
| Cold Food, automatic | 30 | 5 / 1 / 14 | 1 / 1 / 18 | 9 / 2 / 9 |

On the held-out page the server profile returned 20 correct suggestions out of 22 on reference crops (90.9% of suggestions, 40% of labels). Automatic localization plus that model recovered 9/50 (18%). The long descending strokes and low-resolution boxes remain difficult. The high result on Lanting (72/97 end to end) should not be generalized to other hands or scans.

### Training overlap and reproducibility

The [scroll evaluator](../scripts/evaluate_scroll_ocr.py) pins scan digests, checks for repeated scan or encoded crop digests across all four Chinese groups and emits per-box assignments, predictions and model digests. No duplicates were found across these groups. This check detects identical inputs only. It cannot identify resized copies or reconstruct upstream training sets.

| Model family | Overlap audit |
| --- | --- |
| PP-OCRv5 | The [mobile](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_rec) and [server](https://huggingface.co/PaddlePaddle/PP-OCRv5_server_rec_onnx) cards report ancient-text and handwriting evaluation. Neither supplied an image-level training manifest for comparison. Public scans of both scrolls predate these weights. Exposure to either work is unknown. |
| NDL Kotenseki OCR-Lite | The [Lite implementation](https://github.com/ndl-lab/ndlkotenocr-lite/blob/master/README.md) uses PARSeq. The [NDL research report](https://lab.ndl.go.jp/data_set/r4_koten/) describes CODH-derived synthetic lines in the related TrOCR project. It does not establish exact PARSeq training membership. Treat all CODH scores as possible source overlap. |
| Old Hangul OCR | The [training credits](https://github.com/ysjbserver/old-hangul-OCR/blob/2a9257c9437aaf5109af1e3af82777a408b7dc58/README.md) identify corpora but leave individual page membership unresolved. The National Library periodical subset is later than the two test works. Korean Wikisource and AI Hub overlap remains unknown. |

After installing the API, optional runtime, Playwright and Chromium, serve the offline build at the stated loopback origin. Prepare the regional images with `python scripts/build_regional_packs.py --fetch`. The commands below use the pinned model installation above.

```sh
python scripts/lanting_provider.py --fetch
python scripts/evaluate_scroll_ocr.py --url http://127.0.0.1:5178 --models work/ocr-models --fetch-hanshi --output work/scroll-ocr.json
python scripts/test_historical_ocr_browser.py --url http://127.0.0.1:5178 --models work/ocr-models --eonhae work/eonhae.jpg --snow work/snow.jpg --brush
```

Use `--profiles ppocr_zh ppocr_ink_zh` to run the evaluator with only mobile weights. The browser check with `--brush` confirmed and reopened 16 crops across five profiles, including repeated controls. It checks editing and persistence independently of recognition accuracy.

## Routing by material

| Material | Local Calligra workflow | Research candidate |
| --- | --- | --- |
| Modern printed Chinese or Japanese | Install the corresponding Tesseract data and ask for single-character suggestions. Scores under 65 or characters outside the model's expected script return no text. | PaddleOCR detection plus script-specific recognizers for page or line input |
| Classical Japanese books | `koten_ja` runs the NDL line reader on a vertical strip containing eight repetitions of one isolated crop. Keep connected kana groups manual. | Evaluate natural lines separately from isolated glyphs. |
| Chinese historical documents | `ppocr_zh` uses a PP-OCRv5 mobile recognizer and accepts one Han character. Check traditional forms carefully. | Separate verification is needed for each script style. |
| Chinese rubbings | Start from the inscription region. Use the grid for regular rows and columns, then correct each box and label. | Train or evaluate layout and recognition separately on rights-cleared rubbings using Kraken/eScriptorium. |
| Cursive handwriting | Review connected marks, split or merge boxes, and confirm the sequence manually. | Kraken/eScriptorium with a verified model for the source, or primary-source benchmarks such as CalligraphicOCR. |
| Korean | Use Tesseract `kor` for modern printed Hangul. The experimental `hanmun_ko` route accepts Hanja or one Hangul block, including supported historical jamo sequences. | The upstream model targets 19th–20th century print. Earlier examples are exploratory. |

All historical routes use single-channel contrast adjustment, polarity estimation and a white margin. Chinese CTC output must collapse to a single Han symbol. Korean scoring uses the weakest classifier decision across script and glyph or jamo components. The original Chinese and Korean routes require 65/100. Japanese scoring takes the lower of the average winning token score and the winning count divided by the larger of eight or the decoded length. It requires 80/100. These scores express model decisions and agreement within one crop. They have no calibration as probabilities of correctness. A repeated crop contributes one observation.

## Historical crop evaluation in development

Windows CPU, Python 3.12.16, ONNX Runtime 1.32.0, NumPy 2.4.6 and Pillow 13.0.0. The evaluator compares each returned suggestion with the exact reference string. It keeps script differences such as 結 versus 结 and preserves abstentions in the denominator.

| Source | Crops | Exact | Wrong | Abstained |
| --- | ---: | ---: | ---: | ---: |
| [Wang epitaph heading](../tests/fixtures/historical-page/wang-epitaph-manifest.json) | 3 | 0 | 0 | 3 |
| [快雪時晴帖](../tests/fixtures/historical-page/snow-manifest.json) | 21 | 9 | 2 | 10 |
| [훈민정음 언해본](../tests/fixtures/historical-page/eonhae-manifest.json) | 26 | 23 | 0 | 3 |
| [Kim Jeong-hui, 實事求是箴](../tests/fixtures/historical-page/korean-brush-manifest.json) | 37 | 27 | 0 | 10 |
| [ぢぐち, bundled masks](../apps/web/public/japanese/glyphs.json) | 20 | 9 | 0 | 11 |
| [ぢぐち, page 7](../tests/fixtures/historical-page/diguchi-holdout-manifest.json) | 2 | 2 | 0 | 0 |
| CODH 200003803 源氏物語 | 200 | 92 | 9 | 99 |
| CODH 200014740 雨月物語 | 200 | 96 | 15 | 89 |
| CODH 200015779 浮世風呂 | 200 | 130 | 18 | 52 |
| Total | 709 | 388 | 44 | 277 |

Exact coverage was **54.7%** of the selected crops. Of 432 suggestions, 388 matched (89.8%). At least 321 crops required manual entry or correction. All 709 require human verification. The first 672 crops yielded 361 exact, 44 wrong and 267 abstentions. The additional Korean brush study used all 37 provisional labels with the same historical Korean model. The Wang rubbing was a negative control for the Chinese model. Rubbing and cursive material types remain manual in the editor. The same 20 ぢぐち sources yielded zero exact Tesseract matches with the earlier print preprocessing described below.

These are development measurements on known boxes. They provide no estimate of automatic page localization or independently held-out accuracy. The Chinese and Korean labels are provisional visual readings from selected pages. The [NDL OCR research report](https://lab.ndl.go.jp/data_set/r4_koten/) describes using CODH crops to construct training data. Training overlap for the evaluated weights cannot be ruled out for any route. The three 200-crop samples were fixed by sorting the official coordinate rows by SHA-256 of UTF-8 `Image:X:Y:Char ID` and taking the first 200 per book, without quality filtering. The sample mix heavily favors Japanese material.

To reproduce, use the local source images prepared by `python scripts/build_regional_packs.py --fetch` and the [original three CODH archives](CORPUS.md#original-three-book-baseline). Install the API dependencies in addition to the optional runtime. The output includes source locations and all per-glyph decisions. Additional Chinese fixtures may be supplied by repeating `--chinese MANIFEST IMAGE` using the same manifest fields as 快雪時晴帖.

```sh
python -m pip install -r apps/api/requirements.txt
python scripts/evaluate_historical_ocr.py --models work/ocr-models --output work/ocr-eval.json --eonhae work/eonhae.jpg --korean-brush work/korean-brush.jpg --chinese tests/fixtures/historical-page/snow-manifest.json work/snow.jpg --codh data/imports/codh
```

For the browser check, serve the built app on loopback port 5178 with Playwright Chromium installed. The test starts a separate authenticated Companion and checks eight selected crops through confirmation, manual correction and library reload. It verifies model and alphabet hashes against the response. These eight are a subset of the table.

```sh
python scripts/test_historical_ocr_browser.py --url http://127.0.0.1:5178 --models work/ocr-models --eonhae work/eonhae.jpg --snow work/snow.jpg
```

## Upstream options and rights

| Project | Input, output and operation | Rights assessment |
| --- | --- | --- |
| [CODH KuroNet / RURI](https://codh.rois.ac.jp/kuronet/) | Logged-in IIIF page recognition. The service now runs RURI. Outputs can inform review of coordinates and transcriptions. | CODH's sample corpus terms are CC BY-SA 4.0. A separate grant is needed for model redistribution. Calligra does not transmit scans to this service. |
| [NDL Kotenseki OCR-Lite](https://github.com/ndl-lab/ndlkotenocr-lite/tree/008c09838cfefec8fdcac72982d5d54a5051aefc) | The optional route uses the 42,442,247-byte PARSeq ONNX file and its character table directly from the repository. | The [National Diet Library release](https://lab.ndl.go.jp/news/2024/2024-11-26/) identifies CC BY 4.0 for the software distribution. No separate weight-specific grant was found. Retain its notice and review training-source terms before any redistribution. |
| [Kraken](https://github.com/mittagessen/kraken) and [eScriptorium](https://gitlab.com/scripta/escriptorium) | Local or self-hosted trainable layout, reading order and transcription. Model choice determines download size. Output formats include ALTO and PAGE XML. | Kraken code is Apache-2.0. Obtain each model's own licence and training-data record. No model was selected for bundling. |
| [PP-OCRv5 mobile](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_rec) | The optional route uses the 16,537,064-byte [ONNX conversion by Satoru Nakamura](https://huggingface.co/nakamura196/ppocrv5-mobile-web-onnx/tree/dc7e2271c00d961a4c0a38dcebe23beb735ba33e) and its dictionary. | Both PaddlePaddle Authors' model card and the conversion identify Apache-2.0. The converter cites upstream revision `682f205`. |
| [PP-OCRv5 server](https://huggingface.co/PaddlePaddle/PP-OCRv5_server_rec_onnx/tree/b70df217f4fd99d14f970bad092cebe7d74cc4d1) | Official PaddlePaddle ONNX, 84,503,027 bytes. We checked the 18,383 entries in its YAML character table against the mobile JSON table in order. | The pinned model card identifies Apache-2.0. Keep the licence, both model cards and character table credits with the local files. |
| [Old Hangul OCR](https://github.com/ysjbserver/old-hangul-OCR/tree/2a9257c9437aaf5109af1e3af82777a408b7dc58) | The optional route uses the 27,024,221-byte mixed Hanja/Hangul ONNX model and its alphabet. | Jin Yi (Aspere) publishes the code and weights under MIT. Preserve the supplied licence and training credits. The [source record](https://github.com/ysjbserver/old-hangul-OCR/blob/2a9257c9437aaf5109af1e3af82777a408b7dc58/README.md) names Korean Wikisource, National Library of Korea materials and MSIT/NIA AI Hub datasets 504, 71295, 234, 603 and 71294. AI Hub requires source acknowledgement. |
| [Multi-Stage-KCR](https://github.com/RuiyangJu/Multi-Stage-KCR) | Whole-page detection, crops, classification, reading order and an optional network-based correction stage. Authors report separate real and synthetic metrics. | The stated CC BY-SA 4.0 terms cover the dataset. Review detector checkpoints, the Metom classifier and code independently. |

## Earlier baseline

The benchmark baseline is 0/20 on historical CODH crops and 0/6 automatic original-page localizations at IoU ≥ 0.5 across the two baseline fixtures. The original-page labels are partial. An unmatched proposal cannot be confidently counted as a false positive. Keep results from manually guided regions separate from whole-page automation.

### Original-page results

In Materials, **Locate automatically** still uses projections. **Locate in old books and rubbings** uses local contrast. It samples the long side at up to 1,600 pixels, measures dark and light strokes against a sliding paper estimate, removes isolated noise and joins adjacent strokes. The default ink setting of 12 tests gray-level differences of 52 and 13. The faint pass carries a 25% score discount. Both passes share a budget of 50 regions after filtering size, shape, ink density and overlap. Boxes map back to the input scan. The method does not infer reading order or a transcription. Check for cropped strokes, pictures and borders. Only confirm the boxes you wish to keep.

Run `python scripts/test_historical_page_browser.py --url http://127.0.0.1:5178 --output work/pages.json --regional` after preparing the optional scans. Omit `--regional` for the three checked-in fixtures. The browser evaluates the best overlap for each annotated box. The Korean brush page uses the 2302 × 1762 overview to stay within the scan limit.

| Page | Labels | Projection hits | Local contrast hits | Local contrast proposals |
| --- | ---: | ---: | ---: | ---: |
| ぢぐち, p. 2 | 3 | 0 | 3 | 50 |
| Wang rubbing | 3 | 0 | 2 | 50 |
| ぢぐち, p. 7 | 2 | 0 | 2 | 47 |
| 快雪時晴帖 | 21 | 0 | 11 | 50 |
| 훈민정음 언해본 | 26 | 0 | 7 | 50 |
| 金正喜, 實事求是箴 | 37 | 2 | 32 | 50 |
| All six, IoU ≥ 0.5 | 92 | 2 | 57 | 297 |

The first single-threshold trial found 47/92. Adding the faint pass raised coverage of 快雪時晴帖 from 0/21 to 11/21 while 훈민정음 fell from 8/26 to 7/26. We compared settings using these pages during development. None of the six is an independent test of the final algorithm. Partial annotation prevents estimating precision from the proposal counts.

### Guided and manual checks on the original fixtures

| Fixture | Whole-page projection at IoU ≥ 0.5 | Editor-guided grid | Manual crop reopened and pixels checked |
| --- | ---: | ---: | ---: |
| CODH ぢぐち page 2 | 0/3 | — | 3/3 |
| National Palace Museum, Wang epitaph heading | 0/3 | 3/3 (IoU 0.7133–0.8202) | 3/3 |
| CODH ぢぐち page 7, originally held out for the projection baseline | 0/2 | — | 2/2 |

On the same three images, the optional NDL 1.4.3 CPU command produced 10, 4 and 10 lines, respectively. It covered the labelled character centers in 3/3, 0/3 and 2/2 cases. Each classically printed label was present somewhere in its intersecting predicted line. These counts measure line coverage and character presence. They cannot be compared directly with exact character transcription or character IoU. The epitaph did not produce suitable text-line proposals.

Retesting the same 20 CODH crops with tesserocr 2.13.0 and tessdata_fast 4.1.0 yielded 0/20 exact hits, with five incorrect suggestions and 15 abstentions. The two manually boxed holdout samples yielded 0/2, one incorrect suggestion and one abstention. All 22 historical labels required manual entry or correction. On synthetic controls, the engine yielded 3/8 exact printed Chinese labels and 8/8 exact Hangul labels. These small controls exercise the local model route.

The evaluated NDL source was `008c09838cfefec8fdcac72982d5d54a5051aefc`. Model files and SHA-256 digests are recorded below for reproduction. Run its upstream `src/ocr.py --sourcedir <fixture-dir> --output <existing-results-dir> --device cpu`. Then run `python scripts/evaluate_ndl_layout.py --ndl-results <results-dir>`.

| NDL model | SHA-256 |
| --- | --- |
| `parseq-ndl-32x384-tiny-10.onnx` | `fd75b2c435d053fab9f9e563393ee5b6654a41434b2358b50fb63498a2c85b79` |
| `rtmdet-s-1280x1280.onnx` | `f46267754d406431f6e035f9e20b8552af8ff1ab5ca13bcac8f4b1abbd02090c` |

| Optional tessdata_fast 4.1.0 model | SHA-256 |
| --- | --- |
| `chi_tra.traineddata` | `529c5b5797d64b126065cd55f2bb4c7fd7b15790798091b1ff259941a829330b` |
| `jpn.traineddata` | `1f5de9236d2e85f5fdf4b3c500f2d4926f8d9449f28f5394472d9e8d83b91b4d` |
| `kor.traineddata` | `6b85e11d9bbf07863b97b3523b1b112844c43e713df8b66418a081fd1060b3b2` |

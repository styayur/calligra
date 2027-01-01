# Calligra v0.12.0 · Corpus & Aesthetics

Use the Web ZIP on localhost or install the [Pages app](https://styayur.github.io/calligra/) in a desktop browser. Windows uses the PWA. The Android APK keeps the production certificate and application ID, with version code 15. Before upgrading, export projects and the personal library. Keep separate copies of optional packs. Downgrading Android can require uninstalling.

- Install the offline shell with fewer network requests. Check downloaded resources, reuse unchanged verified fonts across updates and retry failed preparation. Wait for offline fonts to be ready before disconnecting.
- On a phone in landscape, open the preview to see the entire sheet beside the controls. Scroll inside the project and export menus to reach the last action.
- Reopen Project v2 and library schema 2. Import v1 chunks one at a time, with a single verified read per indexed file. If storage runs out, preserve existing data, free space and reselect the same files.
- Inspect pending readings at selection time. Automatic composition and the local v1 API require explicit dataset selection for provisional material. Manually check OCR suggestions and source boxes. Attributed historical PNG exports travel with their credits in a ZIP.
- Compare optical spacing and original crops in [seven paired studies](https://github.com/styayur/calligra/releases/download/v0.12.0-rc.1/calligra-original-layout-v12.zip). These RC reference works are new compositions. No professional blind review is claimed.

The [verified resource catalogue](https://github.com/styayur/calligra/blob/v0.12.0/docs/CORPUS.md) uses the unchanged RC volumes. The 229,619 Japanese crops carry upstream labels. The [Chinese and Korean research collections](https://github.com/styayur/calligra/blob/v0.12.0/docs/REGIONAL_012.md) contain 20,585 machine suggestions. Neither count measures independently confirmed readings. The optional local OCR models are separate. Full-page recognition on the held-out Hanshi sample was correct at 9 of 50 locations. Keep a human in the review process.

Compare the downloaded ZIP and APK against `SHA256SUMS.txt`, then verify the source commit and Android certificate in `release-manifest.json`. See [acceptance criteria and evidence](https://github.com/styayur/calligra/blob/v0.12.0/docs/CORPUS_AESTHETICS_012.md), [migration](https://github.com/styayur/calligra/blob/v0.12.0/docs/MIGRATIONS.md) and [source credits](https://github.com/styayur/calligra/blob/v0.12.0/docs/DATA_SOURCES.md).

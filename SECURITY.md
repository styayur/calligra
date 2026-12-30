# Security Policy

## Supported versions

Security fixes target the latest release and the current `main` branch. Older preview builds may receive compatibility guidance only.

## Report privately

Do not report exploitable issues in a public issue. Use GitHub private vulnerability reporting:

https://github.com/styayur/calligra/security/advisories/new

Include the affected version/platform, reproduction steps, impact, and any proof-of-concept details needed to verify the report. Remove private documents, personal text, credentials, local paths, and imported project files.

## Scope

Relevant issues include archive/path traversal, unsafe project import, arbitrary file access, local API exposure, browser storage corruption, dependency compromise, release-artifact substitution, and export data leakage.

The web/PWA and Android builds process projects locally. The optional FastAPI service is for local glyph imports and should not be exposed as a public service without an explicit deployment review.

## Local raster inputs

The API accepts display rasters in JPEG, PNG, WebP, BMP and TIFF. Import and visual indexing limit the decoded frame to 16,000 pixels per side and 32 million pixels in total. Signed integer pixels are converted to RGBA for display. The stored original retains its byte identity. Only import files from trusted sources and check their published checksums before reuse in other tools.

Builds from this source use explicit libvips loaders for PNG, JPEG, WebP and TIFF. The API also supports bounded BMP files through OpenCV. Companion accepts only PNG crops and masks. The API, Companion, corpus tools and verification jobs no longer need Pillow. The optional artwork generator still uses it for hand-authored repository icons. Keep that tool isolated from uploads and runtime environments. Check [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) before using older installations. Use clean environments and audit both runtime manifests with `pip-audit --strict`.

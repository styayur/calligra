# Font-backed glyph library

The [Chinese sample manifest](manifest.json) includes three fonts under the SIL Open Font License 1.1. The [Japanese](japanese/manifest.json) and [Korean](korean/manifest.json) manifests are separate.

- Ma Shan Zheng — 楷书
- Zhi Mang Xing — 行书
- Liu Jian Mao Cao — 草书

`manifest.json` maps each font file to style, designer, source, license, rights, and target characters. `FontManifestProvider` renders covered characters to transparent PNG images and stores the font SHA-256 and license metadata.

## Import the bundled samples

The repository already contains the three font files. In an environment with the [API dependencies](../../CONTRIBUTING.md) installed, start at the repository root. The import writes to the configured database and asset directory.

```powershell
cd apps/api
python -m app.cli import-font-manifest --manifest ../../samples/fonts/manifest.json
```

Run the module from `apps/api` so Python can find `app`. Relative font paths resolve from the directory containing the manifest.

## Use a local font

Copy [the example](noncommercial.example.json) to a private directory. Put a font you may use in its `licensed` subdirectory. Replace the filename, family, designer, license, rights and sample characters with your own values. Use the path to that manifest in the command above. Keep restricted fonts and their derived images out of the repository.

## Refresh upstream files

From the repository root, `python scripts/fetch_open_fonts.py` overwrites the three fonts, their license files and metadata from Google Fonts. Use it only when updating the samples. Compare the files with [the provenance record](provenance.json) and follow the [asset policy](../../docs/asset-policy.md) before committing changes.

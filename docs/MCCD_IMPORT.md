# MCCD Import

## Official facts used by this code

MCCD's public repository documents:

- approximately 330,000 isolated calligraphic character images
- 7,765 character categories
- 10 script styles
- 15 dynasties
- 142 calligraphers
- PNG and LMDB release formats
- CC BY-NC-ND 4.0, non-commercial research only

The repository's data loader reads:

```text
num-samples
image-000000001
label-000000001
char-000000001
style-000000001
dynasty-000000001
```

In `four-task` mode the importer uses `char-*` for the character and `calligrapher-*` for the calligrapher. If the archive supplies `char-*` but omits `calligrapher-*`, the importer reads `label-*` as the calligrapher. Without `char-*`, it uses `label-*` for the character instead.

From `apps/api`, run `python -m app.cli inspect-lmdb --lmdb PATH` on a small local sample. It prints a preview for each matching image, label, character, style and dynasty key. Keep the output private. It does not list separate calligrapher keys.

## Attribute maps

The archive may contain integer indices. Pass a JSON file to `import-mccd-lmdb --maps FILE`. The numbers below illustrate the format. Check the mapping against your archive before importing.

```json
{
  "character": { "0": "一", "1": "丁" },
  "calligrapher": { "0": "王羲之", "1": "颜真卿" },
  "style": { "0": "篆书", "1": "隶书" },
  "dynasty": { "0": "先秦", "1": "汉" }
}
```

An explicit mapping takes precedence. Unmapped text passes through, but an unmapped numeric index stops the import.

## Modes

Use `--attribute-mode four-task` (the default) for records with multiple attributes. Use `--attribute-mode character` for character labels alone. Both modes require a character for each glyph.

The parser also accepts `style`, `dynasty` and `calligrapher`. These modes read just that attribute and leave the character unset, so the provider rejects the sample before it can create a glyph. Use `inspect-lmdb` to examine those subsets.

## Manifest mode

`MCCDManifestProvider` accepts CSV, JSON, or JSONL. Recommended columns:

```csv
character,asset,calligrapher,style,dynasty,work,bbox,width,height,license
山,images/shan.png,王羲之,行书,东晋,兰亭集序,"12,18,486,502",512,512,CC BY-NC-ND 4.0
```

Relative assets resolve against `--dataset-root`. For remote URLs, supply width and height to keep only a reference. With `--download-remote`, the importer fetches and stores the asset. Check the source and your rights before enabling downloads.

## Scale guidance

- Start with `--characters 山水雲龍` or `--limit 1000`.
- Run one small import and inspect the returned Glyph API records.
- Full LMDB import copies assets into object storage. Budget disk space before running it.
- Use WAL and a local SSD for SQLite during large imports.
- Keep raw MCCD data outside this repository.

## License gate

The CLI requires `--rights-confirmed`. This is not a legal conclusion; it is a guardrail that forces an explicit review. In particular, CC BY-NC-ND is incompatible with unrestricted commercial products and, depending on jurisdiction and use, may restrict generated derivatives.

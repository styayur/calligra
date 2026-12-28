# Contributing

Calligra combines a React/Konva editor, an installable PWA on desktop, a Capacitor Android target, a static Pages build and an optional FastAPI glyph service. Keep platform behavior explicit.

## Development

Web:

```shell
cd apps/web
npm ci
npm run typecheck
npm run test:visual
npm run build:offline
```

After changing the Web lockfile, run `npm ci --prefix apps/web` from the repository root. Regenerate and check the notices before building any target.

```shell
node scripts/build_third_party_notices.cjs
node scripts/build_third_party_notices.cjs --check
python scripts/validate_third_party.py
```

Commit the generated manifests, notices and versioned licence files with the lockfile, even when the licence text is unchanged.

API:

```shell
cd apps/api
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

The [Verify workflow](.github/workflows/ci.yml) lists the browser regression commands. Add screenshots for visible UI changes and test Windows, Pages-sized, and mobile layouts where relevant.

## Asset and data rules

- Every committed font, image dataset, stroke dataset, or third-party data file needs source URL, exact license, redistribution/derivative rights, and a SHA-256 record.
- Update [docs/asset-policy.md](docs/asset-policy.md) and the relevant manifest when adding source assets.
- Do not commit runtime databases, generated glyph caches, `work/`, local exports, or release bundles.
- Generated browser font derivatives must remain traceable to their source font and license.
- User-provided non-commercial fonts must stay outside the repository unless redistribution is allowed.

## Pull requests

Keep platform changes separate where possible. Schema, persistence, cache, export ZIP, and release-version changes need compatibility notes. Maintainers perform tagged multi-platform releases.

Security issues must follow [SECURITY.md](SECURITY.md), not the public issue tracker.

## Release checks on main

Use the acceptance channel on main before a stable tag build. It signs the tested files without publishing a release. The stable workflow checks the accepted APK against that workflow run and commit before reusing it. A release made with the new workflow needs a fresh acceptance run on the same commit.

The candidate job matches package metadata to the original build receipts, records archive members and maps renderer modules to their bundled notices. The renderer inventories cover the JavaScript modules reported by the bundler. Native components, fonts and other assets retain their separate checks. The inventories declare incomplete coverage. The final SHA256SUMS.txt covers every other file, including the manifest and inventories. A dedicated job attests all files, including the checksum list.

The tag job verifies the signed subjects and compares the entire draft with the candidate. A read-only job checks public downloads after publication. Review any later changes to release assets separately. These workflow checks cannot prevent independent uploads by people with release permissions.

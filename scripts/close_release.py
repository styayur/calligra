"""Close the flat release set after package checks and before signing."""
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def renderer_bom(package, asset, expected, notices):
    """Resolve renderer identities from the packaged module map, never from lockfile presence."""
    prefix = 'assets/public/' if asset['platform'] == 'android' else ''
    with ZipFile(package) as archive:
        if json.loads(archive.read(prefix + 'build-meta.json')) != expected:
            raise ValueError('Packaged build metadata differs from receipt')
        modules = json.loads(archive.read(prefix + 'build-modules.json'))
    rows = modules['package_versions']
    if not rows or sorted({row['name'] for row in rows}) != modules['packages']:
        raise ValueError('Incomplete renderer evidence')
    components = {}
    for row in rows:
        name, version = row['name'], row['version']
        key = f'npm:{name}@{version}'
        notice = notices.get(key)
        if not notice or not notice['license'] or key in components:
            raise ValueError('Duplicate or undocumented renderer dependency')
        components[key] = dict(type='library', name=name, version=version,
                               licenses=[dict(license=dict(name=notice['license']))],
                               properties=[dict(name='calligra:notice', value=notice['license_text']['path'])])
    return dict(bomFormat='CycloneDX', specVersion='1.6', version=1,
                metadata=dict(component=dict(type='application', name=asset['name'],
                                             hashes=[dict(alg='SHA-256', content=asset['sha256'])])),
                components=[components[k] for k in sorted(components)],
                compositions=[dict(aggregate='incomplete')])


def close(directory, inventories):
    manifest = json.loads((directory / 'release-manifest.json').read_bytes())
    version = manifest['version']
    expected = {f'CalligraphyStudio-Web-{version}.zip': 'web',
                f'CalligraphyStudio-Android-{version}.apk': 'android'}
    files = {*expected, 'web-build-provenance.json', 'android-build-provenance.json',
             'android-signing.json', 'release-manifest.json', 'SHA256SUMS.txt'}
    if (manifest['local_rc'] or {p.name for p in directory.iterdir()} != files or
            any(p.is_symlink() or not p.is_file() for p in directory.iterdir()) or
            len(manifest['assets']) != 2 or {a['name']: a['platform'] for a in manifest['assets']} != expected):
        raise ValueError('Unexpected or missing release subjects')
    notices = json.loads((ROOT / 'third_party/manifest.json').read_bytes())['components']
    index = {c['id']: c for c in notices}
    for asset in manifest['assets']:
        package = directory / asset['name']
        inventory = inventories / (asset['name'] + '.cdx.json')
        identity = json.loads(inventory.read_bytes())['metadata']['component']
        if (asset['size'] != package.stat().st_size or asset['sha256'] != digest(package) or
                identity['name'] != package.name or
                identity['hashes'] != [{'alg': 'SHA-256', 'content': asset['sha256']}]):
            raise ValueError('Archive identity mismatch')
        bom = renderer_bom(package, asset, manifest['provenance'][asset['platform']], index)
        (directory / inventory.name).write_bytes(inventory.read_bytes())
        (directory / (package.name + '.renderer.cdx.json')).write_text(
            json.dumps(bom, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
    sums = directory / 'SHA256SUMS.txt'
    sums.write_text(''.join(f'{digest(p)}  {p.name}\n' for p in sorted(directory.iterdir())
                            if p != sums), encoding='utf-8', newline='\n')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Release validation requires assertions')
    close(Path(sys.argv[1]), Path(sys.argv[2]))

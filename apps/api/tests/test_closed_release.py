"""The original platform manifest stays readable. Checksums cover all final subjects."""
import hashlib
import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('close_release', ROOT / 'scripts/close_release.py')
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def stage(tmp_path, *, wrong_source=False, unknown=False):
    folder, inventories = tmp_path / 'candidate', tmp_path / 'files'
    folder.mkdir()
    inventories.mkdir()
    notices = json.loads((ROOT / 'third_party/manifest.json').read_bytes())['components']
    dep = next(c for c in notices if c['id'].startswith('npm:'))
    modules = {'packages': [dep['name']], 'package_versions': [
        {'name': dep['name'], 'version': 'unknown' if unknown else dep['version']}]}
    manifest = {'version': '1', 'local_rc': False, 'assets': [], 'provenance': {}}
    for platform, file, prefix in [('android', 'Android-1.apk', 'assets/public/'), ('web', 'Web-1.zip', '')]:
        archive = folder / ('CalligraphyStudio-' + file)
        receipt = {'commit': 'a' * 40}
        manifest['provenance'][platform] = receipt
        (folder / f'{platform}-build-provenance.json').write_text(json.dumps(receipt))
        with ZipFile(archive, 'w') as z:
            z.writestr(prefix + 'build-meta.json', json.dumps({} if wrong_source else receipt))
            z.writestr(prefix + 'build-modules.json', json.dumps(modules))
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        manifest['assets'].append(dict(name=archive.name, platform=platform, sha256=digest,
                                       size=archive.stat().st_size))
        identity = dict(name=archive.name, hashes=[dict(alg='SHA-256', content=digest)])
        (inventories / (archive.name + '.cdx.json')).write_text(json.dumps(dict(metadata=dict(component=identity))))
    (folder / 'release-manifest.json').write_text(json.dumps(manifest))
    (folder / 'SHA256SUMS.txt').write_text('superseded')
    (folder / 'android-signing.json').write_text('{}')
    return folder, inventories


def test_complete_mixed_release(tmp_path):
    folder, inventories = stage(tmp_path)
    gate.close(folder, inventories)
    sums = folder / 'SHA256SUMS.txt'
    assert {line[66:]: line[:64] for line in sums.read_text().splitlines()} == {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir() if p != sums}
    assert len(list(folder.glob('*.renderer.cdx.json'))) == 2
    for path in folder.glob('*.renderer.cdx.json'):
        bom = json.loads(path.read_bytes())
        assert len(bom['components']) == 1
        assert bom['compositions'] == [dict(aggregate='incomplete')]


@pytest.mark.parametrize('issue', ['extra', 'missing', 'unknown', 'wrong_source', 'tampered'])
def test_mismatch_blocks_signing_inputs(tmp_path, issue):
    folder, inventories = stage(tmp_path, wrong_source=issue == 'wrong_source', unknown=issue == 'unknown')
    if issue == 'extra':
        (folder / 'unlisted.json').write_text('{}')
    elif issue == 'missing':
        (folder / 'android-signing.json').unlink()
    elif issue == 'tampered':
        next(folder.glob('*.apk')).write_bytes(b'other build')
    with pytest.raises(ValueError):
        gate.close(folder, inventories)

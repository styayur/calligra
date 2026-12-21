import importlib.util
import json
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location('notice_gate',ROOT/'scripts/validate_third_party.py')
gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
PUBLIC=ROOT/'apps/web/public'

def test_canonical_notices_and_all_codh_derivative_receipts():
    gate.validate_reader(lambda path:(PUBLIC/path).read_bytes())
    assert gate.validate_codh()==20


def test_patch_update_requires_a_new_notice_even_if_the_licence_is_unchanged():
    package = {'version': '1.0.0', 'license': 'MIT'}
    lock = {'packages': {'node_modules/demo': package}}
    manifest = {'components': [{'id': 'npm:demo@1.0.0', 'name': 'demo', **package}]}
    gate.validate_npm_coverage(manifest, lock)
    package['version'] = '1.0.1'
    with pytest.raises(AssertionError, match='Npm notice coverage'):
        gate.validate_npm_coverage(manifest, lock)


def test_packaged_npm_licence_must_match_its_receipt():
    manifest = json.loads((PUBLIC / 'third-party-manifest.json').read_bytes())
    package = next(c for c in manifest['components'] if c['name'] == 'i18next')
    target = package['license_text']['path']
    with pytest.raises(AssertionError, match='Licence checksum mismatch'):
        gate.validate_reader(lambda path: b'' if path == target else (PUBLIC / path).read_bytes())


def test_multiple_locked_package_versions_require_distinct_notices():
    lock={'packages':{'node_modules/demo':{'version':'1.0.0','license':'MIT'},'node_modules/other/node_modules/demo':{'version':'2.0.0','license':'MIT'}}}
    manifest={'components':[{'id':f'npm:demo@{version}','name':'demo','version':version,'license':'MIT'} for version in ['1.0.0','2.0.0']]}
    gate.validate_npm_coverage(manifest,lock)
    with pytest.raises(AssertionError):
        gate.validate_npm_coverage({'components':manifest['components'][:1]},lock)
    manifest['components'][1]['license']='UNREVIEWED'
    with pytest.raises(AssertionError):
        gate.validate_npm_coverage(manifest,lock)

@pytest.mark.parametrize('missing',['LICENSE','fonts/licenses/OFL-yuji-syuku.txt','fonts/licenses/OFL-klee-one.txt','fonts/licenses/OFL-jp-coverage-serif.txt','demo/licenses/arphic-public-license.txt'])
def test_missing_or_changed_packaged_licence_fails(missing):
    with pytest.raises(AssertionError):
        gate.validate_reader(lambda path:b'changed licence text' if path==missing else (PUBLIC/path).read_bytes())

def test_relabelled_third_party_manifest_fails():
    with pytest.raises(AssertionError):
        gate.validate_reader(lambda path:b'{"components":[]}' if path=='third-party-manifest.json' else (PUBLIC/path).read_bytes())


def test_canonical_asset_and_version_receipts_are_current():
    asset_spec = importlib.util.spec_from_file_location('asset_gate', ROOT / 'scripts/validate_assets.py')
    asset_gate = importlib.util.module_from_spec(asset_spec)
    asset_spec.loader.exec_module(asset_gate)
    asset_gate.main()
    version_spec = importlib.util.spec_from_file_location('version_gate', ROOT / 'scripts/validate_version.py')
    version_gate = importlib.util.module_from_spec(version_spec)
    version_spec.loader.exec_module(version_gate)
    version_gate.validate()

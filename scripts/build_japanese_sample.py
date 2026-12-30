"""Generate lightweight licensed runtime crops from the pinned original sample."""
import hashlib
import json
import shutil
import sys
from pathlib import Path
import numpy as np
from visual_raster import raster

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))
from app.providers.codh import CODHKuzushijiProvider
from app.domain import require_rights


def main():
    target = ROOT / "apps/web/public/japanese"
    (target / "assets").mkdir(parents=True, exist_ok=True)
    (target / "licenses").mkdir(exist_ok=True)
    glyphs = []
    for record in CODHKuzushijiProvider(ROOT / "samples/japanese/historical/sample/manifest.json").iter_records():
        require_rights(record.rights, bundle=True, derivative=True)
        gray = raster.gray(raster.decode(record.asset_bytes, orient=True))
        rgba = np.full((*gray.shape, 4), (23, 27, 26, 255), np.uint8)
        rgba[..., 3] = np.clip(np.rint((245 - np.arange(256)) * 255 / 245), 0, 255).astype(np.uint8)[gray]
        data = raster.png(rgba)
        checksum = hashlib.sha256(data).hexdigest()
        filename = f"assets/{checksum}.png"
        (target / filename).write_bytes(data)
        glyphs.append(dict(id=record.variant["id"],character=record.character,identity=record.identity,variant=record.variant,
                           source={**record.culture,"dataset":record.dataset,"work":record.work,"calligrapher":None,
                                   "license":record.license,"license_url":record.license_url,"rights":record.rights,
                                   **{k:record.metadata.get(k) for k in ['source_uri','source_checksum','attribution','dataset_version','license_text']}},
                           asset=dict(type='raster',url='japanese/'+filename,width=rgba.shape[1],height=rgba.shape[0],bbox=[0,0,rgba.shape[1],rgba.shape[0]],checksum=checksum,processing='ink-mask'),
                           transform=dict(x=0,y=0,scaleX=.3,scaleY=.3,rotation=0,skewX=0,skewY=0),
                           appearance=dict(opacity=1,blendMode='multiply'),provenance=dict(type='original'),
                           metadata={**record.metadata,"processing":"ink-mask", "derivative_license":record.license,
                                     "changes":"Converted CODH's existing crop to grayscale alpha ink mask; original crop retained in samples.", "original_crop_checksum":hashlib.sha256(record.asset_bytes).hexdigest()}))
    (target / "glyphs.json").write_text(json.dumps(glyphs, ensure_ascii=False, indent=2)+'\n',encoding='utf-8')
    shutil.copyfile(ROOT / "third_party/japanese/codh/CC-BY-SA-4.0.txt",target / "licenses/CC-BY-SA-4.0.txt")
    print(f"Bundled {len(glyphs)} CODH sample glyphs under CC-BY-SA-4.0")


if __name__ == '__main__':
    main()

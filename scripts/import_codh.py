"""Pinned authoritative archive download and incremental local import.

Use --url with --sha256 to download; or an offline manifest of archives/crops.
No extraction, upstream scripts, or startup downloads. Retry safely after Ctrl+C.
"""
import argparse
import json
import re
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/api'))
from app.database import Database
from app.config import get_settings
from app.providers.codh import CODHKuzushijiProvider
from app.services.asset_store import AssetStore
from app.services.glyph_importer import GlyphImporter
from app.utils.image_meta import sha256_file

MAX_ARCHIVE = 10 * 1024**3


def download(url: str, checksum: str, destination: Path):
    """Keep interrupted bytes private. Verify the entire archive before use."""
    if (not re.fullmatch(r'https://codh\.rois\.ac\.jp/char-shape/dataset/v2/[A-Za-z0-9_-]+\.zip', url)
            or not re.fullmatch('[0-9a-f]{64}', checksum)):
        raise ValueError('Require official CODH v2 URL and reviewed SHA256')
    if destination.is_file() and sha256_file(destination) == checksum:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(f'.zip.{checksum}.part')
    if partial.is_symlink() or (partial.exists() and
            (not partial.is_file() or partial.stat().st_nlink != 1)):
        raise ValueError('Unsafe temporary archive file')
    size = partial.stat().st_size if partial.exists() else 0
    if size > MAX_ARCHIVE:
        raise ValueError('Archive exceeds 10 GB')
    if size and sha256_file(partial) == checksum:
        partial.replace(destination)
        return
    headers = {'User-Agent': 'Calligra', 'Accept-Encoding': 'identity'}
    if size:
        headers['Range'] = f'bytes={size}-'
    try:
        response = urlopen(Request(url, headers=headers), timeout=60)
    except HTTPError as exc:
        if size and exc.code == 416:
            partial.unlink()
        raise
    with response:
        if response.url != url:
            raise ValueError('Unexpected download redirect')
        if response.status == 206:
            interval = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', response.headers.get('Content-Range', ''))
            if not interval or int(interval[1]) != size or int(interval[2]) + 1 != int(interval[3]):
                raise ValueError('Unexpected response range')
            expected = int(interval[3])
        elif response.status == 200:
            size = 0  # Server does not support partial requests.
            expected = int(response.headers['Content-Length']) if 'Content-Length' in response.headers else None
        else:
            raise ValueError('Unexpected archive response')
        if expected is not None and not size < expected <= MAX_ARCHIVE:
            raise ValueError('Invalid archive size')
        with partial.open('ab' if size else 'wb') as output:
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > (expected or MAX_ARCHIVE):
                    raise ValueError('Archive exceeds expected size')
                output.write(chunk)
    if expected and size < expected:
        raise OSError('Incomplete download. Repeat the command to resume.')
    if sha256_file(partial) != checksum:
        partial.unlink()
        raise ValueError('Downloaded archive checksum mismatch')
    partial.replace(destination)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path)
    parser.add_argument('--url'); parser.add_argument('--sha256')
    parser.add_argument('--book-id'); parser.add_argument('--work')
    parser.add_argument('--characters'); parser.add_argument('--limit',type=int)
    parser.add_argument('--db-url'); parser.add_argument('--assets-dir',type=Path)
    args=parser.parse_args()
    if args.limit is not None and args.limit < 1: parser.error('--limit must be positive')
    if args.url:
        if not args.sha256: parser.error('--url requires --sha256')
        filename=Path(urlparse(args.url).path).name
        archive=ROOT/'data/imports'/filename
        download(args.url,args.sha256,archive)
        receipt=archive.with_suffix('.json')
        books={args.book_id:{'work':args.work,'culture':{'writing_tradition':'Japanese','source_collection':'NIJL / CODH'}}} if args.book_id else {}
        receipt.write_text(json.dumps({'schema_version':2,'dataset_version':'v2','archives':[{'file':filename,'sha256':args.sha256,'books':books}]},ensure_ascii=False,indent=2),encoding='utf-8')
        args.manifest=receipt
    if not args.manifest: parser.error('Specify --manifest or --url and --sha256')
    settings=get_settings()
    database=Database(args.db_url or settings.database_url); database.create_schema()
    provider=CODHKuzushijiProvider(args.manifest,characters=set(args.characters) if args.characters else None,limit=args.limit)
    try:
        result=GlyphImporter(AssetStore(args.assets_dir or settings.assets_dir),database).import_provider(provider)
    except KeyboardInterrupt:
        print('Cancelled. Committed checkpoints remain; repeat the same command to resume.')
        return 130
    print(result.model_dump_json(indent=2))
    return int(bool(result.failed))


if __name__=='__main__':
    raise SystemExit(main())

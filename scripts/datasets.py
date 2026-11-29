#!/usr/bin/env python3
"""Acquire original TIFFs and build a reproducible dataset manifest (Python 3.10+)."""
import argparse
import csv
import hashlib
import html
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

from PIL import Image
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://sipi.usc.edu/database/'
MIRROR = 'https://github.com/girfa/ColorImageDatasets.git'
EXPECTED = {'misc': 39, 'textures': 64, 'rotate': 91, 'aerials': 38, 'sequences': 69, 'ucid': 1338}
EXT = {'.tif', '.tiff'}


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def download(url, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        print('Cached:', path.name, flush=True)
        return
    part = path.with_name(path.name + '.part')
    print('Downloading:', url, flush=True)
    # curl retries transient failures; never silently accept an incomplete archive.
    subprocess.run(['curl', '--fail', '--location', '--retry', '3', '--connect-timeout', '20', '--max-time', '1800', '--output', str(part), url], check=True)
    part.replace(path)


def copy_tiff(src, out, name):
    target = out / Path(name).name
    if target.exists():
        raise ValueError(f'Duplicate basename in dataset: {name}')
    with target.open('xb') as f:
        shutil.copyfileobj(src, f)


def import_tiffs(source, dest, count):
    """Stage only regular TIFFs, not paths/symlinks from archives; preserve file bytes."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / 'images'
        stage.mkdir()
        if source.is_dir():
            for p in sorted(source.rglob('*')):
                if p.is_file() and not p.is_symlink() and p.suffix.lower() in EXT:
                    with p.open('rb') as f:
                        copy_tiff(f, stage, p.name)
        elif zipfile.is_zipfile(source):
            with zipfile.ZipFile(source) as z:
                for m in z.infolist():
                    if not m.is_dir() and Path(m.filename).suffix.lower() in EXT and not Path(m.filename).name.startswith('._'):
                        with z.open(m) as f:
                            copy_tiff(f, stage, m.filename)
        else:
            with tarfile.open(source, 'r:*') as t:
                for m in t:
                    if m.isfile() and Path(m.name).suffix.lower() in EXT and not Path(m.name).name.startswith('._'):
                        with t.extractfile(m) as f:
                            copy_tiff(f, stage, m.name)
        actual = len(list(stage.iterdir()))
        if actual != count:
            raise ValueError(f'{source}: expected {count} TIFF files, got {actual}; not importing incomplete dataset')
        if dest.exists():
            raise FileExistsError(f'{dest} already exists; move it aside before re-importing')
        stage.rename(dest)
        print(f'Imported {actual} TIFFs to {dest}', flush=True)


def acquire(root, dataset, ucid_source=None):
    cache = root / 'downloads'
    raw = root / 'datasets'
    cache.mkdir(parents=True, exist_ok=True)
    provenance = root / 'metadata' / 'sources.json'
    provenance.parent.mkdir(parents=True, exist_ok=True)
    sources = json.loads(provenance.read_text()) if provenance.exists() else {}
    def save():
        provenance.write_text(json.dumps(sources, indent=2) + '\n')
    if dataset in ('all', 'usc_sipi'):
        download(BASE + 'checksums.php', cache / 'sipi_checksums.html')
        for cat, count in EXPECTED.items():
            if cat == 'ucid':
                continue
            dest = raw / 'usc_sipi' / cat
            if not dest.exists():
                url = BASE + cat + '.tar.gz'
                archive = cache / (cat + '.tar.gz')
                download(url, archive)
                import_tiffs(archive, dest, count)
                sources['usc_sipi/' + cat] = {'url': url, 'archive_sha256': digest(archive)}
                save()
            else:
                print('Existing:', dest)
    if dataset in ('all', 'ucid'):
        dest = raw / 'ucid'
        if dest.exists():
            print('Existing:', dest)
            return
        if ucid_source:
            source = Path(ucid_source).expanduser().resolve()
            import_tiffs(source, dest, EXPECTED['ucid'])
            sources['ucid'] = {'local_source': str(source), 'archive_sha256': digest(source) if source.is_file() else None, 'provenance_note': 'User-provided UCID; verify original source'}
        else:
            checkout = cache / 'ucid-mirror'
            if not checkout.exists():
                subprocess.run(['git', 'clone', '--depth', '1', '--filter=blob:none', '--sparse', MIRROR, str(checkout)], check=True)
            subprocess.run(['git', '-C', str(checkout), 'sparse-checkout', 'set', 'UCID-1338'], check=True)
            commit = subprocess.check_output(['git', '-C', str(checkout), 'rev-parse', 'HEAD'], text=True).strip()
            import_tiffs(checkout / 'UCID-1338', dest, EXPECTED['ucid'])
            sources['ucid'] = {'url': MIRROR, 'commit': commit, 'provenance_note': 'Third-party mirror; original publisher byte-level authenticity not independently established'}
        save()


def official_checksums(path):
    # HTML table cells contain relative TIFF paths and POSIX cksum CRC values.
    txt = html.unescape(re.sub(r'<[^>]*>', ' ', path.read_text(errors='replace')))
    pairs = re.findall(r'((?:misc|textures|rotate|aerials|sequences)/[\w.\-]+\.tiff?)\s+(\d+)', txt, re.I)
    result = {k: int(v) for k, v in pairs}
    if len(result) != sum(n for k, n in EXPECTED.items() if k != 'ucid'):
        raise ValueError(f'Unexpected official checksum list size: {len(result)}; inspect {path}')
    return result


def validate(root, dataset):
    raw = root / 'datasets'
    meta = root / 'metadata'
    meta.mkdir(parents=True, exist_ok=True)
    checksum_file = root / 'downloads' / 'sipi_checksums.html'
    checks = official_checksums(checksum_file) if dataset in ('all', 'usc_sipi') else {}
    groups = [(('ucid' if cat == 'ucid' else 'usc_sipi'), cat, n) for cat, n in EXPECTED.items()]
    groups = [g for g in groups if dataset == 'all' or dataset == g[0]]
    rows, errors, summary = [], [], {}
    for ds, cat, expected in groups:
        folder = raw / ds if ds == 'ucid' else raw / ds / cat
        files = sorted(p for p in folder.rglob('*') if p.is_file() and p.suffix.lower() in EXT)
        if len(files) != expected:
            errors.append(f'{ds}/{cat}: expected {expected}, found {len(files)}')
        if ds == 'usc_sipi':
            expected_names = {k.split('/', 1)[1] for k in checks if k.startswith(cat + '/')}
            actual_names = {p.name for p in files}
            if actual_names != expected_names:
                errors.append(f'{cat}: missing={sorted(expected_names-actual_names)} unexpected={sorted(actual_names-expected_names)}')
        start = len(rows)
        for p in files:
            try:
                with Image.open(p) as im:
                    if im.format != 'TIFF' or getattr(im, 'n_frames', 1) != 1:
                        raise ValueError('Not a single-frame TIFF')
                    im.load()
                    w, h = im.size
                    mode = im.mode
                    a = np.asarray(im)
                    if mode not in ('L', 'RGB') or a.dtype != np.uint8:
                        raise ValueError(f'Unsupported mode/dtype: {mode}/{a.dtype}')
                    if ds == 'ucid' and (mode != 'RGB' or (w, h) not in ((512,384),(384,512))):
                        raise ValueError(f'Unexpected UCID mode/size: {mode} {w}x{h}')
                    pixel_sha = hashlib.sha256(a.tobytes()).hexdigest()
                status = 'not_available'
                if ds == 'usc_sipi':
                    crc = int(subprocess.check_output(['cksum', str(p)], text=True).split()[0])
                    if crc != checks.get(cat + '/' + p.name):
                        raise ValueError('Official POSIX cksum mismatch or missing reference')
                    status = 'matched'
                rows.append({'image_id': p.relative_to(raw).as_posix(), 'dataset': ds, 'category': cat, 'path': p.relative_to(root).as_posix(), 'width': w, 'height': h, 'mode': mode, 'channels': 1 if mode == 'L' else 3, 'dtype': str(a.dtype), 'bytes': p.stat().st_size, 'sha256': digest(p), 'pixel_sha256': pixel_sha, 'official_checksum': status})
            except Exception as exc:
                errors.append(f'{p}: {exc}')
        summary[ds + '/' + cat] = {'expected': expected, 'found': len(files), 'valid': len(rows)-start}
    suffix = '' if dataset == 'all' else '_' + dataset
    manifest = meta / f'dataset_manifest{suffix}.csv'
    fields = ['image_id','dataset','category','path','width','height','mode','channels','dtype','bytes','sha256','pixel_sha256','official_checksum']
    with manifest.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)
    dup = Counter((r['width'], r['height'], r['mode'], r['pixel_sha256']) for r in rows)
    report = {'status': 'FAIL' if errors else 'PASS', 'groups': summary, 'total_valid': len(rows), 'mode_counts': dict(Counter(r['mode'] for r in rows)), 'size_counts': dict(Counter(f"{r['width']}x{r['height']}" for r in rows)), 'duplicate_pixel_groups': sum(v > 1 for v in dup.values()), 'errors': errors}
    (meta / f'validation_report{suffix}.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    if errors:
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['acquire','validate'])
    parser.add_argument('--dataset', choices=['all','usc_sipi','ucid'], default='all')
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--ucid-source', help='Local original TIFF archive or directory instead of GitHub mirror')
    args = parser.parse_args()
    if args.action == 'acquire':
        acquire(args.root.resolve(), args.dataset, args.ucid_source)
    else:
        validate(args.root.resolve(), args.dataset)

if __name__ == '__main__':
    main()

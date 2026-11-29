#!/usr/bin/env python3
"""Parallel-capable, resumable CLI benchmark for Pak Idris. Run from project root."""
import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import fcntl
from pathlib import Path
from PIL import Image

ROOT = Path.cwd().resolve()
EXT = {'.png','.jpg','.jpeg','.bmp','.tif','.tiff','.pgm','.ppm','.webp','.avif'}
EXPECTED = {'usc_sipi':301,'ucid':1338}
METHODS = ('method_1','method_2')


def write_json(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2), encoding='utf-8')
    tmp.replace(path)


def discover(dataset):
    base = ROOT/'datasets'/dataset
    paths = sorted(p for p in base.rglob('*') if p.is_file() and p.suffix.lower() in EXT and not any(x.startswith('.') or x=='__MACOSX' for x in p.relative_to(base).parts))
    if len(paths) != EXPECTED[dataset]:
        raise RuntimeError(f'{dataset}: {len(paths)} files, expected {EXPECTED[dataset]}')
    return paths


def representative(paths):
    groups = {}
    for p in paths:
        with Image.open(p) as im:
            groups.setdefault((im.mode,*im.size), p)
    return sorted(groups.values())


def signature(method, paths, dataset):
    engine = ROOT/'engines'/method
    commit = subprocess.check_output(['git','-C',str(engine),'rev-parse','HEAD'],text=True).strip()
    dirty = subprocess.check_output(['git','-C',str(engine),'status','--porcelain','--untracked-files=no'],text=True).strip()
    if dirty:
        raise RuntimeError(f'{method}: tracked source modifications; commit or restore them first')
    digest = hashlib.sha256()
    for p in paths:
        digest.update(str(p.relative_to(ROOT)).encode()+b'\0')
        digest.update(hashlib.sha256(p.read_bytes()).digest())
    return {'method':method,'dataset':dataset,'commit':commit,'input_sha256':digest.hexdigest(),'count':len(paths),'crypto':['rsa','ecc'],'differential':True,'save_images':True}


def read_rows(out, mapping):
    with (out/'per_image.csv').open(newline='',encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    expected = Counter((name,c) for name in mapping for c in ('rsa','ecc'))
    if Counter((r['image'],r['crypto']) for r in rows) != expected:
        raise RuntimeError(f'{out}: missing or duplicate metric rows')
    for i, (name, source) in enumerate(sorted(mapping.items()),1):
        for crypto in ('rsa','ecc'):
            stem=f'{i:04d}_{Path(name).stem}_{crypto}'
            for suffix in ('enc','dec'):
                p=out/'images'/f'{stem}.{suffix}.png'
                if not p.is_file():
                    raise RuntimeError(f'Missing {p}')
    for r in rows:
        name=r['image']
        r['image']=mapping[name]
        idx=sorted(mapping).index(name)+1
        stem=f'{idx:04d}_{Path(name).stem}_{r["crypto"]}'
        for suffix in ('enc','dec'):
            r[f'{suffix}_path']=(out/'images'/f'{stem}.{suffix}.png').relative_to(ROOT).as_posix()
        if not r.get('npcr_percent') or not r.get('uaci_percent'):
            raise RuntimeError(f'{out}: missing differential metric')
    return rows


def check_exact(rows, out):
    failed=[r for r in rows if r['exact_match'].lower()!='true']
    if failed:
        raise RuntimeError(f'{out}: {len(failed)} non-exact recoveries; inspect results')


def run_chunk(method,dataset,chunk,j,total,base,workers):
    out=base/f'chunk_{j:04d}'
    done=out/'done.json'
    mapping={f'{i:06d}{p.suffix.lower()}':p.relative_to(ROOT/'datasets'/dataset).as_posix() for i,p in enumerate(chunk,1)}
    if done.exists():
        if json.loads(done.read_text()) != mapping:
            raise RuntimeError(f'{out}: mapping mismatch')
        rows=read_rows(out,mapping)
        check_exact(rows,out)
        print(f'SKIP {method}/{dataset} {j}/{total}',flush=True)
    else:
        if shutil.disk_usage(ROOT).free < 10*1024**3:
            raise RuntimeError('Free disk below 10 GiB; stopped before next chunk')
        if out.exists():
            backup=out.with_name(out.name+f'.incomplete-{time.time_ns()}')
            out.rename(backup)
        out.mkdir(mode=0o700)
        stage=out/'input';stage.mkdir()
        for name,p in zip(mapping,chunk):
            (stage/name).symlink_to(p)
        print(f'RUN {method}/{dataset} {j}/{total} ({len(chunk)} images)',flush=True)
        cmd=[sys.executable,'-B','-u',str(ROOT/'engines'/method/'main.py'),'batch-benchmark','--input-dir',str(stage),'--out-dir',str(out),'--crypto','all','--save-images']
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'}
        start=time.monotonic()
        write_json(out/'execution.json',{'configured_workers':workers,'timing_mode':'single_worker' if workers==1 else 'parallel_not_isolated'})
        with (out/'worker.log').open('w',encoding='utf-8') as log:
            if workers==1:
                # Keep live logs in serial mode, and also persist them.
                with subprocess.Popen(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1) as proc:
                    for line in proc.stdout:
                        log.write(line);log.flush();print(line,end='',flush=True)
                    if proc.wait():
                        raise subprocess.CalledProcessError(proc.returncode,cmd)
            else:
                subprocess.run(cmd,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
        rows=read_rows(out,mapping)
        check_exact(rows,out)
        shutil.rmtree(stage)
        write_json(out/'execution.json',{'configured_workers':workers,'timing_mode':'single_worker' if workers==1 else 'parallel_not_isolated','chunk_wall_seconds':round(time.monotonic()-start,3)})
        write_json(done,mapping)
        print(f'DONE {method}/{dataset} {j}/{total} ({len(rows)} rows, {time.monotonic()-start:.1f}s)',flush=True)
    execution=out/'execution.json'
    info=json.loads(execution.read_text()) if execution.exists() else {}
    for r in rows:
        r['method']=method;r['dataset']=dataset
        r['benchmark_workers']=info.get('configured_workers','unknown')
        r['timing_mode']=info.get('timing_mode','legacy_unverified')
    return rows


def run_group(method,dataset,paths,chunk_size,phase,workers):
    base=ROOT/'results'/phase/method/dataset
    base.mkdir(parents=True,exist_ok=True)
    sig={**signature(method,paths,dataset),'chunk_size':chunk_size}
    manifest=base/'plan.json'
    if manifest.exists():
        if json.loads(manifest.read_text()) != sig:
            raise RuntimeError(f'{base}: existing plan differs. Preserve or rename old results before restarting.')
    else:
        write_json(manifest,sig)
    chunks=[paths[i:i+chunk_size] for i in range(0,len(paths),chunk_size)]
    completed={}
    def record(j,rows):
        completed[j]=rows
        all_rows=[r for k in sorted(completed) for r in completed[k]]
        tmp=base/'per_image_all.tmp'
        with tmp.open('w',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=list(all_rows[0]))
            writer.writeheader();writer.writerows(all_rows)
        tmp.replace(base/'per_image_all.csv')
        print(f'PROGRESS {method}/{dataset}: {len(all_rows)}/{2*len(paths)} rows validated',flush=True)
    if workers==1:
        for j,chunk in enumerate(chunks,1):
            record(j,run_chunk(method,dataset,chunk,j,len(chunks),base,workers))
    else:
        # Only submit up to workers jobs at a time; stop scheduling on failure.
        pending={}
        jobs=iter(enumerate(chunks,1))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            def submit_next():
                job=next(jobs,None)
                if job is not None:
                    j,chunk=job
                    f=pool.submit(run_chunk,method,dataset,chunk,j,len(chunks),base,workers)
                    pending[f]=j
            for _ in range(workers): submit_next()
            while pending:
                finished,_=wait(pending,return_when=FIRST_COMPLETED)
                for f in finished:
                    j=pending.pop(f)
                    record(j,f.result())
                for _ in finished: submit_next()
    print(f'COMPLETE {method}/{dataset}: {sum(map(len,completed.values()))} rows',flush=True)


def main():
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--phase',choices=['extended_pilot','full'],required=True)
    ap.add_argument('--method',choices=[*METHODS,'all'],default='all')
    ap.add_argument('--dataset',choices=[*EXPECTED,'all'],default='all')
    ap.add_argument('--chunk-size',type=int,default=20)
    ap.add_argument('--workers',type=int,default=1,help='Concurrent engine subprocesses per dataset/method; parallel timings are not isolated')
    args=ap.parse_args()
    if args.chunk_size<1: ap.error('--chunk-size must be positive')
    if args.workers<1: ap.error('--workers must be positive')
    datasets=list(EXPECTED) if args.dataset=='all' else [args.dataset]
    methods=METHODS if args.method=='all' else [args.method]
    lockdir=ROOT/'results'/args.phase
    lockdir.mkdir(parents=True,exist_ok=True)
    with (lockdir/'.runner.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Another upgraded runner is active for this phase. Do not run duplicate jobs.')
        for dataset in datasets:
            paths=discover(dataset)
            if args.phase=='extended_pilot':
                paths=representative(paths)
                print(f'{dataset} representative inputs:',flush=True)
                for p in paths:
                    with Image.open(p) as im: print(f'  {p.name} {im.mode} {im.size}',flush=True)
            for method in methods:
                run_group(method,dataset,paths,args.chunk_size,args.phase,args.workers)

if __name__=='__main__':
    main()

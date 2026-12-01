"""v3s_repair.py - repair a damaged copy of a GGUF file with bytes from the publisher's file.

Modes
  plan   <local.gguf> <start> <end>              what a span repair would download; checks the publisher's file size
  span   <local.gguf> <start> <end> <workdir>    download bytes [start, end) from the publisher and write them into the
                                                local file (4 parallel pieces, each checked for length)
  full   <local.gguf> <dest.gguf> <workdir>      download the whole publisher's file into dest (nothing touches local)
  sha    <file.gguf>                            SHA-256 of a file, against the publisher's hash

Safety: before anything is written into the local file, its bytes of the span are copied to
<workdir>\\backup-span.bin. `restore <local.gguf> <backup-span.bin> <start>` copies them back.
After a span or full repair the whole file is hashed and compared with the publisher's published hash.
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

URL = 'https://huggingface.co/nokeepai/Inkling-2-Mini-Unbound-GGUF/resolve/main/Inkling-2-Mini-Unbound-v3-IQ3_M.gguf'
EXPECT = '7744ceb97e843007661a7195a0bc9fbea1080fd8431f72ec080b6126feaf0884'
SIZE = 13258938528
PAGE = 4096
N = 4
CHUNK = 64 << 20


def log(msg):
    print(time.strftime('%H:%M:%S '), msg, flush=True)


def curl(args, timeout=7200):
    return subprocess.run(['curl.exe', '-sL', '--retry', '5', '--retry-delay', '3', '--retry-all-errors', '--connect-timeout', '30',
                           '--max-time', str(timeout)] + args + [URL], capture_output=True)


def publisher_size():
    r = subprocess.run(['curl.exe', '-sIL', '--connect-timeout', '30', '-r', '0-0', URL], capture_output=True, text=True)
    for line in r.stdout.lower().splitlines():
        if line.startswith('content-range:'):
            return int(line.rsplit('/', 1)[1].strip())
    return None


def download_piece(a, b, part):
    """bytes [a, b) into part; resumes what a broken request left behind"""
    for attempt in range(1, 41):
        have = part.stat().st_size if part.exists() else 0
        if have >= b - a:
            if have > b - a:
                part.write_bytes(part.read_bytes()[: b - a])
            return True
        if have:
            # keep the last partial megabyte out of the way: a broken transfer can end mid-buffer
            keep = max(0, have - (1 << 20))
            with open(part, 'r+b') as fh:
                fh.truncate(keep)
            have = keep
        tmp = part.with_suffix('.tmp')
        r = curl(['-r', f'{a + have}-{b - 1}', '-o', str(tmp)], timeout=7200)
        got = tmp.stat().st_size if tmp.exists() else 0
        if got:
            with open(part, 'ab') as out, open(tmp, 'rb') as inp:
                shutil.copyfileobj(inp, out, 1 << 20)
            tmp.unlink()
        log(f'  piece {part.name}: attempt {attempt}, curl exit {r.returncode}, now {have + got} of {b - a} bytes')
    return part.stat().st_size == b - a


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb', buffering=0) as fh:
        while True:
            b = fh.read(CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def free_bytes(path):
    return shutil.disk_usage(pathlib.Path(path).anchor).free


def cmd_plan(local, a, b):
    local_size = os.path.getsize(local)
    remote = publisher_size()
    print(f'local size {local_size}; publisher size {remote}; same: {local_size == remote == SIZE}')
    a, b = int(a), int(b)
    print(f'span {a} to {b}: {b - a} bytes = {(b - a) / 1e9:.2f} GB in {N} pieces; at 6 MB/s about {(b - a) / 6.5e6 / 60:.0f} minutes')
    print(f'free space on the drive: {free_bytes(local) / 1e9:.1f} GB; a span repair needs {(b - a) / 1e9:.1f} GB for the pieces and {(b - a) / 1e9:.1f} GB for the backup')


def cmd_span(local, a, b, work):
    a, b = int(a), int(b)
    work = pathlib.Path(work)
    (work / 'span').mkdir(parents=True, exist_ok=True)
    if os.path.getsize(local) != SIZE:
        raise SystemExit('local file size is not the publisher size; nothing done')
    pieces = []
    step = (b - a + N - 1) // N
    step = (step + PAGE - 1) // PAGE * PAGE
    s = a
    while s < b:
        e = min(b, s + step)
        pieces.append((s, e, work / 'span' / f'part{len(pieces)}'))
        s = e
    t0 = time.time()
    with ThreadPoolExecutor(N) as ex:
        ok = list(ex.map(lambda p: download_piece(p[0], p[1], p[2]), pieces))
    dt = time.time() - t0
    log(f'download finished in {dt / 60:.1f} min ({(b - a) / dt / 1e6:.2f} MB/s); all pieces complete: {all(ok)}')
    if not all(ok):
        raise SystemExit('a piece is incomplete; nothing was written into the model file')
    # check: the known junk pages inside the span must change, and router pages must hold clean floats
    try:
        info = json.load(open(work / 'pages-v3.json'))
        junk = [p for p in info['junk_list'] if a // PAGE <= p < b // PAGE]
    except Exception:
        junk = []
    with open(local, 'rb', buffering=0) as fh, open(work / 'span-check.txt', 'w') as rep:
        same = clean = 0
        for p in junk:
            s0, e0, part = next(x for x in pieces if x[0] <= p * PAGE < x[1])
            with open(part, 'rb', buffering=0) as pf:
                pf.seek(p * PAGE - s0)
                new = pf.read(PAGE)
            fh.seek(p * PAGE)
            old = fh.read(PAGE)
            same += int(new == old)
            arr = np.frombuffer(new, np.float32)
            clean += int(np.isfinite(arr).all() and float(np.abs(arr).max()) < 1e4)
        rep.write(f'known junk pages inside the span: {len(junk)}; unchanged after download: {same}; now clean as float32: {clean}\n')
        log(f'known junk pages inside the span: {len(junk)}; still equal to the old bytes: {same}; clean as float32 now: {clean}')
        if junk and same == len(junk):
            raise SystemExit('the downloaded bytes equal the damaged bytes at every junk page; nothing was written')
    # backup, then write
    back = work / 'backup-span.bin'
    if not (back.exists() and back.stat().st_size == b - a):
        with open(local, 'rb', buffering=0) as src, open(back, 'wb') as dst:
            src.seek(a)
            left = b - a
            while left:
                c = src.read(min(CHUNK, left))
                if not c:
                    break
                dst.write(c)
                left -= len(c)
            dst.flush()
            os.fsync(dst.fileno())
    if back.stat().st_size != b - a:
        raise SystemExit('backup is not complete; nothing was written into the model file')
    log(f'backup of the old bytes: {back} ({back.stat().st_size} bytes)')
    with open(local, 'r+b', buffering=0) as out:
        for s0, e0, part in pieces:
            out.seek(s0)
            with open(part, 'rb', buffering=0) as pf:
                shutil.copyfileobj(pf, out, CHUNK)
        out.flush()
        os.fsync(out.fileno())
    log('new bytes written into the model file')
    h = sha256(local)
    log(f'SHA-256 of the whole file: {h}')
    log('MATCH: the file is now identical to the publisher\'s file' if h == EXPECT else 'NO MATCH: bytes outside the span still differ from the publisher')
    json.dump({'sha256': h, 'match': h == EXPECT, 'span': [a, b], 'time': time.strftime('%Y-%m-%d %H:%M:%S')}, open(work / 'repair-result.json', 'w'))


def cmd_full(local, dest, work):
    work = pathlib.Path(work)
    (work / 'full').mkdir(parents=True, exist_ok=True)
    need = SIZE + (1 << 30)
    if free_bytes(dest) < need:
        raise SystemExit(f'not enough free space for a second copy: {free_bytes(dest) / 1e9:.1f} GB free, {need / 1e9:.1f} needed; nothing done')
    if publisher_size() != SIZE:
        raise SystemExit('publisher file size differs; nothing done')
    pieces = []
    step = (SIZE + N - 1) // N
    for i in range(N):
        pieces.append((i * step, min(SIZE, (i + 1) * step), work / 'full' / f'part{i}'))
    t0 = time.time()
    with ThreadPoolExecutor(N) as ex:
        ok = list(ex.map(lambda p: download_piece(p[0], p[1], p[2]), pieces))
    log(f'download finished in {(time.time() - t0) / 60:.1f} min; all pieces complete: {all(ok)}')
    if not all(ok):
        raise SystemExit('a piece is incomplete; the local file was not touched')
    with open(dest, 'wb') as out:
        for s0, e0, part in pieces:
            with open(part, 'rb', buffering=0) as pf:
                shutil.copyfileobj(pf, out, CHUNK)
        out.flush()
        os.fsync(out.fileno())
    h = sha256(dest)
    log(f'SHA-256 of {dest}: {h}')
    log('MATCH with the publisher' if h == EXPECT else 'NO MATCH: the download is not identical to the publisher\'s file')


def cmd_restore(local, back, a):
    a = int(a)
    n = os.path.getsize(back)
    with open(local, 'r+b', buffering=0) as out, open(back, 'rb', buffering=0) as inp:
        out.seek(a)
        shutil.copyfileobj(inp, out, CHUNK)
        out.flush()
        os.fsync(out.fileno())
    log(f'old bytes written back: {n} bytes at offset {a}')


def main():
    m = sys.argv[1]
    if m == 'plan':
        cmd_plan(*sys.argv[2:5])
    elif m == 'span':
        cmd_span(*sys.argv[2:6])
    elif m == 'full':
        cmd_full(*sys.argv[2:5])
    elif m == 'sha':
        h = sha256(sys.argv[2])
        log(f'{h}  {"MATCH with the publisher" if h == EXPECT else "differs from the publisher"}')
    elif m == 'restore':
        cmd_restore(*sys.argv[2:5])
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main()

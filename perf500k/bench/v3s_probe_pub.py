"""v3s_probe_pub.py - fetch a few damaged pages from the publisher's file and compare. Read-only for the local file.

Downloads in total about 32 MB with curl.exe (a few 4 KiB pages, one 16 MB single-stream range, four 4 MB ranges).

Usage: python v3s_probe_pub.py <local.gguf> <pages.json> <work dir>
"""
import json
import os
import pathlib
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, r'D:\perf500k\tools')
from gguf_reader import GGUFFile  # noqa: E402

URL = 'https://huggingface.co/nokeepai/Inkling-2-Mini-Unbound-GGUF/resolve/main/Inkling-2-Mini-Unbound-v3-IQ3_M.gguf'
PAGE = 4096


def fetch(a, b, out):
    """bytes a..b inclusive from the publisher; returns the bytes or None"""
    cmd = ['curl.exe', '-sL', '--retry', '3', '--retry-delay', '2', '--connect-timeout', '20', '--max-time', '300',
           '-r', f'{a}-{b}', '-o', str(out), URL]
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True)
    dt = time.time() - t0
    data = out.read_bytes() if out.exists() else b''
    return data, dt


def f32stats(b):
    a = np.frombuffer(b[: len(b) // 4 * 4], np.float32)
    fin = a[np.isfinite(a)]
    return f'values={a.size} nan={int(np.isnan(a).sum())} inf={int(np.isinf(a).sum())} absmax={float(np.abs(fin).max()) if fin.size else 0:.4g}'


def main():
    local, pages_json, work = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
    work.mkdir(exist_ok=True)
    g = GGUFFile(pathlib.Path(local))
    base = g.data_start
    junk = set(json.load(open(pages_json))['junk_list'])
    tens = {t.name: t for t in g.tensors}
    fh = open(local, 'rb', buffering=0)

    def local_bytes(a, n):
        fh.seek(a)
        return fh.read(n)

    print('=== 1. the router tensors: damaged pages, local against publisher ===')
    fetched_pages = 0
    for name in ('blk.10.ffn_gate_inp.weight', 'blk.12.ffn_gate_inp.weight', 'blk.13.ffn_gate_inp.weight'):
        t = tens[name]
        s, n = base + t.offset, t.expected_bytes()
        pages = [p for p in range(s // PAGE, (s + n - 1) // PAGE + 1) if p in junk]
        print(f'{name}: offset {s}, {n} bytes, damaged pages {len(pages)} of {(n + PAGE - 1) // PAGE}: {pages[:12]}')
        for p in pages[:3] + pages[-1:]:
            a = p * PAGE
            lo = local_bytes(a, PAGE)
            pub, dt = fetch(a, a + PAGE - 1, work / 'p.bin')
            fetched_pages += 1
            same = (pub == lo)
            print(f'   page {p}: publisher gave {len(pub)} bytes in {dt:.1f} s, identical to local: {same}')
            print(f'      local     as float32: {f32stats(lo)}')
            print(f'      publisher as float32: {f32stats(pub)}')
    # one control page of a router that is not damaged
    t = tens['blk.10.ffn_gate_inp.weight']
    s = base + t.offset
    ctrl = next(p for p in range(s // PAGE, (s + s and s + t.expected_bytes() - 1) // PAGE + 1) if p not in junk)
    pub, dt = fetch(ctrl * PAGE, ctrl * PAGE + PAGE - 1, work / 'p.bin')
    print(f'control: an undamaged router page ({ctrl}): publisher identical to local: {pub == local_bytes(ctrl * PAGE, PAGE)} ({dt:.1f} s)')

    print('=== 2. a damaged page inside an expert tensor ===')
    jl = sorted(junk)
    p = jl[len(jl) // 2]
    pub, dt = fetch(p * PAGE, p * PAGE + PAGE - 1, work / 'p.bin')
    lo = local_bytes(p * PAGE, PAGE)
    print(f'page {p} (offset {p * PAGE}): publisher gave {len(pub)} bytes, identical to local: {pub == lo}')
    arr = np.frombuffer(pub[: PAGE // 110 * 110], np.uint8).reshape(-1, 110)[:, :2].copy().view(np.float16).astype(np.float32)[:, 0]
    arr2 = np.frombuffer(lo[: PAGE // 110 * 110], np.uint8).reshape(-1, 110)[:, :2].copy().view(np.float16).astype(np.float32)[:, 0]
    print(f'   scales with |scale| >= 2: local {int((np.abs(arr2) >= 2).sum())} of {arr2.size}, publisher {int((np.abs(arr) >= 2).sum())} of {arr.size}')

    print('=== 3. speed of the link to the publisher ===')
    a = 1_000_000_000
    n = 16 << 20
    pub, dt = fetch(a, a + n - 1, work / 'r.bin')
    print(f'single stream: {len(pub) / 1e6:.0f} MB in {dt:.1f} s = {len(pub) / 1e6 / dt:.2f} MB/s; identical to the local file: {pub == local_bytes(a, len(pub))}')
    m = 4 << 20
    procs = []
    t0 = time.time()
    for i in range(4):
        out = work / f'r{i}.bin'
        cmd = ['curl.exe', '-sL', '--retry', '2', '--connect-timeout', '20', '--max-time', '300', '-r', f'{a + i * m}-{a + (i + 1) * m - 1}',
               '-o', str(out), URL]
        procs.append((subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), out, i))
    ok = 0
    tot = 0
    for pr, out, i in procs:
        pr.wait()
        b = out.read_bytes() if out.exists() else b''
        tot += len(b)
        ok += int(b == local_bytes(a + i * m, len(b)))
    dt = time.time() - t0
    print(f'four parallel streams: {tot / 1e6:.0f} MB in {dt:.1f} s = {tot / 1e6 / dt:.2f} MB/s; parts identical to the local file: {ok} of 4')


if __name__ == '__main__':
    main()

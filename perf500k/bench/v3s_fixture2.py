"""v3s_fixture2.py - make the v3 test copy compute finite numbers. Changes only the test copy.

1. Every page (4 KiB) that is byte-identical to another, non-zero page of the copy is set to zero (in a healthy
   weight file two pages are never identical; in the damaged v3 they are misplaced copies).
2. Every page of the float32 tensors that held garbage in the original file is set to zero.
The result is still a damaged model that talks nonsense, but without not-a-number values, so the engine's
tokens can be compared before and after a patch.

Usage: python v3s_fixture2.py <test copy.gguf> <scan-v3.json> <out.json>
"""
import collections
import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, r'D:\perf500k\tools')
from gguf_reader import GGUFFile  # noqa: E402

PAGE = 4096
CHUNK = 64 << 20
C = np.random.default_rng(12345).integers(1, 2**63 - 1, size=512, dtype=np.int64).astype(np.uint64)


def main():
    path, scan_json, out_json = sys.argv[1:4]
    g = GGUFFile(pathlib.Path(path))
    base = g.data_start
    npages = (g._size + PAGE - 1) // PAGE
    # 1. hash every page, find the non-zero ones that occur more than once
    hashes = np.zeros(npages, dtype=np.uint64)
    nonzero = np.ones(npages, bool)
    with open(path, 'rb', buffering=0) as fh:
        p0 = 0
        while True:
            data = fh.read(CHUNK)
            if not data:
                break
            n = len(data) // PAGE
            if n:
                arr = np.frombuffer(data, np.uint8, n * PAGE).reshape(n, PAGE)
                nonzero[p0:p0 + n] = arr.any(axis=1)
                hashes[p0:p0 + n] = np.bitwise_xor.reduce(arr.view(np.uint64) * C, axis=1)
            p0 += n
    # 1b. the non-zero pages whose content occurs more than once: equal hashes are neighbours in the sorted order
    order = np.argsort(hashes, kind='stable')
    sh = hashes[order]
    same = sh[1:] == sh[:-1]
    dup_mask = np.zeros(npages, bool)
    dup_mask[order[:-1][same]] = True
    dup_mask[order[1:][same]] = True
    dup_mask &= nonzero
    dup_pages = set(int(p) for p in np.nonzero(dup_mask)[0])
    # groups: a run of equal hashes that has at least two pages
    groups = 0
    run_len = 1
    for i in range(1, sh.size):
        if sh[i] == sh[i - 1]:
            run_len += 1
        else:
            if run_len > 1:
                groups += 1
            run_len = 1
    if run_len > 1:
        groups += 1
    # 2. the float tensors that held garbage in the original
    bad = [t['name'] for t in json.load(open(scan_json))['tensors'] if t.get('type') == 'F32' and (t.get('f_nan') or t.get('f_inf'))]
    tensor_pages = set()
    by_name = {t.name: t for t in g.tensors}
    for name in bad:
        t = by_name[name]
        s, n = base + t.offset, t.expected_bytes()
        tensor_pages.update(range(s // PAGE, (s + n - 1) // PAGE + 1))
    allp = sorted(dup_pages | tensor_pages)
    zero = bytes(PAGE)
    with open(path, 'r+b', buffering=0) as fh:
        for p in allp:
            fh.seek(p * PAGE)
            fh.write(zero)
        fh.flush()
        import os
        os.fsync(fh.fileno())
    json.dump({'duplicate_groups': groups, 'duplicate_pages': len(dup_pages), 'float_tensors': bad, 'float_tensor_pages': len(tensor_pages),
               'pages_zeroed': len(allp), 'bytes_zeroed': len(allp) * PAGE}, open(out_json, 'w'), indent=1)
    print(f'identical-page groups (non-zero): {groups}, their pages: {len(dup_pages)}; float tensors with garbage in the original: {len(bad)}, '
          f'their pages: {len(tensor_pages)}; pages set to zero in all: {len(allp)} ({len(allp) * PAGE / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()

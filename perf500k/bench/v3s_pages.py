"""v3s_pages.py - map every junk page (4 KiB) in a GGUF file. Read-only.

Two detectors, page by page (4,096 bytes):
 * F32 tensor: a page is junk when it holds a NaN, an infinite value, or a value above 1e4 in absolute value.
 * quantized tensor with a known block layout: every block starts with an f16 scale (Q6_K: at offset 208). In real
   data that scale is small. In random bytes about half of the scales are 2 or larger. A page is junk when more
   than 20 % of its blocks have such a scale.
It also hashes every page and tells whether junk pages are copies of other pages of the same file.

Usage: python v3s_pages.py <file.gguf> <out.json> [label]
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
LIMIT = 1e4
RATIO = 0.2
D_OFFSET = {'IQ3_S': (0, 110), 'Q8_0': (0, 34), 'IQ4_NL': (0, 18), 'Q5_0': (0, 22), 'Q6_K': (208, 210)}
C = np.random.default_rng(12345).integers(1, 2**63 - 1, size=512, dtype=np.int64).astype(np.uint64)


def main():
    import os
    if os.environ.get('V3S_LOWPRI') == '1':      # run in the background without disturbing the PC
        import ctypes
        import ctypes.wintypes
        k32 = ctypes.windll.kernel32
        k32.SetPriorityClass(k32.GetCurrentProcess(), 0x00000040)          # IDLE_PRIORITY_CLASS
        k32.SetThreadPriority(k32.GetCurrentThread(), ctypes.c_int(-15))    # THREAD_PRIORITY_IDLE
    path, out = sys.argv[1], sys.argv[2]
    label = sys.argv[3] if len(sys.argv) > 3 else pathlib.Path(path).name
    g = GGUFFile(pathlib.Path(path))
    size = g._size
    npages = (size + PAGE - 1) // PAGE
    junk = np.zeros(npages, np.int8)          # 1 = junk, 0 = clean, -1 = not covered (header, padding)
    owner = {}
    ratios = collections.defaultdict(list)    # per type: sampled per-page ratios, to show the detectors separate
    bad_f32_pages = []
    with open(path, 'rb', buffering=0) as fh:
        for t in g.tensors:
            start = g.data_start + t.offset
            nbytes = t.expected_bytes()
            if nbytes is None:
                continue
            fh.seek(start)
            pos = start
            left = nbytes
            if t.type_name == 'F32':
                a = np.frombuffer(fh.read(nbytes), np.float32)
                bad = np.nonzero(np.isnan(a) | np.isinf(a) | (np.abs(a) > LIMIT))[0]
                if bad.size:
                    pg = np.unique((start + 4 * bad) // PAGE)
                    bad_f32_pages.extend(int(p) for p in pg)
                for p in range(start // PAGE, (start + nbytes - 1) // PAGE + 1):
                    owner.setdefault(p, []).append(t.name)
                continue
            if t.type_name not in D_OFFSET:
                continue
            off, bs = D_OFFSET[t.type_name]
            first_page = start // PAGE
            carry = b''
            while left > 0:
                n = min(CHUNK, left)
                data = fh.read(n)
                left -= n
                buf = carry + data
                base = pos - len(carry)
                nb = len(buf) // bs
                if nb:
                    arr = np.frombuffer(buf, np.uint8, nb * bs).reshape(nb, bs)
                    bits = arr[:, off:off + 2].copy().view(np.uint16)[:, 0]
                    mid = ((bits >> 10) >= 15) & ((bits >> 10) <= 30)
                    blk_start = base + np.arange(nb, dtype=np.int64) * bs
                    pg = blk_start // PAGE
                    lo, hi = int(pg[0]), int(pg[-1])
                    cnt = np.bincount(pg - lo, minlength=hi - lo + 1)
                    m = np.bincount(pg[mid] - lo, minlength=hi - lo + 1)
                    r = m / np.maximum(cnt, 1)
                    sel = (cnt >= 4) & (r >= RATIO)
                    for p in np.nonzero(sel)[0]:
                        junk[lo + int(p)] = 1
                    small = (cnt >= 4) & (r < RATIO)
                    # keep a sample of clean ratios per type (first tensor of each type only)
                    if len(ratios[t.type_name]) < 4000:
                        ratios[t.type_name].extend(r[small][:: max(1, int(small.sum()) // 2000)].tolist())
                carry = buf[nb * bs:]
                pos += n
            for p in range(start // PAGE, (start + nbytes - 1) // PAGE + 1):
                owner.setdefault(p, []).append(t.name)
    for p in bad_f32_pages:
        junk[p] = 1
    # pages the detectors never looked at: header and gaps
    covered = np.zeros(npages, bool)
    for p in owner:
        covered[p] = True
    junk[~covered] = -1
    pages = np.nonzero(junk == 1)[0]
    clusters = []
    if pages.size:
        brk = np.nonzero(np.diff(pages) > 64)[0]         # a new cluster after a gap of more than 64 pages (256 KiB)
        for grp in np.split(pages, brk + 1):
            clusters.append([int(grp[0]), int(grp[-1]), int(grp.size)])
    # hash every page and look for junk pages that are copies of other pages
    hashes = np.zeros(npages, dtype=np.uint64)
    with open(path, 'rb', buffering=0) as fh:
        p0 = 0
        while True:
            data = fh.read(CHUNK)
            if not data:
                break
            n = len(data) // PAGE
            if n:
                arr = np.frombuffer(data, np.uint8, n * PAGE).reshape(n, PAGE).view(np.uint64)
                hashes[p0:p0 + n] = np.bitwise_xor.reduce(arr * C, axis=1)
            p0 += n
    uniq, counts = np.unique(hashes, return_counts=True)
    dup_total = int((counts > 1).sum())
    jh = hashes[pages] if pages.size else np.zeros(0, np.uint64)
    pos = np.searchsorted(uniq, jh)
    pos[pos >= uniq.size] = 0
    jcount = counts[pos]
    copies = int(((jcount > 1) & (uniq[pos] == jh)).sum()) if pages.size else 0
    # a junk page that equals its right or left neighbour (data written twice)
    by_type = collections.Counter()
    for p in pages:
        names = owner.get(int(p), ['?'])
        by_type[names[0].split('.')[-1] if len(names) == 1 else '|'.join(sorted({n.split('.')[-1] for n in names}))] += 1
    by_layer = collections.Counter()
    for p in pages:
        for n in owner.get(int(p), ['?']):
            by_layer[n.split('.')[1] if n.startswith('blk.') else 'other'] += 1
    res = {'label': label, 'file': path, 'size': size, 'pages': int(npages), 'covered_pages': int(covered.sum()),
           'junk_pages': int(pages.size), 'junk_bytes': int(pages.size * PAGE), 'junk_list': [int(p) for p in pages],
           'clusters': clusters, 'by_tensor_suffix': dict(by_type), 'by_layer': dict(by_layer),
           'junk_pages_copied_from_elsewhere': copies, 'duplicate_page_values_in_file': dup_total}
    pathlib.Path(out).write_text(json.dumps(res), encoding='utf-8')
    print(f'=== {label}: {npages} pages; {int(covered.sum())} examined; junk pages: {pages.size} ({pages.size * PAGE / 1e6:.2f} MB) ===')
    if pages.size:
        print(f'first junk page {int(pages[0])} (offset {int(pages[0]) * PAGE}), last {int(pages[-1])} (offset {int(pages[-1]) * PAGE})')
        dens = pages.size / (int(pages[-1]) - int(pages[0]) + 1)
        print(f'density inside that span: {100 * dens:.2f} % of the pages; clusters: {len(clusters)}')
        sizes = collections.Counter(min(c[2], 64) for c in clusters)
        print('cluster length in pages (pages: count, 64 = 64 or more): ' + ', '.join(f'{k}: {v}' for k, v in sorted(sizes.items())))
        big = sorted(clusters, key=lambda c: -c[2])[:12]
        print('largest clusters (first page, last page, pages): ' + ' | '.join(f'{c[0]}, {c[1]}, {c[2]}' for c in big))
        print(f'junk pages that are a copy of another page of this file: {copies}; different page values that occur more than once in the file: {dup_total}')
        print('by tensor kind: ' + ', '.join(f'{k} {v}' for k, v in by_type.most_common(12)))
        print('by layer: ' + ', '.join(f'{k}:{v}' for k, v in sorted(by_layer.items())))
        mods = collections.Counter(int(p) % 16 for p in pages)
        print('position of the junk pages inside their 64 KiB block (0 to 15): ' + ' '.join(f'{mods.get(k, 0)}' for k in range(16)))
    for ty, r in ratios.items():
        a = np.array(r)
        print(f'detector check {ty}: clean pages sampled {a.size}, largest ratio seen {a.max() if a.size else 0:.3f}, pages above 0.05: {int((a > 0.05).sum())}')


if __name__ == '__main__':
    main()

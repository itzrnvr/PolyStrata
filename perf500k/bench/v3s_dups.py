"""v3s_dups.py - where are the identical clean pages? Read-only.

v3s_pages.py found junk pages (content that cannot be weights). This script lists the other groups of identical
pages, which look like valid weights, and says whether they lie inside the damaged span.

Usage: python v3s_dups.py <file.gguf> <pages.json> <out.json>
"""
import collections
import json
import sys

import numpy as np

sys.path.insert(0, r'D:\perf500k\tools')
from gguf_reader import GGUFFile  # noqa: E402

PAGE = 4096
CHUNK = 64 << 20
C = np.random.default_rng(12345).integers(1, 2**63 - 1, size=512, dtype=np.int64).astype(np.uint64)


def main():
    path, pages_json, out_json = sys.argv[1:4]
    g = GGUFFile(pathlib_path(path))
    info = json.load(open(pages_json))
    junk = np.zeros(10**9, bool)
    j = np.array(info['junk_list'], dtype=np.int64)
    size = g._size
    npages = (size + PAGE - 1) // PAGE
    is_junk = np.zeros(npages, bool)
    is_junk[j] = True
    span0, span1 = int(j.min()), int(j.max())
    hs = []
    with open(path, 'rb', buffering=0) as fh:
        while True:
            data = fh.read(CHUNK)
            if not data:
                break
            n = len(data) // PAGE
            if n:
                arr = np.frombuffer(data, np.uint8, n * PAGE).reshape(n, PAGE).view(np.uint64)
                hs.append(np.bitwise_xor.reduce(arr * C, axis=1))
    h = np.concatenate(hs)
    order = np.argsort(h, kind='stable')
    sh = h[order]
    b = np.nonzero(np.diff(sh))[0] + 1
    starts = np.concatenate(([0], b))
    ends = np.concatenate((b, [h.size]))
    # tensor lookup: page -> tensor name (by file offset)
    base = g.data_start
    tens = sorted(((base + t.offset, base + t.offset + t.expected_bytes(), t.name, t.type_name) for t in g.tensors if t.expected_bytes()))
    ts = np.array([x[0] for x in tens])

    def tensor_of(p):
        k = int(np.searchsorted(ts, p * PAGE, side='right') - 1)
        if 0 <= k < len(tens) and tens[k][0] <= p * PAGE < tens[k][1]:
            return tens[k][2], tens[k][3]
        return 'header/padding', '-'

    clean_groups = []
    inside = collections.Counter()
    kinds = collections.Counter()
    for s, e in zip(starts, ends):
        if e - s < 2:
            continue
        pages = [int(x) for x in order[s:e]]
        if any(is_junk[p] for p in pages):
            continue
        clean_groups.append(pages)
        allin = all(span0 <= p <= span1 for p in pages)
        anyin = any(span0 <= p <= span1 for p in pages)
        inside['all pages inside the damaged span' if allin else ('some inside' if anyin else 'all outside')] += 1
        n0, t0 = tensor_of(pages[0])
        kinds[(n0.split('.')[-1] if n0.startswith('blk.') else n0, t0)] += 1
    ex = []
    for pages in clean_groups[:4000]:
        ex.append(pages[:6] + [tensor_of(pages[0])[0]])
    json.dump({'summary': dict(inside), 'kinds': {f'{k[0]} {k[1]}': v for k, v in kinds.items()}, 'examples': ex[:400]}, open(out_json, 'w'))
    print(f'identical clean page groups: {len(clean_groups)}; junk span pages {span0}..{span1}')
    print('  ' + ', '.join(f'{k}: {v}' for k, v in inside.items()))
    print('by tensor kind (first 10): ' + ', '.join(f'{k}={v}' for k, v in kinds.most_common(10)))
    dist = collections.Counter()
    for pages in clean_groups:
        for a, bb in zip(pages, pages[1:]):
            dist['same tensor, under 1 MiB apart' if bb - a < 256 else ('under 64 MiB' if bb - a < 16384 else 'farther')] += 1
    print('distance between the copies: ' + ', '.join(f'{k}: {v}' for k, v in dist.items()))
    for pages in ex[:8]:
        print('   example:', pages)


def pathlib_path(p):
    import pathlib
    return pathlib.Path(p)


if __name__ == '__main__':
    main()

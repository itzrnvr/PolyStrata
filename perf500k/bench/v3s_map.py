"""v3s_map.py - where do the junk pages of a file come from? Read-only.

For every junk page (list from v3s_pages.py) it finds the other pages with identical content and reports the
distance between them: a constant distance means a block of the file was written at a wrong offset.

Usage: python v3s_map.py <file.gguf> <pages.json> <out.json>
"""
import collections
import json
import sys

import numpy as np

PAGE = 4096
CHUNK = 64 << 20
C = np.random.default_rng(12345).integers(1, 2**63 - 1, size=512, dtype=np.int64).astype(np.uint64)


def hashes_of(path):
    out = []
    with open(path, 'rb', buffering=0) as fh:
        while True:
            data = fh.read(CHUNK)
            if not data:
                break
            n = len(data) // PAGE
            if n:
                arr = np.frombuffer(data, np.uint8, n * PAGE).reshape(n, PAGE).view(np.uint64)
                out.append(np.bitwise_xor.reduce(arr * C, axis=1))
    return np.concatenate(out)


def main():
    path, pages_json, out_json = sys.argv[1:4]
    info = json.load(open(pages_json))
    junk = sorted(info['junk_list'])
    h = hashes_of(path)
    npages = h.size
    order = np.argsort(h, kind='stable')
    hs = h[order]
    # group equal hashes
    bounds = np.nonzero(np.diff(hs))[0] + 1
    starts = np.concatenate(([0], bounds))
    ends = np.concatenate((bounds, [npages]))
    groups = {}
    is_junk = np.zeros(npages, bool)
    is_junk[junk] = True
    for s, e in zip(starts, ends):
        if e - s > 1:
            groups[int(hs[s])] = [int(x) for x in order[s:e]]
    deltas = collections.Counter()
    pairs = []
    no_twin = []
    twin_junk = 0
    span0, span1 = junk[0], junk[-1]
    for p in junk:
        g = groups.get(int(h[p]))
        if not g:
            no_twin.append(p)
            continue
        others = [q for q in g if q != p]
        if any(is_junk[q] for q in others):
            twin_junk += 1
        for q in others:
            deltas[p - q] += 1
        pairs.append((p, others, [int(h[p])]))
    # duplicated page values that involve no junk page
    clean_groups = sum(1 for k, g in groups.items() if not any(is_junk[q] for q in g))
    res = {'junk': len(junk), 'with_twin': len(pairs), 'no_twin': len(no_twin), 'twin_is_junk_too': twin_junk,
           'span': [span0, span1], 'clean_duplicate_groups': clean_groups,
           'top_deltas': deltas.most_common(25), 'distinct_deltas': len(deltas)}
    pathlib_out = {'summary': res, 'pairs': [(p, o[:6]) for p, o, _ in pairs[:4000]], 'no_twin': no_twin[:2000]}
    with open(out_json, 'w') as fh:
        json.dump(pathlib_out, fh)
    print('junk pages', len(junk), '| with a twin', len(pairs), '| without', len(no_twin), '| twin is junk too', twin_junk)
    print('span of the junk pages (page numbers):', span0, span1, '| offsets GB: %.3f %.3f' % (span0 * PAGE / 1e9, span1 * PAGE / 1e9))
    print('duplicate groups among clean pages only:', clean_groups)
    print('distinct distances junk page minus twin:', len(deltas))
    print('most common distances (pages of 4 KiB): ' + ', '.join(f'{d}:{c}' for d, c in deltas.most_common(25)))
    small = [d for d in deltas.elements() if abs(d) <= 4096]
    print('share of pairs whose twin lies within 16 MiB: %.1f %%' % (100.0 * len(small) / max(1, sum(deltas.values()))))
    print('examples (junk page: its twins): ' + ' | '.join(f'{p}: {o[:4]}' for p, o, _ in pairs[:12]))


if __name__ == '__main__':
    main()

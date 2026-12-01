"""v3s_damage.py - map the damaged byte ranges in the float (F32) tensors of a GGUF file. Read-only.

A value is "garbage" when it is NaN, infinite, or larger than 1e4 in absolute value (healthy F32 weights of this
model stay far below that). Garbage values are merged into runs; the byte range of each run is given as an
offset in the file, so the runs can be compared with the block boundaries of a download.

Usage: python v3s_damage.py <file.gguf> <out.json>
"""
import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, r'D:\perf500k\tools')
from gguf_reader import GGUFFile  # noqa: E402

LIMIT = 1e4
MERGE = 512          # merge garbage marks that are closer than this many values (2 KiB)
MIN_MARKS = 3        # a run needs at least this many garbage values


def main():
    path = sys.argv[1]
    g = GGUFFile(pathlib.Path(path))
    runs = []
    per_tensor = []
    with open(path, 'rb', buffering=0) as fh:
        for t in g.tensors:
            if t.type_name != 'F32':
                continue
            start = g.data_start + t.offset
            n = t.elements
            fh.seek(start)
            a = np.frombuffer(fh.read(n * 4), np.float32)
            bad = np.isnan(a) | np.isinf(a) | (np.abs(a) > LIMIT)
            idx = np.nonzero(bad)[0]
            if idx.size == 0:
                continue
            # split into runs where the gap between two garbage values exceeds MERGE
            brk = np.nonzero(np.diff(idx) > MERGE)[0]
            for grp in np.split(idx, brk + 1):
                if grp.size < MIN_MARKS:
                    # isolated marks: list them one by one
                    for i in grp:
                        runs.append({'tensor': t.name, 'off': int(start + 4 * int(i)), 'len': 4, 'marks': 1,
                                     'start_aligned_64k': False})
                    continue
                a0, a1 = int(grp[0]), int(grp[-1])
                off, ln = int(start + 4 * a0), 4 * (a1 - a0 + 1)
                runs.append({'tensor': t.name, 'off': off, 'len': ln, 'marks': int(grp.size), 'values': a1 - a0 + 1,
                            'start_aligned_64k': off % 65536 == 0, 'end_aligned_64k': (off + ln) % 65536 == 0})
            per_tensor.append({'tensor': t.name, 'garbage_values': int(idx.size), 'values': n})
    runs.sort(key=lambda r: r['off'])
    tot = sum(r['len'] for r in runs)
    aligned = sum(1 for r in runs if r.get('start_aligned_64k') and r.get('end_aligned_64k'))
    out = {'file': path, 'runs': runs, 'total_bytes': tot, 'per_tensor': per_tensor}
    pathlib.Path(sys.argv[2]).write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(f'{len(runs)} garbage runs in {len(per_tensor)} F32 tensors, {tot} bytes in total; runs that start and end on a 64 KiB boundary: {aligned}')
    print('offset          length    marks/values    tensor')
    for r in runs:
        mv = f"{r['marks']}/{r.get('values', 1)}"
        print(f"{r['off']:>13}  {r['len']:>8}  {mv:>12}  {r['tensor']}")


if __name__ == '__main__':
    main()

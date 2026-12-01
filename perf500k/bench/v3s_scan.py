"""v3s_scan.py - look for damaged weight data in a GGUF model file. Read-only, CPU only.

For every tensor: share of zero bytes, the longest run of zero bytes, 64 KiB chunks that are mostly zero
("holes"), and, per quantization block, the scale field (zero, NaN or infinite, largest).
For F32 tensors: NaN, infinite and zero values, largest absolute value.

Usage: python v3s_scan.py <out.json> <tag>=<file.gguf> [<tag>=<file.gguf> ...]
"""
import json
import pathlib
import re
import sys
import time

sys.path.insert(0, r'D:\perf500k\tools')
from gguf_reader import GGUFFile  # noqa: E402

try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None

CHUNK = 64 << 20
BLK = 65536
ZERO_RUN = re.compile(rb'\x00{4096,}')
# where the f16 block scale sits in a block, and the block size
D_OFFSET = {'IQ3_S': (0, 110), 'Q8_0': (0, 34), 'IQ4_NL': (0, 18), 'Q5_0': (0, 22), 'Q6_K': (208, 210)}


def scan(path, tag, out_path):
    g = GGUFFile(pathlib.Path(path))
    res = {'tag': tag, 'file': path, 'size': g._size, 'data_start': g.data_start, 'numpy': np is not None,
           'metadata': {k: (v if isinstance(v, (int, float, str, bool)) else f'<{type(v).__name__} len={len(v)}>')
                        for k, v in g.metadata.items()},
           'tensors': []}
    t0 = time.time()
    tot = zero_tot = 0
    with open(path, 'rb', buffering=0) as fh:
        for t in g.tensors:
            start = g.data_start + t.offset
            nbytes = t.expected_bytes()
            if nbytes is None:
                res['tensors'].append({'name': t.name, 'type': t.type_name, 'error': 'unknown block geometry'})
                continue
            fh.seek(start)
            left = nbytes
            zeros = 0
            longest = 0
            tail_zero = 0
            hole_chunks = []          # 64 KiB chunks with more than 20 % zero bytes
            d_zero = d_bad = d_all = blocks = all_zero_blocks = 0
            d_absmax = 0.0
            f_nan = f_inf = f_zero = f_all = 0
            f_absmax = 0.0
            carry = b''
            pos = 0
            while left > 0:
                n = min(CHUNK, left)
                data = fh.read(n)
                if len(data) != n:
                    res['tensors'].append({'name': t.name, 'error': f'short read at {pos}'})
                    break
                left -= n
                zeros += data.count(0)
                # longest zero run over chunk boundaries
                m = ZERO_RUN.findall(carry + data)
                if m:
                    longest = max(longest, max(len(x) for x in m))
                zc = len(data) - len(data.rstrip(b'\x00'))
                tail_zero = zc if zc == len(data) else zc if tail_zero else 0
                longest = max(longest, tail_zero)
                carry = data[-8192:]
                if np is not None:
                    zc_vec = (np.frombuffer(data, np.uint8).reshape(-1, 4)[: len(data) // 4 * 4].reshape(-1, 4) == 0).all(axis=1)
                    nchunks = len(data) // BLK
                    if nchunks:
                        per = np.add.reduceat(zc_vec[: nchunks * (BLK // 4)].astype(np.int32), np.arange(0, nchunks * (BLK // 4), BLK // 4))
                        bad = np.nonzero(per > int(BLK // 4 * 0.2))[0]
                        for b in bad:
                            hole_chunks.append(pos + int(b) * BLK)
                    if t.type_name in D_OFFSET:
                        off, bs = D_OFFSET[t.type_name]
                        nb = len(data) // bs
                        if nb:
                            arr = np.frombuffer(data, np.uint8, nb * bs).reshape(nb, bs)
                            d = arr[:, off:off + 2].copy().view(np.float16).astype(np.float32)[:, 0]
                            d_all += nb
                            blocks += nb
                            d_zero += int((d == 0).sum())
                            d_bad += int((~np.isfinite(d)).sum())
                            if nb:
                                d_absmax = max(d_absmax, float(np.nanmax(np.abs(d[np.isfinite(d)]))) if np.isfinite(d).any() else d_absmax)
                                all_zero_blocks += int((arr == 0).all(axis=1).sum())
                    elif t.type_name == 'F32':
                        a = np.frombuffer(data, np.float32, len(data) // 4)
                        f_all += a.size
                        f_nan += int(np.isnan(a).sum())
                        f_inf += int(np.isinf(a).sum())
                        f_zero += int((a == 0).sum())
                        fin = a[np.isfinite(a)]
                        if fin.size:
                            f_absmax = max(f_absmax, float(np.abs(fin).max()))
                pos += n
            r = {'name': t.name, 'type': t.type_name, 'shape': t.shape, 'bytes': nbytes, 'offset': t.offset,
                 'zero_pct': round(100.0 * zeros / nbytes, 3), 'longest_zero_run': longest,
                 'hole_chunks': len(hole_chunks), 'hole_first': hole_chunks[:6], 'hole_last': hole_chunks[-3:] if hole_chunks else []}
            if blocks:
                r.update(d_blocks=blocks, d_zero=d_zero, d_nonfinite=d_bad, d_absmax=d_absmax, all_zero_blocks=all_zero_blocks)
            if f_all:
                r.update(f_values=f_all, f_nan=f_nan, f_inf=f_inf, f_zero=f_zero, f_absmax=f_absmax)
            r['anomaly'] = bool(r['hole_chunks'] or d_bad or f_nan or f_inf or all_zero_blocks
                                or (blocks and d_zero > 0.01 * blocks) or (f_all and f_zero > 0.5 * f_all)
                                or (not f_all and r['zero_pct'] > 0.5))
            res['tensors'].append(r)
            tot += nbytes
            zero_tot += zeros
    res['total_bytes'] = tot
    res['total_zero_bytes'] = zero_tot
    res['seconds'] = round(time.time() - t0, 1)
    pathlib.Path(out_path).write_text(json.dumps(res), encoding='utf-8')
    return res


def main():
    out_dir = pathlib.Path(sys.argv[1])
    for arg in sys.argv[2:]:
        tag, path = arg.split('=', 1)
        r = scan(path, tag, out_dir / f'scan-{tag}.json')
        bad = [t for t in r['tensors'] if t.get('anomaly') or t.get('error')]
        print(f'=== {tag}: {len(r["tensors"])} tensors, {r["total_bytes"] / 1e9:.2f} GB, zero bytes {100.0 * r["total_zero_bytes"] / max(1, r["total_bytes"]):.2f} %, '
              f'scanned in {r["seconds"]} s, numpy={r["numpy"]}; tensors with anomalies: {len(bad)} ===')
        for t in bad[:60]:
            keys = ['type', 'bytes', 'zero_pct', 'longest_zero_run', 'hole_chunks', 'd_blocks', 'd_zero', 'd_nonfinite', 'd_absmax', 'all_zero_blocks', 'f_values', 'f_nan', 'f_inf', 'f_zero', 'f_absmax', 'error']
            print('  ' + t['name'] + ' ' + t.get('type', '') + ' ' + ' '.join(f'{k}={t[k]}' for k in keys[1:] if k in t)
                  + (f' hole_first={t["hole_first"]} hole_last={t["hole_last"]}' if t.get('hole_chunks') else ''))
        if len(bad) > 60:
            print(f'  ... {len(bad) - 60} more')


if __name__ == '__main__':
    main()

"""v3s_nsys.py - what one decoded token costs, from an Nsight Systems trace (SQLite export). Read-only.

The trace is cut into tokens at the device-to-host copies of the logits (the engine copies the logits once per
token). For the decode part it reports: wall time per token, time the GPU runs kernels per token, idle time per
token, the number of kernel launches and of other CUDA calls per token, the time the CUDA calls take on the CPU,
and the kernels that take the most time.

Usage: python v3s_nsys.py <trace.sqlite> [logits_bytes]
"""
import collections
import sqlite3
import sys

VOCAB = 201024


def main():
    db = sqlite3.connect(sys.argv[1])
    logits_bytes = int(sys.argv[2]) if len(sys.argv) > 2 else VOCAB * 4
    cur = db.cursor()
    tables = {r[0] for r in cur.execute("select name from sqlite_master where type='table'")}
    cols = lambda t: [r[1] for r in cur.execute(f'pragma table_info("{t}")')]
    kcols = cols('CUPTI_ACTIVITY_KIND_KERNEL')
    strings = {i: v for i, v in cur.execute('select id, value from StringIds')} if 'StringIds' in tables else {}

    def name_of(row, cols_, table_cols):
        for c in ('shortName', 'demangledName', 'nameId', 'name'):
            if c in table_cols:
                v = row[cols_.index(c)]
                return strings.get(v, v) if isinstance(v, int) else v
        return '?'

    kern = []
    for row in cur.execute('select * from CUPTI_ACTIVITY_KIND_KERNEL order by start'):
        s, e = row[kcols.index('start')], row[kcols.index('end')]
        kern.append((s, e, name_of(row, kcols, kcols)))
    mcols = cols('CUPTI_ACTIVITY_KIND_MEMCPY')
    d2h = []
    for row in cur.execute('select * from CUPTI_ACTIVITY_KIND_MEMCPY order by start'):
        b = row[mcols.index('bytes')]
        kind = row[mcols.index('copyKind')] if 'copyKind' in mcols else -1
        if b >= logits_bytes * 0.9 and (kind in (2, 8) or kind == -1):
            d2h.append(row[mcols.index('start')])
    print(f'kernels in the trace: {len(kern)}; device-to-host copies of about {logits_bytes} bytes: {len(d2h)}')
    if len(d2h) < 8:
        print('not enough token boundaries found; the engine may copy the logits in another way')
        return
    t0, t1 = d2h[1], d2h[-1]
    tokens = len(d2h) - 2
    wall = (t1 - t0) / tokens / 1e6
    ks = [k for k in kern if t0 <= k[0] < t1]
    busy = sum(k[1] - k[0] for k in ks) / tokens / 1e6
    print(f'=== decode part: {tokens} tokens between the second and the last logits copy ===')
    print(f'wall time per token          {wall:8.2f} ms  ({1000 / wall:5.1f} tok/s under the tracer)')
    print(f'GPU running kernels per token {busy:8.2f} ms  ({100 * busy / wall:4.1f} % of the wall time)')
    print(f'GPU idle per token           {wall - busy:8.2f} ms')
    print(f'kernel launches per token    {len(ks) / tokens:8.1f}')
    avg = sorted((k[1] - k[0]) / 1e3 for k in ks)
    print(f'kernel duration: median {avg[len(avg) // 2]:.1f} us, 90 % below {avg[int(len(avg) * 0.9)]:.1f} us, longest {avg[-1] / 1e3:.3f} ms')
    if 'CUPTI_ACTIVITY_KIND_RUNTIME' in tables:
        rcols = cols('CUPTI_ACTIVITY_KIND_RUNTIME')
        api = collections.Counter()
        us = collections.Counter()
        for row in cur.execute('select * from CUPTI_ACTIVITY_KIND_RUNTIME'):
            s = row[rcols.index('start')]
            if t0 <= s < t1:
                n = name_of(row, rcols, rcols)
                api[n] += 1
                us[n] += row[rcols.index('end')] - s
        print('CUDA calls on the CPU per token (count, total us per token, average us):')
        for n, c in sorted(api.items(), key=lambda kv: -us[kv[0]])[:12]:
            print(f'   {n:34s} {c / tokens:8.1f}  {us[n] / tokens / 1e3:8.1f}  {us[n] / c / 1e3:7.2f}')
    by = collections.defaultdict(lambda: [0, 0])
    for s, e, n in ks:
        d = by[n]
        d[0] += 1
        d[1] += e - s
    print(f'=== the 30 kernels with the most time per token (launches per token, ms per token, average us, share of the GPU kernel time) ===')
    tot = sum(v[1] for v in by.values())
    for n, (c, t) in sorted(by.items(), key=lambda kv: -kv[1][1])[:30]:
        nm = n if len(n) <= 110 else n[:107] + '...'
        print(f'  {c / tokens:7.1f}  {t / tokens / 1e6:7.3f}  {t / c / 1e3:7.1f}  {100 * t / tot:5.1f} %  {nm}')
    groups = collections.defaultdict(lambda: [0, 0])

    def group(n):
        n2 = n.lower()
        for key, pat in (('doorbell (bell)', 'bell'), ('sparse attention (zha)', 'zha'), ('quantized matrix-vector (mmvq)', 'mmvq'),
                         ('matrix-vector (gemv / mv)', 'gemv'), ('controller (ctrl)', 'ctrl'), ('norms', 'norm'), ('convolution', 'conv'),
                         ('router', 'rout'), ('output head / logits', 'logit'), ('elementwise add / axpy / mix', ('axpy', 'add', 'mix', 'mul')),
                         ('fill / memset', ('memset', 'fill')), ('copy', ('copy', 'cpy'))):
            if pat in n2 if isinstance(pat, str) else any(p in n2 for p in pat):
                return key
        return 'other'
    for n, (c, t) in by.items():
        g = groups[group(n)]
        g[0] += c
        g[1] += t
    print('=== grouped by what a kernel does ===')
    for g, (c, t) in sorted(groups.items(), key=lambda kv: -kv[1][1]):
        print(f'  {c / tokens:7.1f}  {t / tokens / 1e6:7.3f} ms  {100 * t / tot:5.1f} %  {g}')
    # the prompt part, for comparison
    pre = [k for k in kern if k[0] < t0]
    if pre:
        print(f'=== before the decode part: {len(pre)} kernels, {sum(k[1] - k[0] for k in pre) / 1e6:.0f} ms of kernel time in {(t0 - kern[0][0]) / 1e6:.0f} ms ===')


if __name__ == '__main__':
    main()

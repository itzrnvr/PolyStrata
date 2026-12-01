#!/usr/bin/env python3
"""eval_variants.py - is the oracle's low recall a checkpoint mismatch or our input assembly?

Variants: the tap order (tap0/tap1 swapped), the gate-bias rows, and the measure that separates
"predicts the wrong experts" from "predicts the right ones but not the cold ones".
"""
import csv, struct, sys, collections, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent / 'oracle'))
import numpy as np
from i2o2_numpy import Oracle

TAPS, ROUTES, BIAS = sys.argv[1], sys.argv[2], sys.argv[3]
TAU = 0.22
LAYERS = [18,19,20,21,22,23]
NL, NE = 6, 128

raw = pathlib.Path(TAPS).read_bytes()
magic, width, ntaps, _ = struct.unpack_from('<4i', raw, 0)
off = 16; row = 8 + 2*width*4
taps = []
while off + row <= len(raw):
    pos, = struct.unpack_from('<q', raw, off)
    v = np.frombuffer(raw, dtype='<f4', count=2*width, offset=off+8)
    taps.append((pos, v[:width].copy(), v[width:].copy())); off += row

per_token = collections.defaultdict(lambda: collections.defaultdict(dict))
with open(ROUTES) as f:
    for r in csv.DictReader(f):
        per_token[int(r['pos'])][int(r['layer'])][int(r['rank'])] = r

bias12 = np.fromfile(BIAS, dtype='<f4').reshape(12, NE)
oracle = Oracle.load(str(pathlib.Path(__file__).parent / 'oracle' / 'best_coda_tap01_i8.bin'))
fp16 = lambda x: np.float16(x).astype(np.float32)

def ids_of(pos):
    out = {}
    for li, layer in enumerate(LAYERS):
        rows = per_token.get(pos, {}).get(layer, {})
        out[li] = [int(rows[k]['expert']) for k in sorted(rows)][:8]
    return out

def run(name, swap=False, bias_rows=slice(6,12), use_bias=True, tau=TAU, report_used=False):
    oracle.set_gate_bias(np.ascontiguousarray(bias12[bias_rows]).reshape(-1) if use_bias else np.zeros(NL*NE, np.float32))
    last = np.zeros(NL*NE, np.float32); ema = np.zeros(NL*NE, np.float32)
    prev1 = prev2 = None
    hit = truth = cand = used_hit = used_tot = 0
    for pos, t0, t1 in taps:
        if pos not in per_token: continue
        cur = ids_of(pos)
        if prev2 is not None:
            arr = np.full((NL,8), -1, np.int32)
            for li, ids in prev2.items():
                for k, e in enumerate(ids[:8]): arr[li,k] = e
            last, ema = oracle.update_hist_from_ids(arr, last, ema)
        if prev1 is not None:
            arr1 = np.full((NL,8), -1, np.int32)
            for li, ids in prev1.items():
                for k, e in enumerate(ids[:8]): arr1[li,k] = e
            cur_pre = oracle._onehot(arr1, NL).astype(np.float32)
        else:
            cur_pre = np.zeros(NL*NE, np.float32)
        a, b = (t1, t0) if swap else (t0, t1)
        x = np.concatenate([fp16(a), fp16(b), last, ema, cur_pre]).astype(np.float32)
        z = oracle.forward(x)
        pred = {(li, e) for li in range(NL) for e in range(NE) if z[li,e] >= tau}
        cold = set(); used = set()
        for li, layer in enumerate(LAYERS):
            for k, r in per_token[pos].get(layer, {}).items():
                if r['contributes'] != '1': continue
                used.add((li, int(r['expert'])))
                if r['device'] == 'cpu': cold.add((li, int(r['expert'])))
        hit += len(pred & cold); truth += len(cold); cand += len(pred)
        used_hit += len(pred & used); used_tot += len(used)
        prev2 = prev1; prev1 = cur
    print(f'{name:44s} recall(misses) {100.0*hit/max(1,truth):5.1f}%   recall(all used) {100.0*used_hit/max(1,used_tot):5.1f}%   cand/token {cand/max(1,len(taps)):5.1f}')

run('base (tap0=visit6, tap1=visit18, bias rows 6..11)')
run('tap0/tap1 swapped', swap=True)
run('bias rows 0..5', bias_rows=slice(0,6))
run('no gate bias', use_bias=False)
run('tau=0.10', tau=0.10)
run('tau=0.05', tau=0.05)
run('tau=0.50', tau=0.50)

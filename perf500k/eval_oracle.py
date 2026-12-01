#!/usr/bin/env python3
"""eval_oracle.py - how much of the decode's CPU misses would Betelgeuse's I2O2 oracle have predicted?

Inputs (all produced by the PolyStrata run):
  taps  : the oracle's hidden-state taps, one row a token (STRATA_ORACLE_TAP)
  routes: the routing trace (STRATA_ROUTE_TRACE): every (token, layer, rank) with its expert, its device and
          whether it counted
  bias  : the 12x128 router bias (the oracle's gate bias): engine layers 0..5 then 18..23
"""
import csv, struct, sys, collections, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent / 'oracle'))
import numpy as np
from i2o2_numpy import Oracle

TAPS, ROUTES, BIAS = sys.argv[1], sys.argv[2], sys.argv[3]
TAU = 0.22
ORACLE_LAYERS = [18, 19, 20, 21, 22, 23]      # the engine layers the coda head predicts
NL, NE = 6, 128

# ---- the taps --------------------------------------------------------------------------
raw = pathlib.Path(TAPS).read_bytes()
magic, width, ntaps, _ = struct.unpack_from('<4i', raw, 0)
assert magic == 0x314C524F, hex(magic)
off = 16
row = 8 + 2*width*4
taps = []
while off + row <= len(raw):
    pos, = struct.unpack_from('<q', raw, off)
    vec = np.frombuffer(raw, dtype='<f4', count=2*width, offset=off+8)
    taps.append((pos, vec[:width].copy(), vec[width:].copy()))
    off += row
print(f'taps: {len(taps)} rows, width {width}')

# ---- the routes ------------------------------------------------------------------------
per_token = collections.defaultdict(lambda: collections.defaultdict(dict))   # pos -> layer -> rank -> row
pos_order = []
with open(ROUTES) as f:
    for r in csv.DictReader(f):
        p, l, k = int(r['pos']), int(r['layer']), int(r['rank'])
        per_token[p][l][k] = r
        if p not in pos_order: pos_order.append(p)
print(f'routes: {len(pos_order)} tokens, {len(per_token)} positions')

bias12 = np.fromfile(BIAS, dtype='<f4').reshape(12, NE)
# the coda head's gate bias: rows 6..11 of the 12, the engine's layers 18..23
coda_bias = np.ascontiguousarray(bias12[6:12]).reshape(-1)

# ---- the oracle -----------------------------------------------------------------------
coda = Oracle.load(str(pathlib.Path(__file__).parent / 'oracle' / 'best_coda_tap01_i8.bin'))
coda.set_gate_bias(coda_bias)

def fp16(x):    # the card's half, as the oracle's host path takes it
    return np.float16(x).astype(np.float32)

# the ids of the six layers a token used, in route order
def ids_of(pos):
    out = {}
    for li, layer in enumerate(ORACLE_LAYERS):
        rows = per_token.get(pos, {}).get(layer, {})
        ids = [int(rows[k]['expert']) for k in sorted(rows)]
        out[li] = ids[:8]
    return out

# the oracle's history: last = the ids of two steps back, ema over them, cur_pre = one step back
hist_last = np.zeros(NL*NE, dtype=np.float32)
ema = np.zeros(NL*NE, dtype=np.float32)
prev1 = None    # the ids of one step back
prev2 = None    # the ids of two steps back

n_tok = 0
hit_sum = 0; truth_sum = 0; cand_sum = 0
hit8_sum = 0
per_layer_hits = collections.Counter(); per_layer_truth = collections.Counter()
recalls = []
for pos, tap0, tap1 in taps:
    if pos not in per_token:      # the prompt's last token, or a row we have no routes for
        continue
    cur = ids_of(pos)
    # the C++ updates the history from the ids two steps back
    if prev2 is not None:
        # the C++'s update_hist_from_ids: last = the one-hot of those ids, ema decays and grows
        arr = np.full((NL, 8), -1, dtype=np.int32)
        for li, ids in prev2.items():
            for k, e in enumerate(ids[:8]): arr[li, k] = e
        hist_last, ema = coda.update_hist_from_ids(arr, hist_last, ema)
    if prev1 is not None:
        arr1 = np.full((NL, 8), -1, dtype=np.int32)
        for li, ids in prev1.items():
            for k, e in enumerate(ids[:8]): arr1[li, k] = e
        cur_pre = coda._onehot(arr1, NL).astype(np.float32)
    else:
        cur_pre = np.zeros(NL*NE, dtype=np.float32)
    x = np.concatenate([fp16(tap0), fp16(tap1), hist_last, ema, cur_pre]).astype(np.float32)
    z = coda.forward(x)                       # (nl, 128)
    # the candidates: the layers' nonresident experts over the threshold
    truth = set()
    for li, layer in enumerate(ORACLE_LAYERS):
        for k, r in per_token[pos].get(layer, {}).items():
            if r['device'] == 'cpu' and r['contributes'] == '1':
                truth.add((li, int(r['expert'])))
    pred = set()
    for li in range(NL):
        for e in range(NE):
            if z[li, e] >= TAU: pred.add((li, e))
    hit = len(pred & truth)
    hit_sum += hit; truth_sum += len(truth); cand_sum += len(pred)
    recalls.append(hit / len(truth) if truth else None)
    for li in range(NL):
        for e in range(NE):
            if (li, e) in truth:
                per_layer_truth[li] += 1
                if (li, e) in pred: per_layer_hits[li] += 1
    n_tok += 1
    prev2 = prev1; prev1 = cur

print(f'\ntokens evaluated: {n_tok}')
print(f'truth (cold contributing picks in layers 18..23): {truth_sum}  ({truth_sum/max(1,n_tok):.1f} a token)')
print(f'candidates over tau={TAU}: {cand_sum}  ({cand_sum/max(1,n_tok):.1f} a token)')
if truth_sum:
    print(f'RECALL (of the misses, the fraction the oracle predicted): {100.0*hit_sum/truth_sum:.1f}%')
    rs = [r for r in recalls if r is not None]
    if rs: print(f'  per-token recall: mean {100.0*sum(rs)/len(rs):.1f}%  median {100.0*sorted(rs)[len(rs)//2]:.1f}%')
print('per-layer recall (engine layer):')
for li, layer in enumerate(ORACLE_LAYERS):
    t = per_layer_truth[li]
    print(f'  layer {layer}: {100.0*per_layer_hits[li]/t:5.1f}%  ({per_layer_hits[li]}/{t} misses)' if t else f'  layer {layer}: no misses')

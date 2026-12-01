import sys, pathlib, struct
sys.path.insert(0, r'D:\perf500k\tools')
from gguf_reader import GGUFFile
p = pathlib.Path(r'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf')
g = GGUFFile(p)
DATA_START = 11977632
layers = [0,1,2,3,4,5,18,19,20,21,22,23]   # the oracle's 12 rows: engine layers 0..5 then 18..23
out = []
for il in layers:
    t = next(t for t in g.tensors if t.name == f'blk.{il}.exp_probs_b.bias')
    n = 1
    for d in t.shape: n *= d
    assert n == 128, (il, t.shape)
    with open(p, 'rb') as f:
        f.seek(DATA_START + t.offset)
        raw = f.read(128*4)
    vals = struct.unpack('<128f', raw)
    out.append(vals)
    print(f'layer {il}: min={min(vals):.4f} max={max(vals):.4f} first={vals[0]:.4f}')
with open(r'D:\perf500k\runs\router-bias-12x128.bin', 'wb') as f:
    for row in out: f.write(struct.pack('<128f', *row))
print('wrote D:\\perf500k\\runs\\router-bias-12x128.bin')

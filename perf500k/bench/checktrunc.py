import sys, pathlib
sys.path.insert(0, r'D:\perf500k\tools')
from gguf_reader import GGUFFile
for tag, path in (('v2.1', r'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf'),
                  ('v3',   r'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf')):
    p = pathlib.Path(path)
    g = GGUFFile(p)
    end = 0; worst = None
    for t in g.tensors:
        b = t.expected_bytes()
        if b is None: continue
        e = t.offset + b
        if e > end: end, worst = e, t.name
    size = p.stat().st_size
    print(f'{tag}: file={size:,} data_start={g._data_start:,} expected_end={g._data_start+end:,} '
          f'short_by={(g._data_start+end)-size:,} last_tensor={worst}')

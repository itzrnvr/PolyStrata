import sys, json, pathlib
sys.path.insert(0, r'D:\perf500k\tools')
from gguf_reader import GGUFFile
out = {}
for tag, path in (('v2.1', r'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf'),
                  ('v3',   r'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf')):
    g = GGUFFile(pathlib.Path(path))
    md = g.metadata
    keys = {}
    for k, v in md.items():
        if isinstance(v, (list, tuple)) and len(v) > 8:
            keys[k] = f'<list len={len(v)}>'
        elif isinstance(v, bytes):
            keys[k] = f'<bytes {len(v)}>'
        else:
            keys[k] = v
    names = sorted(t.name for t in g.tensors) if hasattr(g, 'tensors') else []
    out[tag] = {'meta': keys, 'n_tensors': len(names), 'names': names}
pathlib.Path(r'D:\perf500k\runs\gguf-dump.json').write_text(json.dumps(out, indent=1, default=str), encoding='utf-8')
for tag in out:
    d = out[tag]
    print(f'--- {tag}: {d["n_tensors"]} tensors, {len(d["meta"])} metadata keys')

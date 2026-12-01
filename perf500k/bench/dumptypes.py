import sys, json, pathlib
sys.path.insert(0, r'D:\perf500k\tools')
from gguf_reader import GGUFFile
out = {}
for tag, path in (('v2.1', r'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf'),
                  ('v3',   r'D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf')):
    g = GGUFFile(pathlib.Path(path))
    out[tag] = {t.name: [t.type_id, t.type_name, t.shape, t.offset] for t in g.tensors}
pathlib.Path(r'D:\perf500k\runs\gguf-types.json').write_text(json.dumps(out, indent=1, default=str), encoding='utf-8')
print('dumped')

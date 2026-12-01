"""v3s_bias.py - the router bias of the twelve outer layers (0..5, then 18..23) as float32, for the routing oracle's test.
Usage: python v3s_bias.py <model.gguf> <out.f32>"""
import pathlib
import struct
import sys
sys.path.insert(0, r'D:\perf500k\tools')
from gguf_reader import GGUFFile
g = GGUFFile(pathlib.Path(sys.argv[1]))
by = {t.name: t for t in g.tensors}
out = bytearray()
for il in list(range(0, 6)) + list(range(18, 24)):
    t = by[f'blk.{il}.exp_probs_b.bias']
    assert t.type_name == 'F32' and list(t.shape) == [128], (t.name, t.type_name, t.shape)
    with open(sys.argv[1], 'rb') as fh:
        fh.seek(g.data_start + t.offset)
        out += fh.read(512)
pathlib.Path(sys.argv[2]).write_bytes(bytes(out))
print('bias file:', sys.argv[2], len(out), 'bytes =', len(out) // 512, 'layers; first values:', [round(x, 4) for x in struct.unpack('<6f', out[:24])])

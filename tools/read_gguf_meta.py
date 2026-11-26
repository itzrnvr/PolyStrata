import struct, os
path = r"D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ2_M.gguf"
f = open(path, "rb")
magic = f.read(4); ver = struct.unpack("<I", f.read(4))[0]
ntensor = struct.unpack("<Q", f.read(8))[0]; nkv = struct.unpack("<Q", f.read(8))[0]
def rd_str():
    n = struct.unpack("<Q", f.read(8))[0]; return f.read(n).decode("utf-8", "replace")
def rd_val(t):
    if t == 0: return struct.unpack("<B", f.read(1))[0]
    if t == 1: return struct.unpack("<b", f.read(1))[0]
    if t == 2: return struct.unpack("<H", f.read(2))[0]
    if t == 3: return struct.unpack("<h", f.read(2))[0]
    if t == 4: return struct.unpack("<I", f.read(4))[0]
    if t == 5: return struct.unpack("<i", f.read(4))[0]
    if t == 6: return struct.unpack("<f", f.read(4))[0]
    if t == 7: return struct.unpack("<B", f.read(1))[0] != 0
    if t == 8: return rd_str()
    if t == 9:
        at = struct.unpack("<I", f.read(4))[0]; n = struct.unpack("<Q", f.read(8))[0]
        return [rd_val(at) for _ in range(n)]
    if t == 10: return struct.unpack("<Q", f.read(8))[0]
    if t == 11: return struct.unpack("<q", f.read(8))[0]
    if t == 12: return struct.unpack("<d", f.read(8))[0]
    raise Exception("type %d" % t)
want = {"block_count", "attention.head_count", "attention.head_count_kv", "attention.key_length",
        "attention.sliding_window", "attention.sliding_window_pattern", "expert_count", "expert_used_count",
        "embedding_length", "feed_forward_length", "vocab_size"}
meta = {}
for _ in range(nkv):
    k = rd_str(); t = struct.unpack("<I", f.read(4))[0]; v = rd_val(t)
    base = k.split(".")[-1]
    if k in want or base in want or "sliding_window_pattern" in k:
        meta[k] = v
for k, v in meta.items():
    if isinstance(v, list) and len(v) > 60:
        print(k, "= list len", len(v), "sum", sum(v), "first12", v[:12])
    else:
        print(k, "=", v)
print("--- all attention/head/window keys ---")
f.seek(0); f.read(4); struct.unpack("<I", f.read(4)); struct.unpack("<Q", f.read(8)); struct.unpack("<Q", f.read(8))
for _ in range(nkv):
    k = rd_str(); t = struct.unpack("<I", f.read(4))[0]; v = rd_val(t)
    if any(s in k for s in ("head", "window", "key_length", "attention.", "rope", "block_count")):
        if isinstance(v, list) and len(v) > 30:
            print(k, "= list len", len(v))
        else:
            print(k, "=", v)
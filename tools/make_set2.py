import json, os
from tokenizers import Tokenizer, models, pre_tokenizers
BASE = r"D:\PolyStrata\terminal"
REPO = r"D:\PolyStrata-zha"
PACK = r"D:\PolyStrata-data\packs\inkling-inkling-2-mini-unbound-v2.1-iq2_m"
tdir = os.path.join(PACK, "tokenizer")
vocab = json.load(open(os.path.join(tdir, "vocab.json"), encoding="utf-8"))
merges = [m for m in open(os.path.join(tdir, "merges.txt"), encoding="utf-8").read().splitlines() if m and not m.startswith("#")]
tok = Tokenizer(models.BPE(vocab=vocab, merges=[tuple(m.split()) for m in merges]))
tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
text = open(os.path.join(REPO, "docs", "BACKENDS.md"), encoding="utf-8").read()
ids = tok.encode(text).ids
print("BACKENDS.md tokens:", len(ids))
P, C, N = 4096, 128, 8
need = N * (P + C)
if len(ids) < need:
    raise SystemExit("not enough tokens: have %d need %d" % (len(ids), need))
items = []
for i in range(N):
    seg = ids[i * (P + C):(i + 1) * (P + C)]
    items.append({"id": "b%d" % i, "kind": "text", "prompt": seg[:P], "cont": seg[P:]})
with open(os.path.join(BASE, "fixed_set2.json"), "w", encoding="utf-8") as f:
    json.dump({"items": items}, f)
with open(os.path.join(BASE, "score_set2.tsv"), "w", encoding="utf-8") as f:
    for it in items:
        f.write(it["id"] + "\t" + ",".join(map(str, it["prompt"])) + "\t" + ",".join(map(str, it["cont"])) + "\n")
print("wrote fixed_set2.json + score_set2.tsv:", N, "items, P", P, "C", C, "scored", N * C)
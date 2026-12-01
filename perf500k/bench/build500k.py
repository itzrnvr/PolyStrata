import json, sys
from pathlib import Path
from tokenizers import Tokenizer, models, pre_tokenizers

PACK = Path(r"D:\PolyStrata-data\packs\inkling-inkling-2-mini-unbound-v2.1-iq2_m\tokenizer")
BENCH = Path(r"D:\PolyStrata-deploy\bench")
OUT = Path(r"D:\perf500k\smoke\ids500k.txt")
TARGET = 500000

vocab = json.loads((PACK / "vocab.json").read_text(encoding="utf-8"))
merges = [m for m in (PACK / "merges.txt").read_text(encoding="utf-8").splitlines() if m and not m.startswith("#")]
tok = Tokenizer(models.BPE(vocab=vocab, merges=[tuple(m.split()) for m in merges]))
tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)

text = (BENCH / "prose1m.txt").read_text(encoding="utf-8")
enc = tok.encode(text)
print("source tokens", len(enc.ids))
end = enc.offsets[TARGET - 1][1]
cut = text[:end]
k = cut.rfind("\n\n")
if k > 0 and len(cut) - k < 5000:
    cut = cut[:k]
ids = tok.encode(cut).ids
print("cut tokens", len(ids))
if len(ids) > TARGET:
    enc2 = tok.encode(cut)
    ids = enc2.ids[:TARGET]
elif len(ids) < TARGET:
    print("short by", TARGET - len(ids))
OUT.write_text(",".join(str(i) for i in ids), encoding="ascii")
print("wrote", OUT, "ids", len(ids))

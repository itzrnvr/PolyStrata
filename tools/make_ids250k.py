import json, os
from tokenizers import Tokenizer, models, pre_tokenizers
BASE = r"D:\PolyStrata\terminal"
PACK = r"D:\PolyStrata-data\packs\inkling-inkling-2-mini-unbound-v2.1-iq2_m"
tdir = os.path.join(PACK, "tokenizer")
vocab = json.load(open(os.path.join(tdir, "vocab.json"), encoding="utf-8"))
merges = [m for m in open(os.path.join(tdir, "merges.txt"), encoding="utf-8").read().splitlines() if m and not m.startswith("#")]
tok = Tokenizer(models.BPE(vocab=vocab, merges=[tuple(m.split()) for m in merges]))
tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
text = ("The quick brown fox jumps over the lazy dog. " * 20800) + " Summarize the repeated sentence in one line."
ids = tok.encode(text).ids
open(os.path.join(BASE, "ids250k.txt"), "w").write(",".join(map(str, ids)))
print("ids250k tokens:", len(ids))
"""v3s_decode.py - token ids to text, with the tokenizer of the deploy's pack (as build500k.py loads it). Read-only.

Usage: python v3s_decode.py <chars> <ids file> [<ids file> ...]   (a file: ids separated by commas or spaces)
"""
import json
import pathlib
import sys
from tokenizers import Tokenizer, models, pre_tokenizers

PACK = pathlib.Path(r"D:\PolyStrata-data\packs\inkling-inkling-2-mini-unbound-v2.1-iq2_m\tokenizer")
vocab = json.loads((PACK / "vocab.json").read_text(encoding="utf-8"))
merges = [m for m in (PACK / "merges.txt").read_text(encoding="utf-8").splitlines() if m and not m.startswith("#")]
tok = Tokenizer(models.BPE(vocab=vocab, merges=[tuple(m.split()) for m in merges]))
tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)

chars = int(sys.argv[1])
for f in sys.argv[2:]:
    ids = [int(x) for x in pathlib.Path(f).read_text(encoding="ascii", errors="replace").replace(",", " ").split()]
    text = tok.decode(ids[:200000])
    out = pathlib.Path(f).with_name(pathlib.Path(f).name + ".decoded.txt")   # never the input's own name
    out.write_text(text, encoding="utf-8")      # the whole text as a file: a console may drop characters
    print(f"{pathlib.Path(f).name}: {len(ids)} ids, {len(set(ids))} distinct, {len(text)} characters -> {out.name}")

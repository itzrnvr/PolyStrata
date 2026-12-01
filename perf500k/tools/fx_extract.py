import sys, json, pathlib, hashlib, datetime
sys.path.insert(0, r"D:\perf500k\tools")
import gguf_reader, strata_tokenizer as ST

RANGE = pathlib.Path(r"D:\perf500k\tools\iq3m-meta-range.bin")
OUT   = pathlib.Path(r"D:\perf500k\tools\tok-iq3m")
DEPLOY= pathlib.Path(r"D:\PolyStrata-data\packs\inkling-inkling-2-mini-unbound-v2.1-iq2_m\tokenizer")
FIX   = pathlib.Path(r"D:\perf500k\fixtures"); FIX.mkdir(parents=True, exist_ok=True)

def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()

g = gguf_reader.GGUFFile(RANGE)
md = g.metadata
tok_keys = {k:(len(v) if isinstance(v,list) else v) for k,v in md.items() if k.startswith('tokenizer.ggml')}
print("GGUF version", g.version, "tensors", len(g.tensors), "kv", len(md))
print("tokenizer KVs:", json.dumps(tok_keys, ensure_ascii=False))
print("general.architecture:", md.get("general.architecture"), "general.name:", md.get("general.name"))
print("data_start:", g.data_start, "range_size:", RANGE.stat().st_size)

cfg = ST.extract(RANGE, OUT)
print("extract cfg:", json.dumps(cfg, ensure_ascii=False))

pin = ST.Tokenizer.from_dir(OUT/"tokenizer")
dep = ST.Tokenizer.from_dir(DEPLOY)

def merges_list(d):
    mj = d/"merges.json"
    if mj.exists(): return json.loads(mj.read_text(encoding="utf-8"))
    txt = (d/"merges.txt").read_text(encoding="utf-8")
    parts = txt.split("\n")
    if parts and parts[-1]=="": parts=parts[:-1]
    return parts

pm = merges_list(OUT/"tokenizer"); dm = merges_list(DEPLOY)
pt = json.loads((OUT/"tokenizer"/"token_type.json").read_text())
dt = json.loads((DEPLOY/"token_type.json").read_text())
pcfg = json.loads((OUT/"tokenizer"/"tokenizer.json").read_text(encoding="utf-8"))
dcfg = json.loads((DEPLOY/"tokenizer.json").read_text(encoding="utf-8"))

def first_diff(a,b):
    n=min(len(a),len(b))
    for i in range(n):
        if a[i]!=b[i]: return i
    return n if len(a)!=len(b) else None

cmp = {
 "tokens_count_pinned": len(pin.tokens), "tokens_count_deployed": len(dep.tokens),
 "tokens_identical": pin.tokens==dep.tokens, "tokens_first_diff": first_diff(pin.tokens,dep.tokens),
 "merges_count_pinned": len(pm), "merges_count_deployed": len(dm),
 "merges_identical": pm==dm, "merges_first_diff": first_diff(pm,dm),
 "token_type_count_pinned": len(pt), "token_type_count_deployed": len(dt),
 "token_type_identical": pt==dt, "token_type_first_diff": first_diff(pt,dt),
 "pre_pinned": pin.pre, "pre_deployed": dep.pre, "pre_identical": pin.pre==dep.pre,
 "special_ids_pinned": pin.special_ids, "special_ids_deployed": dep.special_ids,
 "special_ids_identical": pin.special_ids==dep.special_ids,
 "ignore_merges_pinned": pin.ignore_merges, "ignore_merges_deployed": dep.ignore_merges,
}
cmp["ALL_IDENTICAL"] = all([cmp["tokens_identical"],cmp["merges_identical"],cmp["token_type_identical"],cmp["pre_identical"],cmp["special_ids_identical"]])
print("CROSSCHECK:", json.dumps(cmp, ensure_ascii=False))

# round-trip on a boundary corpus with the PINNED tokenizer
corpus = ["", "Hello, world!", "  leading and trailing  ", "a\n\n\nb",
          "def f(x):\n\treturn x  # comment\n", "\u4f60\u597d\uff0c\u4e16\u754c", "\u0645\u0631\u062d\u0628\u0627",
          "\U0001f600\U0001f680", "e\u0301\u0301 combining", "\x00\x01\x7f control",
          "\u00a0non-breaking\u00a0space", "1234567890", "MixedCASE_and-dashes", "\r\n\r\n", "x"*5000]
bad=0
for s in corpus:
    if pin.decode(pin.encode(s))!=s: bad+=1; print("RT FAIL", repr(s[:40]))
print("roundtrip pinned: %d strings %d failed"%(len(corpus),bad))

prov = {
 "pinned_gguf_file": "Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf",
 "pinned_gguf_url": "https://huggingface.co/nokeepai/Inkling-2-Mini-Unbound-GGUF/resolve/v2.1/Inkling-2-Mini-Unbound-v2.1-IQ3_M.gguf",
 "pinned_gguf_expected_sha256": "2b342fe2419378758fe19d4e8ac39792eb8a9778090588766567d9d8f4d8727b",
 "pinned_gguf_expected_size": 13258938528,
 "hf_x_linked_etag": "2b342fe2419378758fe19d4e8ac39792eb8a9778090588766567d9d8f4d8727b",
 "hf_x_repo_commit": "5b1798d9c685c1548dd51254ee0b3ad5b6167b34",
 "metadata_range_bytes": "0-67108863", "metadata_range_size": RANGE.stat().st_size,
 "metadata_range_sha256": sha(RANGE),
 "gguf_version": g.version, "tensor_count": len(g.tensors), "kv_count": len(md),
 "metadata_data_start": g.data_start,
 "tokenizer_kv_summary": tok_keys,
 "extract_cfg": cfg,
 "tokenizer_tool_git_blob": "5a332958ad5683c5e00187a44ccb12557e0083af",
 "gguf_reader_git_blob": "04636a28b6caa3543a98245a66261d378eb54103",
 "deployed_revision": "37e10d8860e0c159c73e71cb6355f4d60e96b5c4",
 "deployed_pack_tokenizer_dir": str(DEPLOY),
 "crosscheck_iq2m_pack": cmp,
 "roundtrip_pinned_failures": bad,
 "extracted_tokenizer_dir": str(OUT/"tokenizer"),
 "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
}
(FIX/"tok-provenance.json").write_text(json.dumps(prov, ensure_ascii=False, indent=1), encoding="utf-8")
print("WROTE", FIX/"tok-provenance.json")

import os, re, math, statistics
base = r"D:\PolyStrata\terminal"

def nll_mean(path):
    per = {}
    for ln in open(path, encoding="utf-8"):
        f = ln.rstrip("\n").split("\t")
        if len(f) >= 4:
            per.setdefault(f[0], []).append(float(f[3]))
    nll = {k: -sum(v) / len(v) for k, v in per.items()}
    cnt = {k: len(v) for k, v in per.items()}
    return sum(nll[k] * cnt[k] for k in nll) / sum(cnt.values())

def spd(path):
    txt = open(path, encoding="utf-8", errors="replace").read()
    d = re.search(r"generated (\d+) tokens ([\d.]+) tok/s", txt)
    v = re.search(r"experts from VRAM ([\d.]+)%", txt)
    ram = re.search(r"(stay in the mapped files|\d+ MiB of RAM for the experts)", txt)
    return float(d.group(2)), float(v.group(1)), (ram.group(1) if ram else "?")

rows = {}
for s in (0, 4, 5, 6, 7):
    ds, vs, rams = [], [], []
    for r in (1, 2):
        d, v, rm = spd(os.path.join(base, "rec-c-s%d-spd%d.log" % (s, r)))
        ds.append(d); vs.append(v); rams.append(rm)
    ns = [nll_mean(os.path.join(base, "rec-c-s%d-nll%d.tsv" % (s, r))) for r in (1, 2)]
    rows[s] = {"dec": statistics.median(ds), "vram": statistics.median(vs), "nll": statistics.mean(ns),
               "ram": rams[0], "nll_spread": abs(ns[0] - ns[1])}
d0, n0 = rows[0]["dec"], rows[0]["nll"]
print("skip | decode med | dSpeed% | VRAM% | NLL | ppl | dNLL% | RAM-match | nll-run-spread")
for s in (0, 4, 5, 6, 7):
    r = rows[s]
    print("%4d | %10.2f | %+6.1f | %5.1f | %.6f | %.4f | %+6.3f | %s | %.2e" % (
        s, r["dec"], 100 * (r["dec"] - d0) / d0, r["vram"], r["nll"], math.exp(r["nll"]),
        100 * (r["nll"] - n0) / n0, r["ram"][:24], r["nll_spread"]))
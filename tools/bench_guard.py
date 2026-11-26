import json, os, subprocess, re, math, statistics, threading, hashlib

BASE = r"D:\PolyStrata\terminal"
BENCH_PROFILE = os.path.join(BASE, "bench-profile.txt")
PIDFILE = os.path.join(BASE, "own_engine.pid")
CFG = json.load(open(os.path.join(BASE, "fixed_cfg.json"), encoding="utf-8"))
EXE = CFG["exe"]
LOCK = "D:/PolyStrata/gpu/gpu-lock.ps1"


def renew():
    subprocess.run(["powershell", "-NoProfile", "-File", LOCK, "-Action", "renew", "-Owner", "main",
                    "-Minutes", "25", "-Port", "8091"], capture_output=True, text=True)


def env_for(tag):
    env = dict(os.environ)
    for k in list(env):
        if k.startswith("STRATA_"):
            env.pop(k)
    env["STRATA_PROFILE_SAVE"] = os.path.join(BASE, tag + "-profile-save.txt")
    env["STRATA_FREEZE_EXPERTS"] = "1"
    env["STRATA_GPU_ARENA"] = "3600"
    if CFG.get("lib_dirs"):
        env["PATH"] = ";".join(CFG["lib_dirs"] + [env.get("PATH", "")])
    return env


def args_for(tail_skip, out):
    src = CFG["args"]; res = []; i = 0
    while i < len(src):
        a = src[i]
        if a == "--expert-profile":
            res += ["--expert-profile", BENCH_PROFILE]; i += 2
        elif a in ("--tail-skip", "--expert-swaps"):
            i += 2
        else:
            res.append(a); i += 1
    res += ["--tail-skip", str(tail_skip), "--expert-swaps", "0", "--lookup", "0", "--prompt-cache", "0",
            "--score-set", os.path.join(BASE, "score_set2.tsv"), "--score-out", out]
    return res


def ram_line(txt):
    for pat in [r"\d+ MiB of RAM for the experts[^\n]*", r"[\d.]+ GiB of RAM free for[^\n]*",
                r"the experts outside VRAM stay in the mapped files[^\n]*"]:
        m = re.search(pat, txt)
        if m:
            return m.group(0).strip()[:70]
    return "?"


def run(args, env, log, timeout=600):
    mt0 = os.path.getmtime(BENCH_PROFILE)
    lf = open(log, "wb")
    p = subprocess.Popen([EXE] + args, env=env, cwd=CFG.get("cwd"), stdout=subprocess.PIPE, stderr=lf)
    open(PIDFILE, "w").write(str(p.pid))
    try:
        p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill(); p.communicate(); lf.close()
        raise SystemExit("FATAL: timed out, killed pid %d (%s)" % (p.pid, log))
    lf.close()
    try:
        os.remove(PIDFILE)
    except OSError:
        pass
    if os.path.getmtime(BENCH_PROFILE) != mt0:
        raise SystemExit("FATAL: bench-profile.txt mtime changed")
    txt = open(log, encoding="utf-8", errors="replace").read()
    m = re.search(r"cache set (\d+) experts fnv ([0-9a-f]+)", txt)
    return p.returncode, txt, (int(m.group(1)) if m else -1), (m.group(2) if m else "?"), ram_line(txt)


def nll_mean(path):
    per = {}
    for ln in open(path, encoding="utf-8"):
        f = ln.rstrip("\n").split("\t")
        if len(f) >= 4:
            per.setdefault(f[0], []).append(float(f[3]))
    nll = {k: -sum(v) / len(v) for k, v in per.items()}
    cnt = {k: len(v) for k, v in per.items()}
    return sum(nll[k] * cnt[k] for k in nll) / sum(cnt.values()), sum(cnt.values())


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]


print("exe:", EXE, "second set: score_set2.tsv (BACKENDS.md), arena 3600, frozen", flush=True)
res = {}
for skip in (0, 4, 6, 7):
    nruns = 2 if skip == 6 else 1
    vals, shas, meta = [], [], None
    for r in range(1, nruns + 1):
        tag = "g2-s%d-r%d" % (skip, r)
        out = os.path.join(BASE, "rec-%s.tsv" % tag)
        rc, txt, ex, hv, ram = run(args_for(skip, out), env_for(tag), out + ".log")
        w, scored = nll_mean(out)
        vals.append(w); shas.append(sha(out)); meta = (ex, hv, ram)
        print("  [skip %d r%d] rc=%d NLL=%.6f ppl=%.4f scored=%d experts=%d fnv=%s sha=%s | %s" % (
            skip, r, rc, w, math.exp(w), scored, ex, hv, shas[-1], ram), flush=True)
    res[skip] = {"nll": statistics.mean(vals), "vals": vals, "shas": shas, "experts": meta[0],
                 "fnv": meta[1], "ram": meta[2]}
    renew()
n0 = res[0]["nll"]
print("\n=== SECOND SET (BACKENDS.md) curve, delta vs skip 0 ===", flush=True)
print("skip | NLL | ppl | dNLL% | experts | fnv | RAM", flush=True)
for skip in (0, 4, 6, 7):
    r = res[skip]
    print("%4d | %.6f | %.4f | %+6.3f | %d | %s | %s" % (
        skip, r["nll"], math.exp(r["nll"]), 100 * (r["nll"] - n0) / n0, r["experts"], r["fnv"], r["ram"][:30]), flush=True)
d6 = 100 * (res[6]["nll"] - n0) / n0
d7 = 100 * (res[7]["nll"] - n0) / n0
pair6 = res[6]["shas"][0] == res[6]["shas"][1]
ram_same = len(set(res[s]["ram"] for s in (0, 4, 6, 7))) == 1
print("\n=== DECISION ===", flush=True)
print("skip6 pair byte-identical: %s | RAM line identical across arms: %s" % (pair6, ram_same), flush=True)
print("skip6 dNLL=%+.3f%% (rule: < +0.5%%) | skip7 dNLL=%+.3f%% (rule: must NOT be negative)" % (d6, d7), flush=True)
ok = (d6 < 0.5) and (d7 >= 0.0) and pair6 and ram_same
print("LAND SKIP 6: %s" % ok, flush=True)
if d7 < 0:
    print("WARNING: skip 7 again BELOW skip 0 — metric not tracking the change; ladder needs re-examination", flush=True)
print("DONE", flush=True)
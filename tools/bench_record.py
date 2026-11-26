import json, os, subprocess, re, math, statistics, threading, sys, time

BASE = r"D:\PolyStrata\terminal"
BENCH_PROFILE = os.path.join(BASE, "bench-profile.txt")
PROMPT_FILE = os.path.join(BASE, "prompt31k.txt")   # comma-separated id list; pass as @FILE
PIDFILE = os.path.join(BASE, "own_engine.pid")
CFG = json.load(open(os.path.join(BASE, "fixed_cfg.json"), encoding="utf-8"))
EXE = CFG["exe"]
LOCK = "D:/PolyStrata/gpu/gpu-lock.ps1"


def renew():
    subprocess.run(["powershell", "-NoProfile", "-File", LOCK, "-Action", "renew", "-Owner", "main",
                    "-Minutes", "25", "-Port", "8091"], capture_output=True, text=True)


def env_for(extra, mode, tag):
    env = dict(os.environ)
    for k in list(env):
        if k.startswith("STRATA_"):
            env.pop(k)
    env["STRATA_PROFILE_SAVE"] = os.path.join(BASE, tag + "-profile-save.txt")
    if mode == "nll":                      # pin + freeze only for the reproducible NLL arm
        env["STRATA_FREEZE_EXPERTS"] = "1"
        env["STRATA_GPU_EXPERTS"] = "1200"
    env.update(extra)
    if CFG.get("lib_dirs"):
        env["PATH"] = ";".join(CFG["lib_dirs"] + [env.get("PATH", "")])
    return env


def args_for(tail_skip, extra, mode):
    # speed = NEW PROTOCOL: natural cache, no pin/arena/lookup/freeze; swaps default.
    src = CFG["args"]; out = []; i = 0
    while i < len(src):
        a = src[i]
        if a == "--expert-profile":
            out += ["--expert-profile", BENCH_PROFILE]; i += 2
        elif a in ("--tail-skip", "--expert-swaps"):
            i += 2
        else:
            out.append(a); i += 1
    out += ["--tail-skip", str(tail_skip)]
    if mode == "nll":
        out += ["--expert-swaps", "0", "--lookup", "0", "--prompt-cache", "0"]
    if extra:
        out += extra
    return out


def vram_sampler(stop, peak):
    while not stop.is_set():
        try:
            o = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=10).stdout.strip()
            peak[0] = max(peak[0], int(o))
        except Exception:
            pass
        stop.wait(2)


def ram_line(txt):
    for pat in [r"\d+ MiB of RAM for the experts[^\n]*", r"[\d.]+ GiB of RAM free for[^\n]*",
                r"the experts outside VRAM stay in the mapped files[^\n]*"]:
        m = re.search(pat, txt)
        if m:
            return m.group(0).strip()[:70]
    return "?"


def run(args, env, log, timeout=600):
    mt0 = os.path.getmtime(BENCH_PROFILE)
    stop = threading.Event(); peak = [0]
    th = threading.Thread(target=vram_sampler, args=(stop, peak)); th.start()
    lf = open(log, "wb")
    p = subprocess.Popen([EXE] + args, env=env, cwd=CFG.get("cwd"), stdout=subprocess.PIPE, stderr=lf)
    open(PIDFILE, "w").write(str(p.pid))
    try:
        p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill(); p.communicate(); stop.set(); th.join(); lf.close()
        raise SystemExit("FATAL: run timed out after %ds, killed pid %d (log %s)" % (timeout, p.pid, log))
    stop.set(); th.join(); lf.close()
    try:
        os.remove(PIDFILE)
    except OSError:
        pass
    if os.path.getmtime(BENCH_PROFILE) != mt0:
        raise SystemExit("FATAL: bench-profile.txt mtime changed; the input is moving")
    txt = open(log, encoding="utf-8", errors="replace").read()
    m = re.search(r"cache set (\d+) experts fnv ([0-9a-f]+)", txt)
    return p.returncode, txt, (int(m.group(1)) if m else -1), (m.group(2) if m else "?"), peak[0], ram_line(txt)


def timing(txt):
    d = re.search(r"generated (\d+) tokens ([\d.]+) tok/s", txt)
    v = re.search(r"experts from VRAM ([\d.]+)%", txt)
    return (float(d.group(2)) if d else 0.0), (float(v.group(1)) if v else 0.0)


def parse_nll(tsv):
    per = {}
    for ln in open(tsv, encoding="utf-8"):
        f = ln.rstrip("\n").split("\t")
        if len(f) >= 4:
            per.setdefault(f[0], []).append(float(f[3]))
    nll = {p: -sum(v) / len(v) for p, v in per.items()}
    cnt = {p: len(v) for p, v in per.items()}
    return nll, cnt


def weighted(nll, cnt):
    return sum(nll[p] * cnt[p] for p in nll) / sum(cnt.values())


def tokens_run(tag, extra, tail_skip=4, max_new=256):
    args = args_for(tail_skip, ["--tokens", "@" + PROMPT_FILE, "--max-new", str(max_new)], "speed")
    t0 = time.time()
    rc, txt, ex, hv, vram, ram = run(args, env_for(extra, "speed", tag), os.path.join(BASE, "rec-%s.log" % tag))
    dec, vpct = timing(txt)
    print("  [%s] rc=%d %.0fs decode=%.2f vram%%=%.1f experts=%d fnv=%s peak=%dMiB | %s" % (
        tag, rc, time.time() - t0, dec, vpct, ex, hv, vram, ram), flush=True)
    return {"tag": tag, "rc": rc, "experts": ex, "fnv": hv, "vram": vram, "ram": ram, "decode": dec, "vpct": vpct}


def score_run(tag, extra, tail_skip=0):
    out = os.path.join(BASE, "rec-%s.tsv" % tag)
    args = args_for(tail_skip, ["--score-set", os.path.join(BASE, "score8.tsv"), "--score-out", out], "nll")
    t0 = time.time()
    rc, txt, ex, hv, vram, ram = run(args, env_for(extra, "nll", tag), out + ".log")
    nll, cnt = parse_nll(out)
    w = weighted(nll, cnt)
    print("  [%s] rc=%d %.0fs NLL=%.5f ppl=%.4f experts=%d fnv=%s | %s" % (
        tag, rc, time.time() - t0, w, math.exp(w), ex, hv, ram), flush=True)
    return {"tag": tag, "rc": rc, "experts": ex, "fnv": hv, "nll": w, "ppl": math.exp(w),
            "scored": sum(cnt.values()), "per": nll, "cnt": cnt}


def smoke():
    print("SMOKE: one production arm, must show 'cache set' + generated line", flush=True)
    t = tokens_run("smoke", {}, tail_skip=4, max_new=64)
    if t["experts"] <= 0 or t["decode"] <= 0:
        raise SystemExit("SMOKE FAILED: no cache set / generated line; NOT launching sweep. See rec-smoke.log")
    print("SMOKE OK: decode=%.2f experts=%d fnv=%s" % (t["decode"], t["experts"], t["fnv"]), flush=True)


print("exe:", EXE, flush=True)
smoke()

print("\n=== B: K8V4 equal VRAM, natural cache, new protocol ===", flush=True)
bres = []
for arm, extra in [("q8", {}), ("k4", {"STRATA_KV_K8V4": "1"})]:
    for r in (1, 2):
        bres.append((arm, tokens_run("b-%s%d" % (arm, r), extra)))
renew()
for arm in ("q8", "k4"):
    ts = [t for a, t in bres if a == arm]
    print("  %s median decode=%.2f experts=%s vram%%=%.1f peak=%d" % (
        arm, statistics.median([t["decode"] for t in ts]), [t["experts"] for t in ts],
        statistics.median([t["vpct"] for t in ts]), max(t["vram"] for t in ts)), flush=True)
q8m = statistics.median([t["decode"] for a, t in bres if a == "q8"])
k4m = statistics.median([t["decode"] for a, t in bres if a == "k4"])
print("  K8V4 decode gain = %+.1f%%" % (100 * (k4m - q8m) / q8m), flush=True)

print("\n=== C: tail-skip 0/4/8/12, speed natural + NLL frozen score8, 2 runs each ===", flush=True)
cres = []
for skip in (0, 4, 8, 12):
    for r in (1, 2):
        t = tokens_run("c-s%d-spd%d" % (skip, r), {}, tail_skip=skip)
        s = score_run("c-s%d-nll%d" % (skip, r), {}, tail_skip=skip)
        cres.append((skip, r, s, t))
    renew()
print("  --- C summary (median decode, mean NLL over 2 runs) ---", flush=True)
base_d = statistics.median([t["decode"] for sk, r, s, t in cres if sk == 0])
base_n = statistics.mean([s["nll"] for sk, r, s, t in cres if sk == 0])
for skip in (0, 4, 8, 12):
    tt = [t for sk, r, s, t in cres if sk == skip]
    ss = [s for sk, r, s, t in cres if sk == skip]
    dec = statistics.median([t["decode"] for t in tt])
    nll = statistics.mean([s["nll"] for s in ss])
    print("  skip=%2d decode=%.2f (%+.1f%%) NLL=%.5f ppl=%.4f dNLL=%+.5f (%+.3f%%) experts=%s fnv=%s" % (
        skip, dec, 100 * (dec - base_d) / base_d, nll, math.exp(nll), nll - base_n,
        100 * (nll - base_n) / base_n, [t["experts"] for t in tt], tt[0]["fnv"]), flush=True)
print("\nDONE", flush=True)
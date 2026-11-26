import json, os, subprocess, re, math, statistics, threading, time

BASE = r"D:\PolyStrata\terminal"
BENCH_PROFILE = os.path.join(BASE, "bench-profile.txt")
PROMPT_FILE = os.path.join(BASE, "prompt31k.txt")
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
    if mode == "nll":
        env["STRATA_FREEZE_EXPERTS"] = "1"
        env["STRATA_GPU_EXPERTS"] = "1200"
    env.update(extra)
    if CFG.get("lib_dirs"):
        env["PATH"] = ";".join(CFG["lib_dirs"] + [env.get("PATH", "")])
    return env


def args_for(tail_skip, extra, mode):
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
        raise SystemExit("FATAL: timed out, killed pid %d (%s)" % (p.pid, log))
    stop.set(); th.join(); lf.close()
    try:
        os.remove(PIDFILE)
    except OSError:
        pass
    if os.path.getmtime(BENCH_PROFILE) != mt0:
        raise SystemExit("FATAL: bench-profile.txt mtime changed")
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


def tokens_run(tag, tail_skip):
    args = args_for(tail_skip, ["--tokens", "@" + PROMPT_FILE, "--max-new", "256"], "speed")
    rc, txt, ex, hv, vram, ram = run(args, env_for({}, "speed", tag), os.path.join(BASE, "rec-%s.log" % tag))
    dec, vpct = timing(txt)
    print("  [%s] decode=%.2f vram%%=%.1f experts=%d fnv=%s peak=%d | %s" % (tag, dec, vpct, ex, hv, vram, ram), flush=True)
    return {"decode": dec, "vpct": vpct, "experts": ex, "fnv": hv, "vram": vram, "ram": ram}


def score_run(tag, tail_skip):
    out = os.path.join(BASE, "rec-%s.tsv" % tag)
    args = args_for(tail_skip, ["--score-set", os.path.join(BASE, "score8.tsv"), "--score-out", out], "nll")
    rc, txt, ex, hv, vram, ram = run(args, env_for({}, "nll", tag), out + ".log")
    nll, cnt = parse_nll(out)
    w = weighted(nll, cnt)
    print("  [%s] NLL=%.6f ppl=%.4f experts=%d fnv=%s | %s" % (tag, w, math.exp(w), ex, hv, ram), flush=True)
    return {"nll": w, "ppl": math.exp(w), "experts": ex, "fnv": hv, "ram": ram}


def existing(skip):
    tt = [timing(open(os.path.join(BASE, "rec-c-s%d-spd%d.log" % (skip, r)), encoding="utf-8", errors="replace").read())
          for r in (1, 2)]
    ss = []
    for r in (1, 2):
        nll, cnt = parse_nll(os.path.join(BASE, "rec-c-s%d-nll%d.tsv" % (skip, r)))
        ss.append(weighted(nll, cnt))
    return {"decode": statistics.median([t[0] for t in tt]), "vpct": statistics.median([t[1] for t in tt]),
            "nll": statistics.mean(ss)}


print("=== tail-skip ladder 5/6/7 (natural cache speed, frozen score8 NLL) ===", flush=True)
res = {}
for skip in (0, 4):
    res[skip] = existing(skip)
for skip in (5, 6, 7):
    ts = [tokens_run("c-s%d-spd%d" % (skip, r), skip) for r in (1, 2)]
    ss = [score_run("c-s%d-nll%d" % (skip, r), skip) for r in (1, 2)]
    res[skip] = {"decode": statistics.median([t["decode"] for t in ts]),
                 "vpct": statistics.median([t["vpct"] for t in ts]),
                 "experts": [t["experts"] for t in ts], "fnv": ts[0]["fnv"],
                 "nll": statistics.mean([s["nll"] for s in ss]),
                 "ram": ts[0]["ram"]}
    renew()
d0 = res[0]["decode"]; n0 = res[0]["nll"]
print("\n=== CURVE (delta vs skip 0) ===", flush=True)
print("skip | decode med | dSpeed% | VRAM% | NLL | ppl | dNLL% | experts | fnv", flush=True)
for skip in (0, 4, 5, 6, 7):
    r = res[skip]
    print("%4d | %10.2f | %+6.1f | %5.1f | %.6f | %.4f | %+6.3f | %s | %s" % (
        skip, r["decode"], 100 * (r["decode"] - d0) / d0, r["vpct"], r["nll"], math.exp(r["nll"]),
        100 * (r["nll"] - n0) / n0, r.get("experts", "?"), r.get("fnv", "?")), flush=True)
print("\nDONE", flush=True)
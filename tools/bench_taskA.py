import json, os, subprocess, re, math, statistics, threading, hashlib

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
        env["STRATA_GPU_ARENA"] = "3600"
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


def run(args, env, log, timeout=900):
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


def nll_mean(path):
    per = {}
    for ln in open(path, encoding="utf-8"):
        f = ln.rstrip("\n").split("\t")
        if len(f) >= 4:
            per.setdefault(f[0], []).append(float(f[3]))
    nll = {k: -sum(v) / len(v) for k, v in per.items()}
    cnt = {k: len(v) for k, v in per.items()}
    return sum(nll[k] * cnt[k] for k in nll) / sum(cnt.values())


def timing(txt):
    d = re.search(r"generated (\d+) tokens ([\d.]+) tok/s", txt)
    v = re.search(r"experts from VRAM ([\d.]+)%", txt)
    return (float(d.group(2)) if d else 0.0), (float(v.group(1)) if v else 0.0)


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]


print("exe:", EXE, flush=True)
# --- BACKENDS NLL: skip 4 and 5, same frozen copy, 2 runs each ---
nll = {}
for skip in (4, 5):
    vals, shas, meta = [], [], None
    for r in (1, 2):
        tag = "ta-s%d-r%d" % (skip, r)
        out = os.path.join(BASE, "rec-%s.tsv" % tag)
        args = args_for(skip, ["--score-set", os.path.join(BASE, "score_set2.tsv"), "--score-out", out], "nll")
        rc, txt, ex, hv, vram, ram = run(args, env_for({}, "nll", tag), out + ".log")
        w = nll_mean(out); vals.append(w); shas.append(sha(out)); meta = (ex, hv, ram)
        print("  [BACKENDS skip %d r%d] NLL=%.6f experts=%d fnv=%s sha=%s | %s" % (skip, r, w, ex, hv, shas[-1], ram), flush=True)
    nll[skip] = {"nll": statistics.mean(vals), "pair": shas[0] == shas[1], "fnv": meta[1], "ram": meta[2]}
    renew()
# --- fixed-set speed confirm: skip 4 and 5, natural cache, same build ---
spd = {}
for skip in (4, 5):
    ds = []
    for r in (1, 2):
        tag = "ta-spd-s%d-r%d" % (skip, r)
        args = args_for(skip, ["--tokens", "@" + PROMPT_FILE, "--max-new", "256"], "speed")
        rc, txt, ex, hv, vram, ram = run(args, env_for({}, "speed", tag), os.path.join(BASE, "rec-%s.log" % tag))
        dec, vpct = timing(txt); ds.append(dec)
        print("  [fixed speed skip %d r%d] decode=%.2f vram%%=%.1f experts=%d fnv=%s | %s" % (skip, r, dec, vpct, ex, hv, ram), flush=True)
    spd[skip] = statistics.median(ds)
    renew()
n0 = 1.479059  # BACKENDS skip 0 from the guard (same frozen copy, arena 3600, fnv ce0454dbb8108fb4)
d4 = 100 * (nll[4]["nll"] - n0) / n0
d5 = 100 * (nll[5]["nll"] - n0) / n0
print("\n=== TASK A DECISION ===", flush=True)
print("BACKENDS skip4 NLL=%.6f dNLL=%+.3f%% | skip5 NLL=%.6f dNLL=%+.3f%%" % (nll[4]["nll"], d4, nll[5]["nll"], d5), flush=True)
print("fixed speed skip4=%.2f skip5=%.2f tok/s" % (spd[4], spd[5]), flush=True)
print("pairs byte-identical: skip4=%s skip5=%s | RAM identical=%s" % (nll[4]["pair"], nll[5]["pair"], nll[4]["ram"] == nll[5]["ram"]), flush=True)
land5 = (nll[5]["nll"] <= nll[4]["nll"]) and (spd[5] > spd[4])
print("SET DEFAULT 5: %s (rule: skip5_dNLL <= skip4_dNLL on BACKENDS AND skip5 speed > skip4 fixed)" % land5, flush=True)
print("DONE", flush=True)
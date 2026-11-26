import json, os, subprocess, re, statistics, threading, time

BASE = r"D:\PolyStrata\terminal"
BENCH_PROFILE = os.path.join(BASE, "bench-profile.txt")
IDS250 = os.path.join(BASE, "ids250k.txt")
PIDFILE = os.path.join(BASE, "own_engine.pid")
CFG = json.load(open(os.path.join(BASE, "fixed_cfg.json"), encoding="utf-8"))
EXE = CFG["exe"]
MODEL = r"D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ2_M.gguf"
DRAFT = r"D:\models\inkling-unbound\inkling-dflash2-q4.pack"
LOCK = "D:/PolyStrata/gpu/gpu-lock.ps1"


def renew():
    subprocess.run(["powershell", "-NoProfile", "-File", LOCK, "-Action", "renew", "-Owner", "main",
                    "-Minutes", "25", "-Port", "8091"], capture_output=True, text=True)


def vram_sampler(stop, peak):
    while not stop.is_set():
        try:
            o = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=10).stdout.strip()
            peak[0] = max(peak[0], int(o))
        except Exception:
            pass
        stop.wait(2)


def arm_args(draft, k8v4):
    a = ["--model", MODEL, "--max-context", "262144", "--kv", "q8_0",
         "--expert-profile", BENCH_PROFILE, "--conversation-cache-mib", "0",
         "--attn-requant", "q5_0", "--loop-bf16", "--tail-skip", "4",
         "--tokens", "@" + IDS250, "--max-new", "256"]
    if draft:
        a += ["--draft-model", DRAFT]
    return a


def arm_env(k8v4, tag):
    env = dict(os.environ)
    for k in list(env):
        if k.startswith("STRATA_"):
            env.pop(k)
    env["STRATA_PROFILE_SAVE"] = os.path.join(BASE, tag + "-profile-save.txt")
    if k8v4:
        env["STRATA_KV_K8V4"] = "1"
    if CFG.get("lib_dirs"):
        env["PATH"] = ";".join(CFG["lib_dirs"] + [env.get("PATH", "")])
    return env


def parse(txt):
    pre = re.search(r"prompt (\d+) tokens ([\d.]+) tok/s", txt)
    dec = re.search(r"generated (\d+) tokens ([\d.]+) tok/s", txt)
    vp = re.search(r"experts from VRAM ([\d.]+)%", txt)
    cs = re.search(r"cache set (\d+) experts fnv ([0-9a-f]+)", txt)
    acc = re.search(r"(\d+) of (\d+) guessed tokens right", txt)
    zha = re.search(r"ZHA summaries pre-allocated[^\n]*|ZHA index:[^\n]*", txt)
    return {"prompt_t": int(pre.group(1)) if pre else 0,
            "prefill": float(pre.group(2)) if pre else 0.0,
            "gen_t": int(dec.group(1)) if dec else 0,
            "decode": float(dec.group(2)) if dec else 0.0,
            "vpct": float(vp.group(1)) if vp else 0.0,
            "experts": int(cs.group(1)) if cs else -1,
            "fnv": cs.group(2) if cs else "?",
            "acc": (acc.group(1) + "/" + acc.group(2)) if acc else "-",
            "zha": (zha.group(0).strip()[:60]) if zha else "-"}


def run_arm(name, draft, k8v4, timeout=900):
    tag = "tb-" + name
    log = os.path.join(BASE, "rec-%s.log" % tag)
    stop = threading.Event(); peak = [0]
    th = threading.Thread(target=vram_sampler, args=(stop, peak)); th.start()
    lf = open(log, "wb")
    t0 = time.time()
    p = subprocess.Popen([EXE] + arm_args(draft, k8v4), env=arm_env(k8v4, tag), cwd=CFG.get("cwd"),
                         stdout=subprocess.PIPE, stderr=lf)
    open(PIDFILE, "w").write(str(p.pid))
    try:
        p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill(); p.communicate(); stop.set(); th.join(); lf.close()
        raise SystemExit("FATAL: arm %s timed out, killed pid %d" % (name, p.pid))
    stop.set(); th.join(); lf.close()
    try:
        os.remove(PIDFILE)
    except OSError:
        pass
    txt = open(log, encoding="utf-8", errors="replace").read()
    r = parse(txt); r["name"] = name; r["rc"] = p.returncode; r["vram"] = peak[0]; r["wall"] = time.time() - t0
    err = re.search(r"native ERR[^\n]*|illegal memory[^\n]*|stopped unexpectedly[^\n]*", txt)
    r["err"] = err.group(0).strip()[:60] if err else ""
    print("  [%s] rc=%d %.0fs prefill=%.1f decode=%.2f experts=%d(%.1f%%) acc=%s peak=%dMiB fnv=%s | ZHA:%s %s" % (
        name, r["rc"], r["wall"], r["prefill"], r["decode"], r["experts"], r["vpct"], r["acc"], r["vram"],
        r["fnv"], r["zha"], ("ERR:" + r["err"]) if r["err"] else ""), flush=True)
    return r


print("exe:", EXE, "prompt:", IDS250, flush=True)
arms = [("1-base-q8", False, False), ("2-dflash2-q8", True, False),
        ("3-k8v4", False, True), ("4-both", True, True)]
res = {}
for name, draft, k8v4 in arms:
    res[name] = [run_arm(name + "-r1", draft, k8v4)]
    renew()
# repeat baseline and both for a median (the headline comparison)
for name, draft, k8v4 in [("1-base-q8", False, False), ("4-both", True, True)]:
    res[name].append(run_arm(name + "-r2", draft, k8v4))
    renew()
print("\n=== 250K FOUR-ARM TABLE (median where 2 runs) ===", flush=True)
print("arm | prefill tok/s | decode tok/s | experts | VRAM% | accept | VRAM peak MiB", flush=True)
for name, draft, k8v4 in arms:
    rs = res[name]
    print("%-14s | %13.1f | %12.2f | %7d | %5.1f | %6s | %d" % (
        name, statistics.median([r["prefill"] for r in rs]), statistics.median([r["decode"] for r in rs]),
        rs[0]["experts"], statistics.median([r["vpct"] for r in rs]), rs[0]["acc"],
        max(r["vram"] for r in rs)), flush=True)
print("\nDONE", flush=True)
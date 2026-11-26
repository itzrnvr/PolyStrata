#!/usr/bin/env python3
"""LoopCD's quality table on one fixed set, one arm at a time — no generation, so every arm scores the same tokens.

The set is D:/PolyStrata/terminal/fixed_set.json (sha256 92c8b65d…10e3f): 26 items, `{"id", "kind", "prompt": [ids],
"cont": [ids]}`, 24 of 4096 + 128 tokens and 2 of 16384 + 128, 3328 scored tokens.  An arm is one `strata-poly`
process: the item's prompt is read, then its continuation ids are teacher-forced through `--score-ids`, so each
scored token's NLL is `-log P(cont[i] | prompt + cont[:i])` — the continuation's own mean NLL, nothing generated.

    python tools/loopcd_fixed_eval.py --arm off --exe build-loopcd/strata-poly.exe --model M.gguf --items 4
    python tools/loopcd_fixed_eval.py --all --exe ... --model ... --json out.json     # every arm, in order

`--all` runs off, hidden 0.4, logits 0.4, adaptive 0.5, passes=2 off, passes=2 hidden 0.4 (the six arms), each with
--runs N processes an item (N = 2 by default, the spread of the mean reported), and prints the table: mean cont NLL,
perplexity, the item-paired delta against `off` with its standard error, and the pass count the engine prints.
The pin (`STRATA_GPU_EXPERTS=1200`, `STRATA_FREEZE_EXPERTS=1`, `--expert-swaps 0`) is the same in every arm; nothing
here starts an engine without holding the GPU lock, so claim it first (LOOPCD.md §10).
"""
import argparse
import json
import math
import os
import re
import statistics
import subprocess
import sys

SET = "D:/PolyStrata/terminal/fixed_set.json"
SET_SHA = "92c8b65dfe5967367457bf742bf6c6d05eb9b0048508370cdb9823d34d110e3f"

# arm name -> strata-poly options (the mode is settled at load, so one process an arm)
ARMS = [
    ("off", ["--loopcd", "off"]),
    ("hidden0.4", ["--loopcd", "hidden", "--loopcd-w", "0.4"]),
    ("logits0.4", ["--loopcd", "logits", "--loopcd-w", "0.4"]),
    ("adaptive0.5", ["--loopcd", "adaptive", "--loopcd-w", "0.5"]),
    ("p2off", ["--passes", "2", "--loopcd", "off"]),
    ("p2hidden0.4", ["--passes", "2", "--loopcd", "hidden", "--loopcd-w", "0.4"]),
]

GEN = re.compile(r"generated (\d+) tokens ([0-9.]+) tok/s")
SCORE = re.compile(r"score: (\d+) ids, mean NLL ([0-9.]+) nats, perplexity ([0-9.]+)")


def load_set(path):
    with open(path, "r", encoding="utf-8") as f:
        doc = json.load(f)
    items = doc["items"] if isinstance(doc, dict) else doc
    out = []
    for it in items:
        prompt = it.get("prompt") or it.get("ids") or it.get("tokens")
        cont = it.get("cont") or it.get("continuation") or it.get("target")
        if not prompt or not cont:
            sys.exit(f"item {it.get('id')}: no prompt or cont")
        out.append({"id": it.get("id", str(len(out))), "prompt": prompt, "cont": cont})
    return out


def engines_running():
    """The strata-poly processes alive now: the GPU lock is the only thing keeping sessions off the card, so this
    runner starts one engine at a time and refuses to start beside another (the watchdog counts them)."""
    try:
        if os.name == "nt":
            p = subprocess.run(["tasklist", "/FI", "IMAGENAME eq strata-poly.exe", "/NH"],
                               capture_output=True, text=True, timeout=60)
            return [l for l in (p.stdout or "").splitlines() if "strata-poly.exe" in l]
        p = subprocess.run(["pgrep", "-af", "strata-poly"], capture_output=True, text=True, timeout=60)
        return [l for l in (p.stdout or "").splitlines() if l.strip()]
    except (OSError, subprocess.TimeoutExpired):
        return []


def wait_no_engine(seconds=20.0):
    """The engine is a child of subprocess.run(), which has waited for it; this only makes sure nothing lingers
    (a shim, a second launch) before the next one starts or the lock is released."""
    deadline = None
    import time
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        left = engines_running()
        if not left:
            return
        time.sleep(0.5)
    sys.exit(f"an engine is still alive after {seconds:.0f} s: {left}")


def check_exe(exe):
    """The binary must be the build this script was written for: --help has to name every flag the run uses.

    A stale exe is how a long run silently degrades (an unknown option, or old behaviour under the same name).
    Refuse to start instead: --help has to name every engine flag this script passes.
    """
    try:
        p = subprocess.run([exe, "--help"], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as x:
        sys.exit(f"--exe {exe}: cannot run it ({x})")
    text = (p.stdout or "") + (p.stderr or "")
    # the engine's flags only: --max-prompt is this script's own and never appears in the engine's --help
    need = ["--score-ids", "--loopcd", "--passes"]
    missing = [f for f in need if f not in text]
    if missing:
        sys.exit(f"--exe {exe} does not know {', '.join(missing)}: it is not the build this runner needs "
                 f"(rebuild, then rerun)")


def ids_arg(ids):
    return ",".join(str(int(t)) for t in ids)


def run_item(exe, model, item, opts, max_context, timeout):
    """One process: read the prompt, score the continuation.  Returns (mean nll, ids scored, stderr)."""
    cmd = [exe, "--model", model, "--max-context", str(max_context), "--tokens", ids_arg(item["prompt"]),
           "--score-ids", ids_arg(item["cont"]), "--expert-swaps", "0"] + opts
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    m = SCORE.search(p.stdout)
    if not m:
        tail = (p.stderr or "")[-400:].replace("\n", " | ")
        raise RuntimeError(f"{item['id']}: no score line (exit {p.returncode}): {tail}")
    return float(m.group(2)), int(m.group(1)), p.stderr


def passes_of(stderr):
    m = re.search(r"LoopCD .* ref pass \d+ of (\d+)", stderr or "")
    if m:
        return int(m.group(1))
    m = re.search(r"passes? (\d+)", stderr or "")
    return int(m.group(1)) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default=SET)
    ap.add_argument("--exe", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--arm", help="one of " + ", ".join(a for a, _ in ARMS))
    ap.add_argument("--all", action="store_true", help="every arm, in the order above")
    ap.add_argument("--items", type=int, default=0, help="the first N items only (0: all 26)")
    ap.add_argument("--max-prompt", type=int, default=0,
                    help="keep only the last N prompt ids (a smoke test; 0: the item's whole prompt)")
    ap.add_argument("--runs", type=int, default=2, help="processes an item (default 2)")
    ap.add_argument("--max-context", type=int, default=0, help="default: the longest prompt + 128")
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--json", help="write the table here as JSON")
    ap.add_argument("--gen", type=int, default=0, metavar="N",
                    help="after the scoring, decode N tokens greedily from the first item's prompt and print tok/s")
    ap.add_argument("--dry-run", action="store_true", help="print the commands, start nothing")
    a = ap.parse_args()

    items = load_set(a.set)
    if a.items > 0:
        items = items[:a.items]
    if a.max_prompt > 0:
        for it in items:
            it["prompt"] = it["prompt"][-a.max_prompt:]
    longest = max(len(i["prompt"]) + len(i["cont"]) for i in items)
    ctx = a.max_context or longest + 128
    arms = ARMS if a.all else [(n, o) for n, o in ARMS if n == a.arm]
    if not arms:
        sys.exit(f"--arm is one of {', '.join(n for n, _ in ARMS)} or --all")
    if a.dry_run is False:
        live = engines_running()
        if live:
            sys.exit(f"strata-poly is already running ({len(live)}): start no second engine beside it\n" +
                     "\n".join(live))
    check_exe(a.exe)
    env = dict(os.environ, STRATA_GPU_EXPERTS="1200", STRATA_FREEZE_EXPERTS="1")
    if a.dry_run:
        for name, opts in arms:
            i = items[0]
            print(" ".join([a.exe, "--model", a.model, "--max-context", str(ctx), "--tokens",
                            ids_arg(i["prompt"])[:40] + ",...", "--score-ids", ids_arg(i["cont"])[:40] + ",...",
                            "--expert-swaps", "0"] + opts))
        print(f"{len(items)} items, arms {', '.join(n for n, _ in arms)}, {a.runs} runs an item, pin 1200")
        return 0

    results = {}   # arm -> {item id: [mean nll per run]}
    for name, opts in arms:
        results[name] = {}
        for it in items:
            vals = []
            for r in range(a.runs):
                mean, n, err = run_item(a.exe, a.model, it, opts, ctx, a.timeout)
                wait_no_engine()
                vals.append(mean)
                if r == 0:
                    passes = passes_of(err)
            results[name][it["id"]] = vals
            print(f"  {name} {it['id']}: NLL {' '.join(f'{v:.6f}' for v in vals)} ({n} ids, {passes} passes)",
                  flush=True)

    # the table: the item mean over runs, the paired delta against off, its SE
    rows = []
    base = results.get("off")
    for name, _ in arms:
        per = {k: statistics.fmean(v) for k, v in results[name].items()}
        nll = statistics.fmean(per.values())
        row = {"arm": name, "nll": nll, "ppl": math.exp(nll), "items": len(per)}
        if base and name != "off":
            d = [per[k] - statistics.fmean(base[k]) for k in per if k in base]
            row["delta"] = statistics.fmean(d)
            row["se"] = (statistics.stdev(d) / math.sqrt(len(d))) if len(d) > 1 else float("nan")
        rows.append(row)
    if a.gen > 0:
        it = items[0]
        print()
        for name, opts in arms:
            cmd = [a.exe, "--model", a.model, "--max-context", str(ctx), "--tokens", ids_arg(it["prompt"]),
                   "--max-new", str(a.gen), "--temperature", "0", "--expert-swaps", "0"] + opts
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=a.timeout)
            m = GEN.search(p.stderr or "")
            rate = float(m.group(2)) if m else float("nan")
            for r in rows:
                if r["arm"] == name:
                    r["decode_tok_s"] = rate
            print(f"  {name}: decode {rate:.2f} tok/s ({a.gen} tokens, item {it['id']}, exit {p.returncode})",
                  flush=True)
    w = max(len(r["arm"]) for r in rows)
    print(f"\n{'arm':<{w}}  {'mean NLL':>10}  {'ppl':>9}  {'dNLL vs off':>12}  {'SE':>8}  {'%':>7}")
    for r in rows:
        if "delta" in r:
            print(f"{r['arm']:<{w}}  {r['nll']:10.6f}  {r['ppl']:9.4f}  {r['delta']:+12.6f}  {r['se']:8.6f}  "
                  f"{100.0 * r['delta'] / rows[0]['nll']:+6.2f}%")
        else:
            print(f"{r['arm']:<{w}}  {r['nll']:10.6f}  {r['ppl']:9.4f}  {'-':>12}  {'-':>8}  {'-':>7}")
    print(f"\n{len(items)} items, {sum(len(i['cont']) for i in items)} scored tokens an arm, {a.runs} runs an item, "
          f"pin STRATA_GPU_EXPERTS=1200 + STRATA_FREEZE_EXPERTS=1")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"set": a.set, "sha256": SET_SHA, "items": len(items), "runs": a.runs, "rows": rows,
                       "per_item": results}, f, indent=1)
        print(f"wrote {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

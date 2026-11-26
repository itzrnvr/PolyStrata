#!/usr/bin/env python3
"""Check LoopCD's blend arithmetic on the vectors an engine run dumped (no card needed).

The run (STRATA_LOOPCD_DEBUG=1 STRATA_LOOPCD_DUMP=<prefix>, --no-graphs) writes, on its first guided call,

    <prefix>.hr.f32   h_R: the last pass's residual state at the coda (the input before the blend)
    <prefix>.h1.f32   h_1: the reference pass's state, the buffer the contrast uses
    <prefix>.in.f32   the coda's input after the blend: what the coda actually read

hidden mode applies  s' = fma(w, s - h1, s)  element by element, so

    --mode hidden  must give  in == fma(w, hr - h1, hr)  bit for bit,  and for w == 0  in == hr  bit for bit;
    --mode logits  must give  in == h1  bit for bit (the reference coda reads the saved h_1 itself).

Exit 0 when the check passes, 1 when it fails.  Usage:

    python tools/loopcd_check.py --mode hidden --w 0.4 --prefix runs/hidden4
    python tools/loopcd_check.py --mode hidden --w 0   --prefix runs/hidden0
    python tools/loopcd_check.py --mode logits --prefix runs/logits4
"""
import argparse
import math
import struct
import sys


def load(path):
    with open(path, "rb") as f:
        data = f.read()
    if len(data) % 4:
        sys.exit(f"{path}: {len(data)} bytes is not a whole number of floats")
    return list(struct.unpack(f"<{len(data) // 4}f", data))


def f32(x):
    """The nearest float32, as the C side stores it."""
    return struct.unpack("<f", struct.pack("<f", x))[0]


def fused(w, s, b):
    """fmaf(w, s - b, s): the difference and the weight as float32, the product and the sum rounded once, as the
    kernel's fmaf does.  A host recompute that rounds the product and then the sum differs by up to one ulp, which
    is why the check must use this form and the float32 weight (0.4f, not 0.4)."""
    return f32(math.fma(f32(w), f32(f32(s) - f32(b)), f32(s)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["hidden", "logits"], required=True)
    ap.add_argument("--w", type=float, default=0.5, help="the run's --loopcd-w (hidden mode)")
    ap.add_argument("--prefix", required=True, help="the run's STRATA_LOOPCD_DUMP value")
    a = ap.parse_args()

    hr = load(a.prefix + ".hr.f32")
    h1 = load(a.prefix + ".h1.f32")
    got = load(a.prefix + ".in.f32")
    if not len(hr) == len(h1) == len(got):
        sys.exit(f"sizes differ: hr {len(hr)}, h1 {len(h1)}, in {len(got)}")
    n = len(hr)
    if n == 0:
        sys.exit("no floats")

    if a.mode == "logits":
        bad = sum(1 for x, y in zip(got, h1) if x != y)
        print(f"logits: the coda's input is the saved h_1: {n - bad} of {n} equal" + ("" if bad == 0 else f", {bad} differ"))
        ok = bad == 0
    else:
        # what hidden mode must have written, in float32 arithmetic: fmaf(w, s - b, s) rounds the product and the
        # sum once, so the tensor cores' result is not bit-equal to a multiply then an add in double; this compares
        # against the same single-rounded form the kernel uses.
        want = [fused(a.w, hr[i], h1[i]) for i in range(n)]
        worst = 0.0
        bad = 0
        for i in range(n):
            if got[i] != want[i]:
                bad += 1
                worst = max(worst, abs(got[i] - want[i]))
        same_hr = sum(1 for x, y in zip(got, hr) if x == y)
        print(f"hidden w={a.w:g}: in == fma(w, hr - h1, hr): {n - bad} of {n} equal, worst |diff| {worst:.3g}")
        print(f"hidden w={a.w:g}: in == hr: {same_hr} of {n} equal" + (" (bit-identical to no blend)" if same_hr == n else ""))
        ok = bad == 0 and (a.w != 0.0 or same_hr == n)
        if a.w == 0.0 and same_hr != n:
            print("FAIL: w = 0 is not a no-op")
    changed = sum(1 for x, y in zip(hr, h1) if x != y)
    print(f"h_1 differs from h_R in {changed} of {n} elements" + (" (the reference pass is a different state)" if changed else " (the reference pass is the last pass: check --loopcd-pass)"))
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

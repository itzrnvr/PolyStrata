# Inkling-2-Mini-Unbound v2.1 IQ2_M on RTX 3070 Ti Laptop 8 GB — session report

Repo `D:\PolyStrata-zha`, branch `inkling-zha-index` (base `96a1a11`). Windows, Ryzen 7 6800H (8C/16T),
31 GB RAM. Bench protocol: frozen split (`STRATA_FREEZE_EXPERTS=1 --expert-swaps 0`) for comparisons,
two runs per arm, medians, decode/prefill reported separately, expert count recorded.

## Commits
| hash | work |
|---|---|
| `7a6919d` | LoopCD gated hidden mode (off by default, bit-identical default path) |
| `f840296` | DFlash2 block-diffusion drafter in poly/Inkling2 (pack load, 4-tap capture, Q4 GEMM, ZHA knobs) |
| `45cf6e9` | integration contracts + crash audits |
| `d8c6ac6` | K8V4 KV cache (4-bit per-token V, K stays Q8_0), flag off by default |
| `56b7923` | **ZHA selection hard-cap** — fixes the >131072 crash; 250K verified |
| `21969fe` | win-qkv null-cache guard (DFlash2+ZHA windows) + kvq4_store cross-thread barrier |
| `cda939a` | DFlash2 tap buffer follows prompt/few scratch-layout swaps |
| `e5e4dcf` | DFlash2 pack `cfg block` validation (==8) + drafter timing |
| `37d4a6c` | K8V4: remove double hunks (4/3); fix attend_batch fallback value stride + 4-bit dequant |
| `7b7c6c2` | ZHA long-context host AV: Workers::wait() quiesce (PARTIAL — mutator unidentified, race open) |
| `e3a1151` | K8V4 per-32-block V scales (576 B/row) replace per-head; attend_batch fallback stride |
| `23dc315` | DFlash2 bench corrected to median-vs-median (+5.6% / +8.2%); contended runs marked |
| `409cf5d` | **ZHA growth off by construction for >64K** (pre-allocate summaries at load, logged) |
| `689570a` | ZHA 250K default-path proof (no env workaround): 851.8 prefill / 31.9 decode, 19/30, no ERR |
| `592d17b` | **K8V4 NLL gate PASSED** + `--score-set` batch teacher-forced scorer (exact full-vocab logp) |

## 1. ZHA long context — FIXED (headline)
Root cause: tie-heavy chunk scores made the histogram threshold keep ~3× the 256-chunk cap; the
600-slot decode pool overflowed; unconverted staging indices read as pool slots in
`zha_exact_dec_group_kernel` → IMA at the first decode token past ~131072. Fix: deterministic
prefix-sum cap in all five selection kernels (`56b7923`). **Verified: 249,626 tokens, 961.6 prefill /
39.0 decode (no drafter).**

## 2. The residency slope (the keeper)
1K frozen: 800 experts 63.0 ms/token, 1200 experts 44.2 ms/token → **0.047 ms per CPU expert per token
(~4.7 ms/100)**. The card holds ~1566/3072 experts at 31K. 100 tok/s by cache size alone needs ~600
more experts (~1.9 GB) the card lacks. This caps every KV/speculation gain.

## 3. K8V4 (off by default) — NULL at 31K, value at 250K
Per-32-block V scales (576 B/row, 47% under q8). **Natural-cache A/B (numbers of record, build 1a6592f):**
q8_0 1557 experts 41.00 decode median (96.3% from VRAM); K8V4 1588 experts 40.24 (96.8%) → **−1.9%
decode, prefill flat, +31 experts**. K8V4 buys experts but not 31K speed. Its case is the **250K path**
where KV bytes dominate. The earlier "+8% decode / +16% prefill" was the pinned config (GPU_EXPERTS=1200
capping the cache at 3.6 GiB) and does not survive the natural cache. NLL quality cost ~+0.2% (small).
See K8V4_BENCH.md.

## 3b. Tail-skip ladder — skip 6 dominates skip 4 (exact NLL, RAM-matched)
Speed natural cache, NLL frozen score8 (byte-identical pairs), RAM line identical, fnv 4f414047e44630f1:
| skip | decode tok/s | Δspeed | NLL | ΔNLL |
|---|---|---|---|---|
| 0 | 37.45 | +0.0% | 1.264432 | +0.000% |
| 4 (default) | 40.83 | +9.0% | 1.285669 | +1.680% |
| 5 | 42.84 | +14.4% | 1.280753 | +1.291% |
| 6 | 41.08 | +9.7% | 1.265952 | +0.120% |
| 7 | 39.71 | +6.0% | 1.258387 | −0.478% |
skip 8/12 are no-ops (expert_used_count=8). **skip 6** matches/exceeds skip 4 speed at ~1/14 the NLL cost
(recommended default); **skip 5** is the speed pick. Non-monotonic speed (peaks at 5) and skip 7's negative
ΔNLL are flagged. See TAILSKIP_BENCH.md.

## 3c. Baseline of record + determinism
~41 tok/s generated at 31K, natural cache (1557 experts / 4.6 GiB, 96.3% from VRAM). The 29–30 tok/s
figures were the count pin leaving ~1 GiB idle, not a code regression. Reproducibility comes from
STRATA_PROFILE_SAVE (side path) alone — the set fnv is stable at natural size; no pin needed. With the
RAM line held equal, NLL is byte-identical run-to-run (the earlier "noise floor / 2× rule" is withdrawn;
the a1/a2 spread was the RAM-policy axis). The pin+freeze is kept for parity/NLL only.

## 4. DFlash2 (off by default) — pays at window 8
Block-8 pack (7 drafts max; loader now validates). Median-vs-median, frozen tail-skip-0: window 8
(29.2) vs no-drafter (27.65) = **+5.6%** despite 159 fewer experts. Production (window 8, tail-skip 4):
**35.05 decode median vs no-drafter 32.4 = +8.2%**, 56–66% acceptance, 1407 experts; **prefill −9%**
(722 vs 795). Drafter price ~233 expert slots ≈ 11 ms/token, earned back at window 8. Remaining lever:
smaller Q2_K pack (packing task). See DFLASH2_BENCH.md.

## 5. CPU threads
1K frozen: 8 threads 25.9 median, 11 threads 26.35, 16 threads 19.45. **11 stays default** (16 logical
thrash 8 physical cores).

## 6. LoopCD
Hidden mode committed (`7a6919d`), off by default. Adaptive/logits + passes 3→2 belong to the separate
loopcd session/worktree (D:/PolyStrata-loopcd).

## ZHA/expert file-view race — safe path automatic (outcome b), race still open (outcome a)
A CPU-expert worker reads a model file view unmapped mid-request (dump: MEM_FREE inside the file
mapping; mirror=NULL, pool=NULL). `Workers::wait()` quiesce (`7b7c6c2`) did NOT close it; startup
remap paths are not taken for this config; the exact mutator is unidentified.
**Resolution (`409cf5d`): growth off by construction for contexts > 64K** — `zha_alloc` pre-allocates
the full summary room at load and logs it; no env var the user must know. **Proven at defaults
(`689570a`): 249,626 tokens, 851.8 prefill / 31.9 decode, 256 generated, 19/30 drafts, 6997 MiB, no
ERR.** Growth stays for ≤64K. Outcome a (name the mutator, refcount/re-resolve the worker's view, then
re-enable long-context growth) remains future work. See ZHA_CRASH.md.

## Serving
Down at session end (port 8080 closed). Restore = terminal/tailscale.ps1 (installed engine
`terminal/engine-poly/strata-poly.exe`, 0.0.0.0:8080, key D:\PolyStrata\api-key.txt, Tailscale
100.99.110.94). **Deferred: tailscale.ps1 force-kills every strata-poly, and the loopcd session holds
the GPU (owner=loopcd) — restoring now would kill its scoring engine.** Restore once loopcd releases.
GPU claim protocol: D:/PolyStrata/gpu/gpu-lock.ps1, owner main, port 8091.
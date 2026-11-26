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

## 3. K8V4 (off by default) — modest real win
Per-32-block V scales (576 B/row, 47% under q8). Frozen tail-skip-0 A/B at 31K: q8_0 1566 experts
27.65 decode median; K8V4 1598 experts 29.8 → **+8% decode, +5–9% prefill, +32 experts** (= 1.5 ms =
+5% at the slope, matches). tail-skip-4 prefill **+16%**. VRAM saving ~98 MiB at fixed N. Greedy text
differs (lossy 4-bit V over 31K history — expected, q4_0 V behaves the same). **46.2 withdrawn.**
**NLL gate PASSED** (`--score-set`, fixed human-text set, 3328 tokens, frozen 1200): q8 mean NLL 1.29000
(ppl 3.6328), k4 1.29260 (ppl 3.6423); **paired delta +0.00260 ± 0.00475 SE = +0.20%**, within the
q8a↔q8b run-to-run spread → quality cost is noise. Quality-safe; flag stays off by default (opt-in).
See K8V4_BENCH.md.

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
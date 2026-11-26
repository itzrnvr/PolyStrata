# DFlash2 on Inkling-2-Mini IQ2_M, RTX 3070 Ti Laptop 8 GB — measured

All runs: 31,226-token prompt (2600× repeated sentence + a one-line summary question), temp 0,
`--kv q8_0 --attn-requant q5_0 --loop-bf16`, frozen split (`STRATA_FREEZE_EXPERTS=1 --expert-swaps 0`)
unless noted. Two runs per arm; medians quoted. Decode and prefill reported separately.

## The residency slope (the number that explains everything)
1K context, frozen, 986-token prompt, K8V4 off, `STRATA_GPU_EXPERTS` sweep:
- 800 experts: 15.9 tok/s = 63.0 ms/token
- 1200 experts: 22.6 tok/s = 44.2 ms/token
- 1600 experts: does not fit (card has 4515 MiB for the cache; 1600 take 4873).

**Slope ≈ 0.047 ms per CPU expert per token (~4.7 ms per 100 experts).** Every expert moved to VRAM
buys a fixed ~0.047 ms/token. The card holds ~1566 of 3072 experts at 31K; reaching 100 tok/s by
cache size alone would need ~600 more experts (~1.9 GB) the card does not have.

## CPU threads (Ryzen 7 6800H, 8C/16T)
1K, frozen, GPU_EXPERTS=1200: 8 threads 24.2/27.5 (median 25.9), 11 threads 26.5/26.2 (26.35),
16 threads 19.5/19.4 (19.45). **11 stays the default**; 16 logical threads thrash the memory-bound
dequant on 8 physical cores and starve the GPU feeder.

## Window sweep (frozen, tail-skip 0, 31K)
| window | experts | decode tok/s (2 runs) | accepted |
|---|---|---|---|
| 1 (spec off) | 1333/1417 | 28.7 / 31.3 | — |
| 2 | 1332/1416 | 28.0 / 31.7 | 2/3, 10/17 |
| 3 | 1330/1414 | 30.6 / 30.3 | 14/20, 17/38 |
| 4 | 1413 | 30.7 / 17.5* | 17/26, 22/40 |
| 6 | 1410 | 30.0 / 20.3* | 15/32, 22/42 |
| 8 | 1407 | 30.8 / 27.6 | 19/32, 20/42 |
| no drafter | 1566 | 26.8 / 28.5 (median 27.65) | — |

\* w4/w6 second runs (17.5, 20.3) were contended (another session building on the box); treat as noise.

Median-vs-median, tail-skip 0: window 8 (30.8/27.6 = **29.2**) vs no-drafter (**27.65**) = **+5.6%**,
while carrying **159 fewer experts** (1407 vs 1566). At 0.047 ms/expert those 159 cost ~7.5 ms/token,
so speculation pays back ~11 ms. Windows 3–8 are within noise of each other. The drafter's price is
~233 expert slots at window 1 (1333 vs 1566) ≈ 11 ms/token; at window 8 it just earns that back.

## Production setting (window 8, tail-skip 4, frozen, 31K)
- DFlash2 window 8: **37.9 / 32.2 tok/s decode (median 35.05)**, accepted 25/45 (56%) and 21/32 (66%),
  1407 experts; prefill 722.7 / 717.2 tok/s.
- No-drafter control (tail-skip 4): 30.4 / 34.4 (median 32.4), 1566 experts; prefill 793 / 798.
- **Decode +8.2%** (median 35.05 vs 32.4). **Prefill −9%** (722 vs 795): the drafter's context pass runs during
  prefill and it holds fewer experts. Net gain depends on the prompt/gen ratio; for long generations
  decode dominates.

## Constraints / levers
- The pack is trained for **block 8** (anchor + 7 masks, `kDrafts=7`); 16 drafts is impossible with
  this pack. The loader now fails a pack whose `cfg block` ≠ 8.
- `draft()` is one block-diffusion forward pass (not per-token).
- The remaining DFlash2 lever is **drafter VRAM**: the Q2_K pack (181.5 MB vs 266 MB Q4_0) plus fewer
  taps could give back 50–150 experts = 2.5–7 ms/token at the measured slope. That is a packing task.
  `dflash2_pack.py` ingests safetensors → q8_0/q4_0/bf16/f32; it does not read Q2_K GGUF directly.

## Verdict
DFlash2 stays **off by default** (opt-in `--draft-model`). At window 8 / tail-skip 4 it is a real
**+6–8% decode** win at 31K (median-vs-median: +5.6% tail-skip 0, +8.2% tail-skip 4) with 56–66%
acceptance, prefix unchanged, at the cost of ~9% prefill and ~160 expert slots. It is not the 3×
originally hoped; the residency slope caps what speculation can do on 8 GB. The 250K combo additionally
needs the ZHA growth race fixed (see ZHA_CRASH.md; GROW=0 workaround).
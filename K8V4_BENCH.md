# K8V4 KV cache on Inkling-2-Mini IQ2_M, RTX 3070 Ti Laptop 8 GB — measured

`STRATA_KV_K8V4=1` with `--kv q8_0`: keys stay Q8_0, values are 4-bit per token. **Off by default.**

## Format (after the per-32-scale fix)
A value row: `n_kv*dim/2` nibble codes (2 values/byte, code−7) + `n_kv*dim/32` fp16 scales
(one per 32 values, q4_0's block — the q8 cache's scale layout). `ink_kvq4_row` = 512 + 64 = **576 B**,
47% under q8's 1088 B. Store reduces amax per warp's 32 values (no block_max); even lane packs the
byte; lane 0 writes the scale. Reads (`lane_q4`, flash dequant, `attend_batch` fallback `dequant_kernel`)
index the scale `(g*dim+value)>>5`. The earlier one-scale-per-128-value-head version was too coarse and
is replaced.

## Defects fixed (commit 37d4a6c)
- Double-applied patch hunks removed: `kvv4 = kvv4_;` 8→4, `STRATA_KV_K8V4` env block 6→3.
- `attend_batch` fallback (STRATA_INK_FLASH=0 / window batches / head_dim≠128 / a.at on ≥32 rows) read
  every value row with the key stride (1088 vs 576). Fixed: `Kvq8::v4` + per-cache value stride
  (`kv_row_v()`) + 4-bit nibble/per-32 dequant in `dequant_kernel`. (The fallback still hits the open
  ZHA/expert file-view race under some settings — see ZHA_CRASH.md — independent of K8V4.)

## Speed (31,226-token prompt, two runs each, medians)
Frozen split (`STRATA_FREEZE_EXPERTS=1 --expert-swaps 0`), tail-skip 0:
| arm | experts | decode tok/s | prefill tok/s | VRAM MiB |
|---|---|---|---|---|
| q8_0 | 1566 | 28.5 / 26.8 (27.65) | 802.6 / 806.5 | 6995 |
| K8V4 | 1598 | 28.0 / 31.6 (29.8) | 878.5 / 841.3 | 6995 |

**Decode +8% median, prefill +5–9%, +32 experts.** At frozen GPU_EXPERTS=1200 the VRAM saving is
~98 MiB (5879→5781); at each arm's own N the freed VRAM becomes +32 experts.

tail-skip 4 (production), frozen: q8_0 1566 experts 30.4/34.4 decode, 793/798 prefill; K8V4 1514
experts 33.7/34.2 decode, 923/919 prefill (**prefill +16%**, decode +5–8% inside ±10% noise).

## Why the gain is this size (the residency slope)
Measured 1K slope: 800 experts 63.0 ms/token, 1200 experts 44.2 ms/token → **0.047 ms per CPU expert
per token (~4.7 ms/100)**. K8V4's +32 experts = 1.5 ms = +5% of a ~30 ms token — matches the measured
+5–8%. The cache cannot buy 100 tok/s on 8 GB: that needs ~600 more experts (~1.9 GB) the card lacks.

## Parity / quality
Greedy text **differs** from q8_0 (first divergence ~char 13 at 31K, frozen 1200). This is the expected
accuracy cost of 15 levels per 32 values accumulated over the whole 31K history — llama.cpp q4_0 V does
not preserve greedy text either. More scale granularity does not fix it; an f16 tail of recent tokens
cannot either (the error is from the full history). The per-32 implementation was verified correct.
**The 46.2 tok/s figure is withdrawn** (it was a non-frozen tail-skip-4 run, not reproduced under the
clean frozen protocol).

### NLL gate — PASSED (+0.20%, within run-to-run noise)
Teacher-forced NLL on the fixed human-text set `D:\PolyStrata\terminal\fixed_set.json` (26 items:
24×4096+128, 2×16384+128; 3328 scored continuation tokens; README+DETAILS+MODELS prose). Same pinned
split every arm (`STRATA_FREEZE_EXPERTS=1 STRATA_GPU_EXPERTS=1200 --expert-swaps 0 --tail-skip 0`).
Scoring path: a new `--score-set <tsv> --score-out <tsv>` batch mode in `engine/src/poly/main.cpp`
(`score_set`): one engine load scores all 26 items; the prompt is prefilled (not scored), the
continuation is forced (`Session::follow`, single-token eval `most=1, look=false`), and each position's
**exact full-vocab softmax logp(forced)** is written (not a top-N cut). `force_check.py` could not drive
this build (its `--path prompt` adds `--short-read`, which the poly `--serve` parser rejects; its
`--path decode` STRATA_FOLLOW is not wired in the poly serve loop), so the batch scorer replaces it.
Audit: every arm scored 3328/3328 positions, forced token == set token at all positions (mismatch=0).

| arm | mean NLL | perplexity |
|---|---|---|
| q8a | 1.28824 | 3.6264 |
| q8b | 1.29177 | 3.6392 |
| k4a | 1.29370 | 3.6463 |
| k4b | 1.29151 | 3.6383 |
| **q8 mean** | **1.29000** | **3.6328** |
| **k4 mean** | **1.29260** | **3.6423** |

**Paired per-item delta (k4−q8) = +0.00260 ± 0.00475 SE = +0.202% NLL (n=26); perplexity +0.26%.**
The delta is below its own standard error and below the q8a↔q8b run-to-run spread (0.00353), so the
4-bit V quality cost is **within measurement noise** — far under the 1–2% acceptance bar. (Greedy text
still differs char-by-char over 31K, but the held-text likelihood is statistically unchanged.)

**Decision:** K8V4 is quality-safe (+0.2% NLL, within noise) for +8% decode / +16% prefill at 31K.
The flag stays **off by default** (opt-in `STRATA_KV_K8V4=1`) as the conservative shipping choice; the
NLL gate no longer blocks enabling it.
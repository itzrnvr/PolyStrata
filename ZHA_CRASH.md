# ZHA >131072 crash — localization log (2026-11-26)

## Symptom
Any prompt past ~131072 tokens with STRATA_INK_ZHA on dies with an async
"illegal memory access", tagged by whichever sync runs next (`router`,
`save state`, `the doorbell`, `cudaMemGetInfo`). 100K works (40.7 tok/s decode).

## Controls
- no-ZHA + q5_0, 140,426-token prompt: **passes** (659.7 tok/s prefill, 22.1 decode).
  So the fault is ZHA-specific, not the base engine, not attn-requant.
- ZHA + requant none, 200K: same crash → requant ruled out.
- KEEP staging disabled (KEEP_FROM huge), growth off, pool variations: same crash.

## Localization (STRATA_ZHA_DEBUG=1, sync after every ZHA launch)
```
ZHA-FAULT exact_dec_g pos=140425 rows=1 built=2194 cap=4096: illegal memory access
```
- Prefill completes. The fault is the **first decode token** (rows=1) after the
  long prompt, in `zha_exact_dec_group_kernel` — the chunk cache's exact attention.
- The "router" tag in untagged runs is the next sync after the async fault.
- 143 s ≈ 140K prefill at ~975 tok/s: crash at the prefill/decode boundary.
- The threshold is "first decode with built > 2048 chunks", not a prefill limit.

## Asserts (device-side, in the ZHA kernels)
- **The release build defines NDEBUG: `assert()` was compiled out.** The first three
  debug runs proved nothing about the indices. Replaced with always-on traps
  (`printf` + `__trap()`) that print the values (v5).
- union counts, gather slots, summary rows (zsum4/zsum8h/build), staging slot
  bounds, glist chunk bounds: now always-on.
- `cmap[c] = -1` masked with `~kZhaMiss` becomes 0xBFFFFFFF (positive) — a `>= 0`
  check alone cannot catch it; bounds now check `slot < (g+1)*P`.
- fill runs on a side stream; a fault there poisons the context and surfaces at
  the next main-stream sync — debug mode now syncs the side stream too (clean in v4).

## Root cause (v9 stats)
`ZHA-SEL g=* nf=2177 B=256 cnt=717..762` — **the selection itself keeps ~3x B.**
The benchmark's repeated sentence makes hundreds of chunk scores tie bit-exactly.
The two-level histogram threshold lands on a dense tie-bin (`thr` = the bin's lower
edge, level 1 cannot split identical floats), and `pk >= thr` keeps **every tie**:
720+ chunks instead of 256. The cache pool holds 600: `zha_assign_par_kernel` maps
only `min(misses, P)` = 600, leaving 120+ staged chunks with the raw union index
(`g*max_chunks + idx`, e.g. 16386 = 4*4096+2). `zha_exact_dec_group_kernel` reads
that as a pool slot -> illegal access. The count varies per run because tail-skip
routing (unfrozen) shifts the scores' tie structure.

## Fix
`zha_cap_sel()`: a deterministic block-wide prefix sum over the selection bytes;
keep the first B selected chunks by index, drop the rest. Applied to all five
selection kernels (pick_select_dec, select, select_tile, tile2, tile3). Restores
the invariant selection <= max_sel < pool (the R3 guard). Ties resolve to the
lowest chunk indices, bit-stable across runs.

## Verified
ZHA-only 250K (no drafter): 249,626 tokens, 961.6 prefill / 39.0 decode, no crash (`56b7923`).

## Separate open race: DFlash2+ZHA combo / STRATA_INK_FLASH=0 (host AV)
A CPU-expert worker reads a model file view (mirror=NULL, pool=NULL) that becomes MEM_FREE mid-request
(intermittent). `Workers::wait()` quiesce before shrink/grow/narrow/follow (`7b7c6c2`) did NOT close it;
startup file-remap paths (`drop_mapping`, `recheck_unbuffered`) are not taken for this config. The exact
mid-request unmap mutator is unidentified.

**Resolution (outcome b, `409cf5d`): growth off by construction for contexts > 64K.** `zha_alloc`
pre-allocates the full summary room at load when `max_context > 65536`, logged ("ZHA summaries
pre-allocated… growth off by construction"). Removes the mid-answer growth trigger from the default
long-context path — no env var the user must know. Growth stays for ≤64K. Cost: summaries hold VRAM at
load (250K prefill 869 vs 961 tok/s with growth). **Proven at defaults (no env workaround): 249,626
tokens, 851.8 prefill / 31.9 decode, 256 generated, drafts accepted 19 of 30, 6997 MiB, no ERR** —
the log shows "ZHA summaries pre-allocated for the 262144-token context (growth off by construction…)".

**Outcome a (close the race, future):** instrument `UnmapViewOfFile`/`cuMemUnmap`/`VirtualFree` callers
with a worker-idle check, or refcount the file view per in-flight worker, or re-resolve the worker's
pointer after any remap; then re-enable growth for long contexts.
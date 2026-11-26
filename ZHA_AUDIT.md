# ZHA_AUDIT.md - the 250K-token CUDA fault under the ZHA index (PR #336)

Worker W7. Read-only audit. **No GPU command, no build, no server, no edit of engine source was made.**
Files read on `winpc` (D:\PolyStrata-zha @ 96a1a11): `engine/src/poly/inkling2_zha.cu` (2491 lines),
`inkling2_zha.hpp` (97), `inkling2.hpp`, `inkling2.cpp` (2958), `engine.cpp`, `bell.cuh`, `docs/INKLING_ZHA.md`,
`CONTRACTS.md`. Every claim below carries `file:line`.

Symptom under audit: 100K-token prompt works, 250K-token prompt dies with
`the doorbell: an illegal memory access was encountered` on an RTX 3070 Ti Laptop (sm_86, 8 GB, Windows 11,
31 GB RAM). The PR author measured Linux + RTX 4060 (sm_89) only (`docs/INKLING_ZHA.md`, "Measured" table).

---

## 0. What "the doorbell: an illegal memory access" actually tells us

The string is not raised by the doorbell.

* `bell_serve()` records an event on the main stream, then polls it:
  `engine.cpp:5744` `ck(cudaEventRecord((cudaEvent_t) ev_bell_, cs(st_)), "the doorbell")`,
  `engine.cpp:5770` `const cudaError_t q = cudaEventQuery((cudaEvent_t) ev_bell_);`,
  `engine.cpp:5772` `if (q != cudaErrorNotReady) ck(q, "the doorbell");`.
* `ck()` formats `<context>: <cudaGetErrorString>` (`engine.cpp:542` for `cu_ck`; the CUDA `ck` is used the same way).

So the message means: **a sticky asynchronous CUDA error was first observed at a `cudaEventQuery` inside
`bell_serve()`**. Any kernel launched earlier on `st_` (or any stream ordered into it) can be the faulting one.
`bell_serve()` is simply the first host-side CUDA call after a token's launches that inspects the stream
(this is exactly why the comment at `engine.cpp:5740` exists). **The doorbell is a reporter, not a suspect.**

One consequence worth stating up front: an "illegal memory access" that is *deterministic at 250K and absent at
100K* must come from an address that is only produced at 250K - either an index that overruns with the chunk count,
or a buffer that only exists / is only that small above some threshold.

---

## 1. Suspect 1 - signed 32-bit byte-offset overflow (233,016 tokens) - **RULED OUT**

The hypothesis was: `INT32_MAX / 9216 = 233,016`, `9216` B/token = 8 layers x 1152 B, so a 32-bit byte offset
would wrap between 100K and 250K, and MSVC's LLP64 makes `long` 32-bit.

**It is not supported by the code. There is no 32-bit byte offset anywhere in the ZHA path.**

1. **No bare `long` exists in any of the three files.** `grep` for `long` minus `long long` over
   `inkling2_zha.cu`, `inkling2_zha.hpp`, `inkling2.cpp` returns only comment text
   (`inkling2.cpp:1937`, `inkling2.cpp:2754`). The 64-bit type used throughout is `long long` / `int64_t` /
   `size_t`, which are 64-bit on MSVC x64. The LLP64 trap is absent because the code never uses `long`.
2. Every leaf/ring/stage/pool/summary address is computed in `size_t` or `long long` *before* it is used:
   * `inkling2_zha.cu:75` `const size_t at = (size_t) k * s.row + (s.headed ? (size_t) g * kZhaDim : 0) + 4 * lane;`
     (`k` is `long long`, `s.row` is `long long`).
   * `inkling2_zha.cu:253` `codes + (size_t) row * (n / 2) + 16 * b` (`row` is `long long`, `inkling2_zha.cu:251-252`).
   * `inkling2_zha.cu:264-265,274-276` `q4_to_q8_kernel`: `(size_t)(from + r) * (n / 2)`, `(size_t) row * n`.
   * `inkling2_zha.cu:463-464` `zha_gather_kernel`: `(size_t) ((long long) c * C + j) * leaves.row + ...`.
   * `inkling2_zha.cu:893-895,942-944` `zha_exact_dec_kernel`: `(size_t) slot * C + ...`, `pool.ks + kk * 4`.
   * `inkling2_zha.cu:1147` `zha_exact_dec_group_kernel`: `((size_t) slot * C + kk) * kZhaDim`.
   * `inkling2_zha.cu:2026-2027` `zha_fill_q4_kernel`: `(size_t) ((long long) c * 64 + j) * leaves.row`.
   * `inkling2_zha.cu:273` `const long long row = ring > 0 ? (to + r) % ring : to + r;`
3. Every `int` that exists is a **chunk index, head index or count**, never a byte offset, and its range is
   `max_chunks <= 16,384` at a 1M-token context (`inkling2.cpp:2637`), i.e. five orders of magnitude below 2^31:
   `inkling2_zha.cu:1519-1520` `c_ring`, `c_end`; `842, 1059` `rc0`, `last`; `2138` `last`; `99` `zq_cap`.
   The only `int` products with `pos` are divisions: `(int) (own / C)` (`842, 1059, 2138`).
4. The host does the same: `inkling2.cpp:2533-2536` `(size_t) first * codes`, `(size_t) n * codes`;
   `2563-2567` the same on load; `2519` `n * 2 * (zha_leaf_codes() + zha_leaf_scales())` with `size_t n`;
   `2649-2678` every allocation size casts to `size_t` first.
5. The largest single expression in the hot loops is the summary row index, `(size_t) g * zq_cap(...) * 4 + r`
   (`inkling2_zha.cu:499`), max 131,071 at `cap = 4096`; and the byte form `row * 4` as a `uint16_t` index
   (`inkling2_zha.cu:501`) - not near 2^31.
6. Arithmetic check of the hypothesis itself: 9216 B/token x 250,000 = 2.30 GB = 0x89544000, i.e. the *whole*
   pinned leaf set at 250K is barely past 2^31. No single index in the code walks the 8 slots' leaves
   cumulatively; each slot owns its own 288 MiB buffer (`inkling2.cpp:2656-2659`), addressed from 0
   (`zha_attention` passes `S.kc` etc., `inkling2.cpp:2909-2913`). The 233,016 boundary has no counterpart in
   the code.

**Verdict: RULED OUT.** The overrun would have to be somewhere else entirely (a 32-bit offset in `inkling2.cu`,
`engine.cpp` or the server), not in the ZHA files.

Minor, real, and unrelated: `zha_build()` is given `n_ring = max_context + 1` for the leaves
(`inkling2.cpp:2933`) while the leaves hold exactly `max_context` rows (`inkling2.cpp:2650,2656`). It cannot
overrun today because the caller passes `c1 = pos_/C` and `pos_ <= max_context`, so the largest key is
`max_context-1` when `max_context % 64 == 0`. It is still an off-by-one waiting for a caller that passes
`c1 = max_context/C` with `max_context % 64 != 0`. Fix: pass `opt_.max_context`, not `+ 1`.

---

## 2. Suspect 2 - unchecked `cudaHostAlloc` / the WDDM pinned cap - **RULED OUT as "unchecked"; UNCERTAIN as capacity**

1. **There is exactly one `cudaHostAlloc` in the tree, and it is checked.**
   `inkling2.cpp:2651-2654`:
   `const auto host = [&](size_t bytes) { ... ck(cudaHostAlloc(&p, bytes, cudaHostAllocMapped | cudaHostAllocPortable), "the index's leaves (pinned RAM)"); return p; };`
   Every leaf buffer goes through it (`inkling2.cpp:2656-2659`). A failure throws
   `the index's leaves (pinned RAM): out of memory` - a clean message, at **load** time, not at 250K tokens.
   The generic pinned allocator is also checked, with 4 retries: `engine.cpp:995-1007` (loop) and
   `engine.cpp:1007` `ck(e, why.c_str())`, `engine.cpp:1008`.
2. **Nothing aliases a mapped pointer.** The ring, pool, staging, summaries, cmap/glist/count are all `dmalloc`
   (device memory): `inkling2.cpp:2660-2663` (ring), `2664-2679` (pool + maps), `2687` (refs), `2719-2747`
   (summaries), `2794-2820` (scratch). Only the leaves are pinned, and they are only ever read by kernels
   through the same pointer the host got (UVA). No `cudaHostGetDevicePointer`, no `cudaHostRegister`.
3. **Capacity arithmetic at 250K** (max_context 262,144, `n_kv_ = 8`, `head_dim_ = 128`): per full slot
   `rows*codes/2 = 262144*512 = 128 MiB` for kc, `16 MiB` for ks, `128 MiB` for vc, `16 MiB` for vs
   (`inkling2.cpp:2649,2656-2659`) = **288 MiB/slot; 8 full slots = 2.25 GiB pinned**. At a 1M-token
   `--max-context` it is 9.0 GiB (the doc's own table, `docs/INKLING_ZHA.md`). Both sit under the ~15.5 GB
   WDDM pinned budget quoted in the brief, and only the 1M figure is anywhere near it - and that would fail at
   load with the message above.
4. `zha_recap()`/`zha_room()` growth is bounded by `zha_max_chunks_` (`inkling2.cpp:2769`,
   `std::min(zha_max_chunks_, cap*2)`) and its allocation failure is checked (`inkling2.cpp:2722-2726`,
   `throw "no VRAM for the index's summaries"`), as is the shrink path (`2710-2718`).

**Verdict: the named mechanism (an unchecked pin, or a pin growing past the cap at 250K) is RULED OUT.**
The 250K leaves are 2.25 GiB, allocated once per slot at load, all checked. What remains *uncertain* is the
Windows video-memory budget (not the pinned-RAM budget) - see section 4, cause R1, which is a different
resource from the one this suspect names.

---

## 3. Suspect 3 - sm_86 vs sm_89, shared memory, PTX - **RULED OUT**

1. Every architecture guard is `< 750` or `< 800`; there is no reference to 89/890 anywhere in the file
   (`grep -n "89"` finds only bit patterns and comment text):
   * `inkling2_zha.cu:1337-1341` `#if defined(__CUDA_ARCH__) && __CUDA_ARCH__ < 750` -> `ZHA_MMA 0`.
   * `inkling2_zha.cu:1345` `#if defined(__CUDA_ARCH__) && __CUDA_ARCH__ < 800` selects
     `mma.sync.aligned.m16n8k8` (Turing) vs `m16n8k16` (Ampere+).
   * `inkling2_zha.cu:1389-1396` `cp.async` only for `>= 800`, else plain `uint4`/`uint2` copies.
   * `inkling2_zha.cu:1400-1403,1407-1410` `cp.async.commit_group` / `wait_group` only for `>= 800`.
   So sm_86 and sm_89 take byte-identical instruction paths. `mma.sync.m16n8k16` and `ldmatrix` are sm_80+
   (both cards); `__nanosleep` is sm_70+ (`bell.cuh:39-41`).
2. **Shared memory fits sm_86 with room to spare.** sm_86 and sm_89 both expose 100 KB/SM and 99 KB/block
   opt-in. The largest kernel is `zha_exact_kernel`:
   * static: `ks[64][136]` 17,408 B + `vs[64][136]` 17,408 B (`inkling2_zha.cu:1488-1489`), `want[32]` 128 B
     and `lst[1024]` 4,096 B (`1490-1491`), `nlst` 4 B -> **39,044 B**.
   * dynamic: `2 * kZhaRaw = 2*(2*(64*128 + 64*4*2)) = 34,816 B` (`inkling2_zha.cu:1386,1492,2472`).
   * total **73,860 B < 99 KB**. The opt-in is set before the launch (`inkling2_zha.cu:2467-2471`), so the
     driver accepts it on both parts.
   Next largest: `zha_score_kernel` 33,024 B, `zha_select_tile3_kernel` 5,640 B + `max_chunks*4`,
   `zha_pick_select_dec_kernel` 4,360 B + `max_chunks*4` (15,744 B at `max_chunks = 4096`) - all far under 48 KB
   except where the attribute is set (`inkling2_zha.cu:2293-2296,2391-2395,2416-2420`).
3. Nothing in the file is Ada-only: no `cp.async.bulk`, no `wgmma`, no `sm_90` PTX, no `__CUDA_ARCH__ == 890`.

**Verdict: RULED OUT.** The only real sm_86/sm_89 difference here is speed (1 block/SM at 74 KB of shared
memory on both), not correctness.

---

## 4. What actually differs between a 100K and a 250K prompt in this code

Because `zha_max_chunks_` is derived from `--max-context`, not from the prompt length
(`inkling2.cpp:2637`), a 250K prompt on a 250K-configured server changes only two things:

| driver | 100K | 250K | where |
|---|---|---|---|
| summaries' room `cap` (chunks/KV head) | 2,048 | 4,096 | `inkling2.cpp:2757-2770`, `2691` |
| summaries VRAM, 8 slots | 77.6 MB | 155 MB | `inkling2.cpp:2705-2708` |
| **KEEP staging mapped** | **1 KV head** | **8 KV heads** | `inkling2.hpp:306,311` |
| staging bytes mapped | 36 MB (288/8) | 288 MB | `inkling2.cpp:2797-2804, 2836-2842` |
| total ZHA VRAM, rough | ~0.78 GB | ~1.12 GB | 74+338+57+272 vs 148+338+57+524 MiB |

**`zkeep_from_ = 131072` (`inkling2.hpp:306`) is the only constant in the code base between 100,000 and
250,000**, and it is a hard switch: from that position on, `prompt_begins()` calls
`zha_widen(true)` (`inkling2.hpp:311`), which sets `heads = n_kv_` and asks `vmm_map` for
`zfull_[i]/zw_.heads*heads` = the **whole** staging reservation (`inkling2.cpp:2836,2840,2864`).

`zfull_[3..6]` for `max_chunks = 4096` is `2*(8*4096*64*64) + 2*(8*4096*64*8) = 301,989,888 B = 288 MiB`
(`inkling2.cpp:2797-2804`); at `--max-context 1048576` (`max_chunks = 16384`) it is **1.125 GiB**. One KV head's
worth is 1/8 of that. So the KEEP switch adds **252 MiB at a 256K server and ~1 GiB at a 1M server**, on top of
the summaries' growth, exactly at 131,072 tokens.

That VRAM is taken from the expert cache through `shrink_cache()` - `inkling2.cpp:2710-2718` (summaries) and
`zha_widen` -> `shrink_cache` (`inkling2.cpp:2856-2861`); `shrink_cache` itself is `engine.cpp:1796-1854`,
unmapping the arena at `engine.cpp:1854`. This is the code path the engine's own comment describes as the
Windows hazard: *"a process that is over it has memory moved out to system RAM (150 MiB over: 2.4 GB moved,
decode at 6 tokens/s)"* (`engine.cpp:1137-1143`), with the pool sized to the Windows budget in
`vpool_claim_to_budget()` (`engine.cpp:1144-1166`).

### The sting: KEEP can never engage for this model, so those 252 MiB buy nothing

`keep` requires the **same slot** to be called twice in a row at the same position:

```
inkling2.cpp:2951  const bool keep = n >= kStageRows && zw_owner_ == &S && zw_next_ == pos_;
inkling2.cpp:2954  zw_owner_ = &S;
inkling2.cpp:2955  zw_next_ = n >= kStageRows ? pos_ + n : -1;
```

`zha_attention()` runs once per full layer inside the per-layer attention call
(`inkling2.cpp:1904-1908`, `ZSlot& S = zs_[slot_of(il, pass_of(il))]` at `2895`). Inkling 2 Mini has **8**
full-attention runs (`docs/INKLING_ZHA.md`, "the 8 that look at the whole context"), each with its own slot, so
consecutive calls always pass a *different* `S`: layer 0 sets `zw_owner_ = &zs_[0]`, layer 1 then fails
`zw_owner_ == &S`. `keep` is therefore false for every call of every read, and
`inkling2_zha.cu:2261` (`if (!cached && (!kept_stage || !keep))`) resets all 8 heads' `cmap`/`count` on every
call anyway. The 8x staging is mapped (`zkeep_now_ = 8`, `inkling2.cpp:2874`, `2948`) and never used as a
persistent cache.

So at 250K the index holds 252 MiB (or 1 GiB at 1M) of VRAM for a mechanism that is dead code for this model,
and it starts doing so precisely at 131,072 tokens.

---

## 5. Root cause, ranked

### R1 - *most likely*: VRAM over-commit at the 131,072-token KEEP switch, surfacing as a driver-level fault on Windows/WDDM. **UNCERTAIN (medium-low)**

Evidence: `inkling2.hpp:306,311`; `inkling2.cpp:2836,2840,2864,2797-2804`; `2710-2718`;
`engine.cpp:1137-1143,1144-1166,1796-1854`; reporter `engine.cpp:5770-5772`.

Why it fits: it is the only code threshold between the working and failing prompt sizes; it is a VRAM (not
pinned-RAM) effect, and Windows/WDDM is the one platform where exceeding the video-memory budget does *not*
produce a clean `cudaMalloc` failure (the budget is soft and the driver pages VRAM to system RAM -
`engine.cpp:1137-1143`), so the first hard symptom is a fault inside whatever runs next, reported at the
doorbell. Linux (the author's platform) returns `cudaErrorMemoryAllocation` from `vmm_map`/`cuMemCreate`
(`engine.cpp:1241-1244`) and the code takes its 1-head fallback (`inkling2.cpp:2865-2872`) instead.

Why I am not certain: the fallback at `inkling2.cpp:2865-2872` is *consistent* (I checked `vmm_map`'s
`while (m.mapped < bytes)` at `engine.cpp:1229` - mapping a smaller size never shrinks an existing mapping, and
`zkeep_now_` always follows `mapped_heads`), so a *failed* map yields a clean throw, not a fault. R1 therefore
needs the "VRAM silently over-committed by WDDM, then faulted" variant, which I cannot prove from source. It also
requires `vmm_ == true` (`inkling2.cpp:2690,2779`): if VMM is unavailable on this Windows driver, `zlend_` is
false, `zha_widen` is never called, and this whole difference disappears - in which case R1 is void and the fault
must be outside the index.

### R2 - *certain defect, wrong shape for this repro*: the ≤4-row path writes `pick` past the end of `wk.score`. **CONFIRMED (static), but it does not explain 100K-vs-250K**

`zha_scratch()` sizes the score buffer for `per + 1` head-planes: `zfull_[0] = (size_t)(per+1)*hs*sizeof(float)`
(`inkling2.cpp:2801`, with `hs = rows_*zha_max_chunks_`, `2790`). But the few-token path places `pick` after
**all `n_head` heads'** scores:

```
inkling2_zha.cu:2374   float* pick = few ? wk.score + (size_t) n_head * hs : wk.score + (size_t) per * hs;
```

and `zha_pick_kernel` then writes `pick[0..hs)` and adds `blockIdx.y*head_stride` (`inkling2_zha.cu:291`), and
`zha_score_few_kernel` writes `score[(g*per+p)*hs + t*max_chunks + c]` (`inkling2_zha.cu:1816`) i.e. up to
`n_head*hs`. Requirement is `(n_head+1)*hs` floats; the buffer is `(per+1)*hs` where `per = n_head/kv_heads`
(3 here, `n_head = 24`) - a **6.25x** underestimate. It does not fault today only because `hs` in the buffer is
built from `rows_` while `hs` at use is built from the call's `rows` (`inkling2_zha.cu:2271`), so the buffer
survives while `(n_head+1)*rows <= (per+1)*rows_`, i.e. while `rows <= rows_/6.25`. With `--prompt-batch 2048`
that holds easily; with `--prompt-batch <= 23` a 4-row step writes past the end of `wk.S` by
`((n_head+1)*rows - (per+1)*rows_)*max_chunks*4` bytes (131 KB at `rows=4`, `rows_=23`, `max_chunks=4096`;
344 KB at `rows=1`, `rows_=1`) - beyond a `vmm_reserve`d region that is only `zfull_[7]` long
(`inkling2.cpp:2782-2783,2838,2864`), which is exactly an "illegal memory access" on the next kernel. The same 8x
mis-sizing affects the `!dec` cached path (`inkling2_zha.cu:2304,2331-2334`) and `zha_attend_kernel`'s
`score += blockIdx.y*head_stride` (`inkling2_zha.cu:2118`).

Why it is probably not *this* crash: it is triggered by a step of 2-4 rows (`few = rows <= 4`,
`inkling2_zha.cu:2276`) or by a 1-row step with `STRATA_INK_ZHA_POOL=0` (`cached` false, `inkling2_zha.cu:2260`).
A prompt read is cut into `rows_`-sized calls (`engine.cpp:8312-8318`), so only the **last** call of a read can
be 2-4 rows - a 3-in-2048 coincidence, not a 100K/250K boundary. **Unless `--prompt-batch <= 4`**: then *every*
call takes the few path and the overrun is deterministic - 1.37 MB per call at `rows_ = 4`, `max_chunks = 4096`
(0.54 MB at `max_chunks = 1600`, i.e. a 100K `--max-context`) - and whether that faults depends on what follows
the mapping in the GPU's address space, which itself changes with `--max-context`. That is a plausible way for
"100K works, 250K crashes" to come out of R2, but it needs that flag value, which I could not read. It is still
a real OOB and must be fixed either way.

### R3 - the dec-path pool slot if `STRATA_INK_ZHA_MAX > STRATA_INK_ZHA_POOL - 1`. **CONFIRMED (static), guarded by `cached`**

`zha_lookup_kernel` pushes every selected-but-unpooled chunk into `aux` with `if (i < P)` (`inkling2_zha.cu:1948-1949`).
A chunk that finds no place keeps the *union* slot in `cmap` (a positive `g*max_chunks + i`, written at
`inkling2_zha.cu:449`), because `zha_step_reset_kernel` only cleared it to `-1`
(`inkling2_zha.cu:2052-2053`) and the union overwrote that. `zha_exact_dec_kernel` then reads
`slot = cmap[c] & ~kZhaMiss` (`859`, `1084`) and indexes `pool.kc + (slot*C + k)*128` (`893-895`) - i.e. up to
`(g*max_chunks)*C*128` bytes into a pool sized `n_kv_*P*C*128` (`inkling2.cpp:2666-2671`): a ~64x overrun.
It is prevented only by `cached` requiring `1 + min(max_sel, max_chunks) <= cache->P`
(`inkling2_zha.cu:2260`). Any user who sets `STRATA_INK_ZHA_MAX` near or above `STRATA_INK_ZHA_POOL` gets a
wild read on the first answer token. Worth a hard `need(max_sel + 1 <= pool)` in `zha_load()` (`inkling2.cpp:2634`).

### R4 - TDR / a bell-spinning kernel meeting a blocking sync. **UNCERTAIN (low)**

Every ZHA path that grows VRAM synchronises the main stream: `inkling2.cpp:2709` (`zha_recap`), `2847`
(`zha_widen`), `2881` (`zha_narrow`), plus `shrink_cache`'s two `cudaStreamSynchronize(cs(st_))`
(`engine.cpp:1806,1853`). If a doorbell kernel were in flight on `st_` at that moment, the card would spin in
`bell_wait()` (`bell.cuh:46-47`) while the host waits for the same stream - a deadlock that WDDM's ~2 s TDR
would break by killing the context, which then reports as a sticky error. It does not apply to a *prompt* read
(the doorbell is gated to `n < kStageRows`, `engine.cpp:5597,5723`), so it could only explain a crash in
generation, and it would more likely say "the launch timed out and was terminated". Kept on the list because it
is Windows-only and would explain why Linux never saw it.

**Bottom line:** I did not find a context-size-dependent out-of-bounds in the ZHA kernels, and I say so plainly -
the int32 hypothesis in the brief is not supported. The one thing in this code that changes hard at 131,072
tokens is the KEEP staging mapping, and it is provably useless for a model with more than one full layer.
That is the first thing to remove and re-measure.

---

## 6. Minimal fix proposals (NOT applied)

### Fix 1 - stop mapping 8x staging for a KEEP that cannot happen (tests R1, 1 line)

`engine/src/poly/inkling2.hpp:311`

```diff
-        if (zlend_) zha_widen(std::max<int64_t>(pos_, read_end_) >= zkeep_from_);
+        // KEEP needs the same slot called twice running (inkling2.cpp:2951); with 8 full layers the calls
+        // alternate slots, so mapping every KV head's staging only costs VRAM (288 MiB at max_chunks 4096).
+        if (zlend_) zha_widen(false);
```

Effect: the staging stays at one KV head (`zfull_[i]/zw_.heads`, `inkling2.cpp:2840`), `zkeep_now_ = 1`
(`2874`), `kept_stage` is false in `zha_attend` (`inkling2_zha.cu:2256`) and the per-group reset at
`inkling2_zha.cu:2261-2266` runs exactly as it does today (it already does, because `keep` is false). No change
of results; 252 MiB less VRAM at 250K (1 GiB at 1M). If the crash disappears, R1 is confirmed and the proper
fix is to make the KEEP predicate (`zkeep_from_` + the `zw_owner_` test) computed in one place.

### Fix 2 - make the scratch assumption explicit and fatal instead of silent (defence in depth, 2 lines)

`engine/src/poly/inkling2_zha.cu`, at the top of `zha_attend()` (after line 2271 where `hs` is computed):

```diff
     const size_t hs = (size_t) rows * max_chunks;   // a head's scores
+    if ((size_t) (n_head + 1) * hs > wk.s_floats)
+        throw std::logic_error("ink::zha_attend: rows above the scratch's layout (rows_ vs rows)");
```

This converts any future `rows > rows_` (or a small `--prompt-batch`) into a message instead of a wild write.
It is a no-op at `rows == rows_`.

### Fix 3 - give `pick` its own room at the top of the scratch (fixes R2; 3 lines)

`engine/src/poly/inkling2_zha.cu:2374`. `wk.S` is already used as the "part" buffer from offset 0 in the `few`
path (`2483`), so `pick` must not be placed in the middle of it; put it at the end and reserve it there:

```diff
-        float* pick = few ? wk.score + (size_t) n_head * hs : wk.score + (size_t) per * hs;
+        float* pick = few ? wk.S + wk.s_floats - hs : wk.score + (size_t) per * hs;
```

`engine/src/poly/inkling2.cpp:2780`, add one head-plane to the reservation (note `hs` is declared 10 lines
further down at `2790`, so spell it out or hoist the declaration):

```diff
     const size_t need = (size_t) per * sub * extent + 65536 + (sub / 64 + 1) * (size_t) zha_max_chunks_ +
-                        sub * per * 9 * (head_dim_ + 2) + (size_t) n_head_ * 128 * (head_dim_ + 2);
+                        sub * per * 9 * (head_dim_ + 2) + (size_t) n_head_ * 128 * (head_dim_ + 2) +
+                        sub * zha_max_chunks_;
```

`engine/src/poly/inkling2_zha.cu:2457`, keep the part region clear of it:

```diff
-            if ((size_t) (part - wk.S) + (size_t) rows * per * psegs * (kZhaDim + 2) > wk.s_floats)
+            if ((size_t) (part - wk.S) + (size_t) rows * per * psegs * (kZhaDim + 2) > wk.s_floats - hs)
```

Then `pick` is exactly `hs` floats at the top, for any `rows`, with no dependence on `rows_`. The same
`n_head*hs` expression at `inkling2_zha.cu:2304` (the `!dec` cached path) is unreachable with `per == 3`
(`2260,2279`) but should get the same treatment if the model or `kSmem` ever changes.

### Fix 4 - guard the env combination behind R3 (1 line)

`engine/src/poly/inkling2.cpp:2634`:

```diff
-    need(zha_.budget > 0.f && zha_.budget <= 1.f && zha_.max_sel >= 1 && zha_pool_ >= 0,
+    need(zha_.budget > 0.f && zha_.budget <= 1.f && zha_.max_sel >= 1 && zha_pool_ >= 0 &&
+             (zha_pool_ == 0 || zha_.max_sel + 1 <= zha_pool_),
          "STRATA_INK_ZHA: _BUDGET in (0, 1], _MAX 1 or more, _POOL 0 or more");
```

### Fix 5 - the leaves' off-by-one ring length (1 line)

`engine/src/poly/inkling2.cpp:2933`, `(int64_t) opt_.max_context + 1` -> `(int64_t) opt_.max_context`.

---

## 7. Confirmation plan for whoever holds the GPU lock

Run in this order, one variable at a time, with the same 250K prompt (all are cheap; none changes results):

1. **Falsify R1 first.** Apply Fix 1 and re-run the 250K prompt. Crash gone -> R1 confirmed. Still crashes ->
   R1 is out and the index's VRAM is not the trigger; go to 2.
2. **Remove the index's VRAM entirely as a variable:** `STRATA_INK_ZHA_POOL=0` (drops 338 MiB of pool,
   `inkling2.cpp:2664-2679`) plus Fix 1. Still crashes -> the index's VRAM footprint is not the trigger.
3. **Freeze the summaries' room:** `STRATA_FREEZE_EXPERTS=1` (which clears `zgrow_`, `inkling2.cpp:2690`, so
   `zcap0_ = zha_max_chunks_` at `2691` and the summaries never grow mid-read), with the same `--max-context`
   the failing run used.
4. **Then, and only then, look outside the index.** If 1-3 all fail, the fault is in a kernel the index merely
   runs beside: the doorbell/expert path (`engine.cpp:5742-5779`), the VMM unmap-vs-async-copy hazard that
   `engine.cpp:1014-1024` documents, or `inkling2.cu`'s `store_q8`/`attend`. Capture the first failing launch
   with `CUDA_LAUNCH_BLOCKING=1` (the message will then name the real kernel's API context instead of
   "the doorbell") and with `cuda-gdb`/`compute-sanitizer --tool memcheck` on the 250K prompt.
5. Record for the report: the exact `strata-poly` command line (`--max-context`, `--prompt-batch`, `--kv`), and
   whether VMM is on (`zlend_`, `inkling2.cpp:2779`) - i.e. whether the KEEP cliff applies at all.

A one-line diagnostic that needs no source change and identifies the cliff directly: run the same prompt at
131,000 and at 131,200 tokens. A crash that appears between those two numbers is the `zkeep_from_` switch
(`inkling2.hpp:306`) and nothing else.

---

## 8. Other confirmed static findings (not the crash, worth fixing)

| # | what | where | note |
|---|---|---|---|
| a | `pick`/absolute-head mis-sizing (6.25x) | `inkling2_zha.cu:2374,2304,2331,2118` vs `inkling2.cpp:2801` | R2; safe only while `rows_ >= 6.25*rows` |
| b | pool slot can be a union slot (64x read) | `inkling2_zha.cu:449,1948,859,1084,893` | R3; guarded only by `cached` (`2260`) |
| c | leaves' ring length `max_context+1` | `inkling2.cpp:2933` | off-by-one, latent |
| d | `a[0]` hand updated by whichever thread owns the last miss | `inkling2_zha.cu:2012`, `1973` | correctness only, no OOB |
| e | `static` side stream/events/`attr` flags are process-wide, not per engine instance | `inkling2_zha.cu:2339-2347,2292,2391,2416,2467` | fine for one sequence (`inkling2.cpp:341`), a hazard if that ever changes |
| f | `zha_room_all()`'s whole-room jump is keyed on `read_rows_` | `inkling2.cpp:2759-2760` | with `--prompt-batch 2048` the summaries jump straight to `max_chunks` at the first read, taking the whole growth out of the expert cache in one `shrink_cache` (`2710-2718`) |

---

## 9. What this audit did not do

* No GPU command, no `nvidia-smi`, no build, no server start/stop, no model run (RESOURCE_RULES.md, phase 1).
* I could not read the exact serving command line (no `strata-poly` process was running and no start script on
  D:\PolyStrata carries the flags), so `--max-context`, `--prompt-batch` and the env
  (`STRATA_INK_ZHA_*`) are **unknown**; R1's size numbers are given for 256K and 1M so they can be re-read
  against the real one. If the server runs with `--prompt-batch <= 4`, R2 becomes the prime suspect instead of
  R1: every prompt call then takes the few-token path and writes 1.37 MB past `wk.S` per call at a 256K
  `--max-context` (0.54 MB at 131K), which is a hard fault as soon as the bytes after the mapping are unmapped.
* I could not determine `vmm_` on this Windows driver from source; if it is false, `zlend_` is false, and both
  R1 and the entire prompt-buffer mapping path are void.
* Line numbers: `inkling2_zha.cu` and `inkling2_zha.hpp` are the 05:44:18 revision (SHA-256
  `8b76a0bc…91dd` / `f33f4c92…834c`), unchanged during this audit. `inkling2.cpp` was edited by another worker
  while I wrote this (09:45:25, 156,235 B, LoopCD); its 6 hunks all sit at or before old line 2,239, so the ZHA
  block is byte-identical but every citation into it is **+17 lines** against the 05:44 revision (the earlier
  `zha_attention` call sites are +13, line 341 is +5). All `inkling2.cpp` numbers above are the 09:45:25 file.
  Re-check them if it is edited again.

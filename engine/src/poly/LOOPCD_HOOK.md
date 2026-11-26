# LoopCD integration note — where the hook goes in `inkling2.cpp`

> **Superseded in part by [LOOPCD.md](LOOPCD.md).** §7 below says the adaptive form needs a second coda; it does not.
> The reference coda runs on the *saved first-pass state* (`loopcd_ref_`), before the real coda, and the scores come
> from that one extra coda plus the LM head — one coda a call, no core pass. LOOPCD.md has the implemented design,
> the cache-safety argument and the commands.


For `src/poly/loopcd.hpp` / `src/poly/loopcd.cu` (this directory). This note only *describes* the patch: nothing in
`inkling2.cpp`, `inkling2.hpp`, `engine.cpp` or the cmake lists was edited.

Line numbers are `engine/src/poly/inkling2.cpp` @ the tree as found (2941 lines / 154925 bytes, `D:\PolyStrata-zha`,
`git status` shows it `M` against HEAD — that edit is not this work's), and `inkling2.hpp` where named. Verified by
reading the file, not from memory. If that file changes, re-check every line below before applying: the anchors are
the identifiers (`core_start_`, `next_layer`, `bank_out_`, `loop_restart`), not the numbers.

---

## 1. What the loop actually is here

There is no `for (pass ...)` loop. The pass loop is the layer iterator: after the core's last layer,
`Inkling2::next_layer()` sends the walk back to the core's first layer with `++pass_`, and after the last pass it
returns `il + 1`, which is the first coda layer.

| What | Where |
| --- | --- |
| `core_start_`, `core_end_`, `n_pass_` read from `loop.start` / `loop.end` / `loop.count` | 207–209 |
| Bounds checked (`n_pass_` 2..8, core aligned to `blk_`, at most two blocks of core) | 213–216 |
| `pass_of(il)` — `pass_` inside the core, 0 outside | `inkling2.hpp:128` |
| `visit_of(il, pass)` — 0..47 for Inkling 2 Mini | `inkling2.hpp:169–172` |
| **The pass loop** — `next_layer()`: `if (pass_ + 1 < n_pass_) { ++pass_; return core_start_; }`, else `pass_ = 0; return il + 1;` | **2310–2319** (body 2311–2318) |
| Engine drives it (`il = next_layer(il)`) for prompt, decode, step and read paths | `engine.cpp:7451, 7521, 7708, 7847, 8649, 8680` |

The residual streams, per `inkling2.hpp:322–324`:

* `r_` — the live residual stream; the layer under way accumulates its attention and experts into it (2142, 2275,
  2305, and `acc = r_` at 2128 / 2265).
* `bl_[0..3]` (`kBlocks = 4`, `inkling2.hpp:91`) — the stream **each block started from**. `bl_[il/blk_]` is written
  from the *old* `r_` when layer `il` is a block's first layer (`keep` = 2059–2066, 2130–2132, 2139).
* `bank_`, `bank_out_` — the previous pass's second-block stream and output, used to restart the core and to feed the
  loop controllers' messages.

### The pass restart (1632–1649) — this is where "pass 1's state" already exists for free

```cpp
1634:    const int core_block = core_start_ / blk_;
1635:    const int n_bank = (core_end_ - core_start_) / blk_ - 1;
1636:    if ((part & 1) && il == core_start_ && pass_ > 0) {
1637:        if (n_bank > 0) copy_rows(bl_[core_block + 1], bank_, n);   // save: core's 2nd block start
1638:        copy_rows(r_, bank_out_, n);                                // save: this pass's OUTPUT
1639:        copy_rows(bl_[core_block], r_, n);                          // restore: the prelude's output
```

`copy_rows(from, to, n)` is 1103–1110 (D2D on `cs(st_)`), so the three lines read: *save* the pass's last block start
into `bank_`, *save* `r_` (the pass's output) into `bank_out_`, then *restore* `r_` from `bl_[core_block]` — the
prelude's output, which is never overwritten on a later pass (`mode == 2` at 2059–2060 / 2130–2131 / 2139 skips the
`keep` write when `il == core_start_ && looped`).

**Consequence:** at the start of pass `p`, `bank_out_` holds the output of pass `p-1` and `bl_[core_block]` holds the
shared prelude output.

* With `n_pass_ == 2` the near-free hook needs **no buffer at all**: at the coda, `bank_out_` is still pass 1's output.
* With `n_pass_ == 3` (Inkling 2 Mini: 24 layers, 48 visits, core 6..17, 3 passes) `bank_out_` is overwritten at the
  start of pass 3, so a **dedicated buffer is required** for `ref_pass = 1`.

### Where the final pass's output goes

After `layer_tail(core_end_-1)` (`layer_tail` 2169–2172 → `tail_rows` 2174, which adds the experts' sum into `r_` at
2252–2254, 2274–2275 or 2305), `r_` **is** the final pass's residual state. `next_layer()` then sets `pass_ = 0`
(2316) and returns `il + 1 == core_end_`, the coda's first layer.

The coda reads that state through `streams_of()` (1113–1118: `bl_[0..blocks-1]` then `r_`):

* the coda's first layer mixes `streams_of((il-1)/blk_+1)` at 1663 → for `il = core_end_ = 18` that is
  `bl_[0], bl_[1], bl_[2], r_`;
* layer 18's head then writes `bl_[3]` from that `r_` (2138–2140);
* the final norm mixes `streams_of((n_layer_-1)/blk_+1)` at 2333 and norms into `h` (`output_rows` 2330–2335).

So the states of the final pass that reach the coda are exactly **`r_` and `bl_[2]`** (`bl_[(core_end_-1)/blk_]`);
`bl_[0]`, `bl_[1]` and `bank_`/`bank_out_` are the shared/prelude/bank streams and must not move.

---

## 2. Hook (a): save the reference pass's state after pass 0

Put it in the pass-restart block, **before** line 1639 restores the prelude's output. `n` is in scope here, which is
why this block is the right place: `next_layer(il)` (2310) has no row count.

```cpp
    if ((part & 1) && il == core_start_ && pass_ > 0) {
        // LoopCD: r_ is still the state the pass that just ended left.  Keep it when that pass is the reference.
        if (loopcd_.mode != LoopCdOpts::Off && pass_ == loopcd_.ref_pass && loopcd_.ref_pass < n_pass_)
            copy_rows(r_, loopcd_ref_, n);                 // ref_pass is 1-based; pass_ == 1 captures pass 0's output
        if (n_bank > 0) copy_rows(bl_[core_block + 1], bank_, n);
        copy_rows(r_, bank_out_, n);
        copy_rows(bl_[core_block], r_, n);
```

Why `pass_ == ref_pass`: this block runs at the **start** of pass `pass_`, and `r_` still holds the output of pass
`pass_ - 1`. So `pass_ == ref_pass` (1-based) snapshots exactly pass `ref_pass`'s output. With `ref_pass == 1` it
fires at the start of pass 2 — "after pass 0", before pass 1 runs.

Optional (the faithful variant, matching the llama.cpp patch's "cur **and** block states"): at the same moment
`bl_[2]` still holds the *reference* pass's block-2 start (it is written at layer 12, which runs after layer 6, and
is not rewritten until layer 12 of the next pass). Add

```cpp
        if (loopcd_.mode == LoopCdOpts::Hidden && pass_ == loopcd_.ref_pass && loopcd_.ref_pass < n_pass_)
            copy_rows(bl_[(core_end_ - 1) / blk_], loopcd_ref_block_, n);
```

`bl_[2]` is *not* the prelude (that is `bl_[core_block] = bl_[1]` for this model), so this does not break the
"prelude untouched" rule. Start parity with `r_` only; add `bl_[2]` as the second variant.

**Later passes do not disturb the snapshot:** `bank_`/`bank_out_` are re-saved at every restart (1637–1638), and
`bl_[2]` is rewritten inside each pass, but `loopcd_ref_` / `loopcd_ref_block_` are only written when
`pass_ == ref_pass`.

---

## 3. Hook (b): extrapolate the final state before the coda reads it

Same function (`head_part`), at the **coda's first layer**, before the attention mix at 1657–1669 — and before the
`looped` controller block at 1671–1685, which also reads `r_` through `in[]`.

```cpp
    // above 1651, "the attention's inputs: a mix of the streams so far"
    // LoopCD: the final pass's state, extrapolated away from the reference pass before anything of the coda reads it.
    if ((part & 1) && il == core_end_ && n_pass_ > 1 && loopcd_.mode == LoopCdOpts::Hidden &&
        loopcd_.ref_pass < n_pass_)
        loopcd_hidden(r_, loopcd_ref_, n * n_embd_, loopcd_.omega, st_);   // st_ is void* (engine.hpp:967)
```

Why this point is both correct and cheap:

* `il == core_end_` is reached **only** after the last pass (`next_layer` 2311–2316), and `pass_` is already 0 there,
  so this runs once per call.
* It is inside `(part & 1)` = the head's first half, which precedes the mix that consumes `r_` at 1663.
* `n` and `n_embd_` are in scope; no signature changes (`next_layer(int)` has no row count and is a virtual override,
  `inkling2.hpp:60` — do not widen it).
* `loopcd_hidden()` is a single launch on the same stream (`cs(st_)`), so it is ordered after the last core layer's
  tail and before the coda's mix with no event.

Optional `bl_[2]` variant: after the line above, `loopcd_hidden(bl_[(core_end_ - 1) / blk_], loopcd_ref_block_,
n * n_embd_, loopcd_.omega, st_);` — before 1663 reads it.

---

## 4. Mandatory: stop the tail fusing the coda's mix into the last core layer

`tail_rows()` fuses the next layer's attention mix into the current layer's tail (`ink_moe_conv_mix`, 2258–2271, and
the `n > 1` form 2233–2249). At the end of the **last** pass that fused mix computes layer 18's inputs from `r_`
*before* `next_layer()` runs, so a hook in `head_part(core_end_)` would see inputs already built from the
un-extrapolated state (and `attn_mixed_il_ == 18` would make 1658 skip the mix entirely).

Extend the existing guard at **2227** (CUDA path; the Metal twin is **2178**) and its use in `can_fuse_next`
(**2230–2231**):

```cpp
        // the loop restarts, or LoopCD ends it here and must see the final state unfused
        const bool loopcd_break = loopcd_.mode == LoopCdOpts::Hidden && il == core_end_ - 1 &&
                                  pass_ + 1 == n_pass_ && loopcd_.ref_pass < n_pass_;
        const bool loop_restart = (il == core_end_ - 1 && pass_ + 1 < n_pass_) || loopcd_break;
```

With that, the last core layer takes an unfused path and `r_` is final when the coda's own head runs: 2274–2275 when
the card left the experts' sum (`moe_left_`), else 2289–2293 for a token, 2296–2301 (few rows) or 2252–2254 (rows,
`moe_left_`), and 2303–2305 for a wide batch. Cost: one lost fusion per token, only when LoopCD is on. When
`mode == Off`, `loopcd_break` is false and every launch is exactly as before.

---

## 5. Buffers

| Buffer | Size | Where |
| --- | --- | --- |
| `float* loopcd_ref_` | `buf_rows_ * n_embd_` floats (same shape as `r_`) | allocate beside `bl_`/`bank_`/`bank_out_` in `assign_scratch()` 969–976; `fbuf(e)` with `e = n * n_embd_`, `n = buf_rows_` |
| `float* loopcd_ref_block_` (optional) | same | same |
| `LoopCdOpts loopcd_` | — | a member, set once in the constructor from `loopcd_from_env()` |

`carry_at()` (2440–2446) and `carried()` (2435–2438) name only `bl_[0..3]`, `bank_`, `bank_out_` and the DSpark taps:
**`loopcd_ref_` is deliberately not carried.** On a `--layer-split` run, `lo_`/`hi_` are per card (1549), so if the
coda lives on a different card than the core's last layer the extrapolation must run on the card that owns
`core_end_ - 1` before the hand-off — i.e. verify LoopCD on the single-card path first, and if split runs need it,
add the reference as a carried row (`carry_rows()` = `kBlocks + 2 + kDsTaps`, `inkling2.hpp:76`).

---

## 6. Bit-identity (the `CONTRACTS.md` §6 gate)

* `mode == Off` (or `STRATA_LOOPCD` unset): every hook above is behind `loopcd_.mode != Off` / `== Hidden`, so no
  copy, no launch, no buffer read. `loopcd_ref_` may still be *allocated*; allocation does not touch `r_`.
* `loopcd_hidden()` itself returns before launching for `w == 0`, null pointers or `n_floats <= 0` (loopcd.cu).
* `w > 0` only: `r_` (and optionally `bl_[2]`) differ, so the logits differ — that is the feature.
* `ref_pass >= n_pass_` (a mis-set `STRATA_LOOPCD_PASS`) leaves `loopcd_ref_` unwritten: the guard
  `loopcd_.ref_pass < n_pass_` in both hooks is what keeps that from reading garbage.

Suggested start-up line, in the style of the existing env lines (301–306):

```cpp
std::fprintf(stderr, "strata-poly: LoopCD %s (w %.3f, ref pass %d of %d)\n",
             loopcd_mode_name(loopcd_.mode), (double) loopcd_.omega, loopcd_.ref_pass, n_pass_);
```

and a warning when `loopcd_.mode != Off && loopcd_.ref_pass >= n_pass_ || n_pass_ < 2`.

---

## 7. ADAPTIVE mode: why it is not in this patch, and where it would land

`Adaptive` needs a **second coda** (extra visits) and a second head to get `z_b`, then
`z' = z + w * (z - z_b)`, `w = 0.5 * (1 - (p1 - p2))`.

What that costs here, concretely:

* `slots_` has one slot per layer plus `(n_pass_ - 1) * (core_end_ - core_start_)` for the core's repeats (311–314);
  the coda layers (18..23) have exactly **one** slot each, and `alloc_caches()` (944–966) sizes KV/rings from
  `slots_`. A reference coda needs another slot set for the coda layers, and `visit_of()` (`inkling2.hpp:169–172`)
  and the `48`-visit assumptions (the DSpark `target_layers` check at 362) must stay consistent.
* `w` is per token and depends on the final distribution's top two probabilities, so it must be computed after the
  vocab projection. That projection is **not** in `inkling2.cpp`: `output_rows()` (2330–2335) leaves the normed state
  and `finish_logits()` (2338–2341) only soft-caps; the GEMM is in the engine (`engine.cpp:7662–7664`, `8187–8191`,
  `8822–8824`). So adaptive belongs at the engine's head/sampler boundary (a second call to `output_rows` +
  `finish_logits` for `z_b`, then a blend of `logits_`/`wlogits_` before sampling), not in `head_part`.
* The blend itself is elementwise over the vocabulary and can reuse the same shape as `loopcd_hidden` (a future
  `loopcd_adaptive(float* z, const float* z_b, const float* probs, int n_vocab, int rows, void* stream)`, with `w`
  folded in on the host or in the kernel).

Hidden mode is the near-free step and is what these two hooks implement; adaptive is a separate, decode-costly patch.

---

## 8. Replay and record caveat

Heads and tails are replayed from per-`(layer, pass, rows)` graphs (`head_key` 2322–2324, `tail_key` 2326–2328;
`engine.cpp:7301`, `7314`), and the key includes `pass_of(il)` — so the pass-1 graph and the pass-3 graph are
different recordings and each hook is captured into the right one. Two things to keep true:

1. `loopcd_ref_` must be a **fixed** device address for a `L.fixed` layer (the `home_`-style buffers 971–976 are);
   otherwise the captured pointer goes stale.
2. Both hooks are host-side `mode` branches, evaluated at capture time; since the mode is fixed for the process this
   is fine — but do not make `mode` dynamic per token.

`next_layer()` (2310) is called on the host for every layer run, replayed or not, so if a host-side hook is preferred
over `head_part` for (b), it works — but it has no `n`, so the row count must be stashed (`loopcd_rows_ = n` in
`layer_tail`, 2169–2172) or obtained from the engine's call sites. `head_part` avoids that plumbing.

---

## 9. Build wiring (owner of the cmake lists, not this note)

Sources are listed explicitly, not globbed: add `src/poly/loopcd.cu` to the lists that already name
`src/poly/inkling2.cu` in `engine/cmake/strata_poly.cmake` — **line 200** (`strata-poly`) and the sibling lists at
209, 234, 246, 258 (`--layer-split`/tests variants). `loopcd.hpp` needs no entry (included by `inkling2.cpp`).

## 10. Verification order (deferred to the serialized GPU phase)

1. `STRATA_LOOPCD` unset: greedy parity + the 250K run, bit-identical (the §6 gate).
2. `STRATA_LOOPCD=hidden STRATA_LOOPCD_W=0`: bit-identical too (early return).
3. `hidden W=0.3..0.5`, `PASS=1`: logits differ; acceptance/ppl on a fixed prompt set, and the coda's first-layer
   input should equal `r_ + w*(r_ - r_pass1)` at the element level (dump both states once).
4. Only then try the `bl_[2]` variant and other `PASS` values.

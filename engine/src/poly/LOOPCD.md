# LoopCD — contrastive decoding over the looped core's passes

Status: implemented on branch `loopcd` (worktree `D:/PolyStrata-loopcd`), **compiled**, one short GPU sanity run
(see §7). No quality numbers: nothing here was measured for quality. Everything below says what the code does.

LoopCD contrasts the last pass of Inkling 2's looped core against an earlier pass. Three forms:

| mode | formula | where | cost |
| --- | --- | --- | --- |
| `hidden` | `s' = s_R + w · (s_R − s_1)` | on the core's residual state, before the coda reads it | one elementwise launch |
| `logits` | `z' = z_R + w · (z_R − z_1)` | on the vocabulary scores, after `finish_logits()` | one extra coda (6 layers) + LM head per call |
| `adaptive` | `z' = z_R + w_t · (z_R − z_1)`, `w_t = w_max · (1 − (p1 − p2))` | same, per row | the same coda, plus a top-2 pass over the vocabulary |

`s_R` / `z_R` are the last pass's state / scores; `s_1` is the state the reference pass (default: pass 1 of
`n_pass_`, i.e. the core's **first** pass) left; `z_1 = LM head(coda(s_1))`; `p1`, `p2` are the two largest
probabilities of the **unguided** `z_R`; `w_max` is `--loopcd-w` (default `0.5`).

## 1. Which pass is saved, and where

`Inkling2::head_part()`'s pass restart runs at the start of pass `p` (layer `core_start_`, `pass_ == p`). At that
moment `r_` still holds the state pass `p − 1` left. The hook is

```cpp
if (loopcd_.mode != Off && pass_ == loopcd_.ref_pass && loopcd_.ref_pass < n_pass_) {
    copy_rows(r_, loopcd_ref_, n);                                   // pass ref_pass − 1's output
    if (loopcd_coda_on()) copy_rows(bl_[(core_end_ - 1) / blk_], loopcd_ref_block_, n);
}
```

so `ref_pass = 1` snapshots **pass 0's output**, at the start of pass 1, before `bl_[core_block]` is restored into
`r_`. **Checked by reading the code: the save is not off by one.** `loopcd_ref_block_` takes
`bl_[(core_end_-1)/blk_]` (the coda's 4th stream, block 2) at the same instant — it is still the reference pass's,
because that stream is written at layer 12, which runs later in every pass.

The same read gives the *hidden* hook its input: at the coda's first layer `(il == core_end_, part & 1)`, before
the attention mix reads `r_`:

```cpp
loopcd_hidden(r_, loopcd_ref_, n * n_embd_, loopcd_.omega, st_);
```

## 2. Logits mode: the reference coda

`Inkling2::loopcd_reference_coda(n)` runs at the coda's first layer, **before** the real coda:

1. save `r_` and `bl_[(core_end_-1)/blk_]` (the last pass's streams) to `loopcd_last_` / `loopcd_last_block_`;
2. save the coda layers' convolution state (`Slot::past`, `past_floats()` each) to `loopcd_conv_`;
3. put the reference pass's streams in: `r_ ← loopcd_ref_`, `bl_[…] ← loopcd_ref_block_`, `pass_ = 0`,
   `attn_mixed_il_ = -1` (the fused mix of the previous tail must be recomputed for this state);
4. run the coda layers `core_end_ … n_layer_-1` through the engine's own `Engine::layer()`, then
   `output_rows(0, n, loopcd_h1n_)` — `h_1` through the coda, normed;
5. put the last pass's streams and the convolution state back, clear the pending-convolution bookkeeping.

**Cache safety.** The reference writes keys and values at *the call's own positions* in the coda layers' slots —
exactly the rows the real coda writes next, in the same call. The real coda therefore overwrites every row the
reference wrote, and the caches end bit-identical to a run without LoopCD; no cache bytes are copied (which matters:
a full-context copy of six layers is hundreds of MB). What is *not* an overwrite is the convolution state, which
appends per call; it is saved and restored byte for byte, and so are the residual streams. Rows *older* than the
call are the last pass's coda rows, so `z_1` is exact only where the coda's own history is; that is the same
approximation any single-pass contrast makes and it does not touch the main path.

Refused, with one line on stderr (`LoopCD … leaves this call unguided`), when the state cannot be saved this way:

* a call that does not compute logits (a prompt read) — nothing to contrast, and no coda is wasted on it;
* `step()`'s per-sequence rows (`rows_of_`), which keep a convolution state a sequence;
* a call that leaves state snapshots (`snap_bits_`, a timed/recorded window);
* `STRATA_INK_ZHA` (its full layers keep 4-bit leaves in RAM), refused at load;
* `--layer-split` (the reference state is not a carried row).

## 3. The blend

`Inkling2::loopcd_logits(logits, rows, h_first)` is called right after `finish_logits()` at the three places the
engine projects scores — `eval()`'s tail, `step()`'s rows and `window()` — with `h_first` the row of the call's
normed state that logits row 0 came from (`eval()`'s single row is the call's last). It:

* runs `lin(output_, loopcd_h1n_ + h_first · n_embd, loopcd_z1_, m)` a chunk of rows at a time
  (`kLoopCdChunk = 8`, so `z_1` is one vocabulary of scores on the card, not a call's worth);
* applies `finish_logits()` to `z_1` too — the same soft cap and the same masked-out tail — so the difference is a
  difference of scores;
* `logits`: `loopcd_blend()` (`z += w·(z − z1)`); `adaptive`: `loopcd_top2_w()` then `loopcd_blend_rows()`
  (`z += w_t·(z − z1)`), all on the card, no host read, so a recorded tail graph stays graph-safe.

`loopcd_rows_` is cleared in `reset_call()`, so a call whose reference coda was refused cannot blend a stale `z_1`.

**No recorded launches.** The reference coda runs *between* the engine's layer calls, inside the layer loop, so a
per-layer recorded graph would be a capture inside a capture: CUDA refuses it ("operation not permitted on an event
last recorded in a capturing stream", seen on the first run). `logits` and `adaptive` therefore turn `opt_.graphs`
off at load and say so:

```
strata-poly: LoopCD logits: recorded launches are off (the reference coda runs between the layers)
```

`hidden` keeps the graphs: its hook is a single launch inside the coda's first layer, which is recorded with it.
A consequence of recorded launches: the `STRATA_LOOPCD_DEBUG` checks and the dumps only run where a layer runs
unrecorded, so **use `--no-graphs` with them** (as §8 does).

Costs (one token, Inkling 2 Mini): `hidden` is one launch over 2048 floats and one extra buffer (8 KiB a token
row). `logits` / `adaptive` add one coda — 6 of 24 layers, no extra core pass — plus the LM head (200,058 rows) and,
for `adaptive`, two more passes over the vocabulary. Expect the decode step to grow by roughly the coda's share of
the layer work; **not measured**.

## 4. Switches

```
--loopcd off|hidden|logits|adaptive     (default off)
--loopcd-w W                            w, or adaptive's w_max; 0 <= W <= 4 (default 0.5)
--loopcd-pass N                         the reference pass, 1-based (default 1)
```

`STRATA_LOOPCD`, `STRATA_LOOPCD_W`, `STRATA_LOOPCD_PASS`, `STRATA_LOOPCD_DEBUG=1` still work; the command line
wins. The values are parsed where `--kv`/`--attn-requant` are (`main.cpp`), a bad one throws before a model loads.
`STRATA_LOOPCD_DEBUG=1` turns on the two self-checks (they read the card back; use `--no-graphs`):

* `hidden`: after the extrapolation, every element of `r_` must equal `r + w·(r − h_1)` **bit for bit**
  (`fmaf(w, r − h1, r)`), else the run throws;
* `logits` / `adaptive`: right before the reference coda, `r_` is read back and compared element for element with
  `loopcd_ref_` — the coda's input *is* the saved `h_1`, else the run throws.

## 5. Bit-identity when off

* `off` (default): no buffer is allocated (`assign_scratch()` gates every new buffer), no hook copies, no launch.
* `w = 0`: `loopcd_hidden()` / `loopcd_blend()` return before launching, and the blend rows kernel leaves a row whose
  weight is 0 alone. `z'` is `z_R` bit for bit.
* `logits`/`adaptive` with `w = 0` still run the reference coda (the coda is not skipped: it would need the same
  branch inside the layer loop) — the scores are identical, the run is slower. Use `--loopcd off` when comparing.
* Elements whose difference is not finite (a masked-out score) are left unchanged: `-inf − (-inf)` would be NaN.

## 6. The NLL harness

`poly_loopcd_nll` (tool, `engine/src/poly/loopcd_nll.cpp`) scores a held-out token stream, teacher-forced, one
`eval(1, want_logits)` a token:

```
poly_loopcd_nll MODEL.gguf --ids @heldout.ids --loopcd off      --json
poly_loopcd_nll MODEL.gguf --ids @heldout.ids --loopcd hidden   --loopcd-w 0.5 --json
poly_loopcd_nll MODEL.gguf --ids @heldout.ids --loopcd logits   --loopcd-w 0.5 --json
poly_loopcd_nll MODEL.gguf --ids @heldout.ids --loopcd adaptive --loopcd-w 0.5 --json
```

`--skip N` feeds a prompt without scoring it, `--max-tokens N` bounds the work, `--report-every N` prints the running
mean. The ids are the held-out text tokenized once (the repo's CLI takes ids, as `poly_logits_dump` does); every mode
must read the same file.

In the engine itself, `strata-poly --tokens <prompt> --score-ids <ids>` runs the prompt and teacher-forces the ids,
printing the mean NLL and the perplexity — one process a mode, the same ids every time:

```
strata-poly --model MODEL.gguf --max-context 4096 --tokens 100,101,... \
    --score-ids 68014,52,10,17,... --loopcd off
```

which prints `score: N ids, mean NLL …, perplexity …`. It has no tokenizer, so the ids are the text tokenized
elsewhere; ids-only is the honest description of what it measures.

## 7. Determinism: read this before comparing two runs

Cross-process comparison of greedy answers is only valid with the expert split held still. The engine documents it
(`engine.cpp`: "The split between the card's experts and the CPU's decides a layer's sums to the last bit"); the
switches the regression tests use are

```
set STRATA_FREEZE_EXPERTS=1
set STRATA_GPU_EXPERTS=1572        # a fixed cache size: the *set* cached at load is timing-dependent otherwise
--expert-swaps 0
```

Without them the same command gives different ids: the first matrix run here had 1578 cached experts in one run and
1572 in the next, and its `off` and `hidden --loopcd-w 0` runs diverged at token 6. That is the split, not the blend:
at `w = 0` `loopcd_hidden()` returns before launching, so no bit can change. With the three switches above, `off`
twice gave identical ids (see §9).

## 8. The element checks, as run

`STRATA_LOOPCD_DEBUG=1 STRATA_LOOPCD_DUMP=<prefix> --no-graphs`, 64-id prompt, Inkling 2 Mini, `--expert-swaps 0`:

| dump | check | result |
| --- | --- | --- |
| `hidden --loopcd-w 0` | `in` vs `h_R`, 145,152 float values | **0 differ, worst 0.000e+000** (bit-identical to no blend) |
| `hidden --loopcd-w 0.4` | `in` vs `h_R + 0.4·(h_R − h_1)` | 20,531 differ, worst 1.526e-05 — **1.9e-7 relative** (`max |h_R|` 79.55) |
| `logits --loopcd-w 0.4` | `in` vs the saved `h_1`, 2,304 values | 0 differ |

The 20,531 differences at `w = 0.4` are float rounding, not a failure: the kernel computes one fused
`fmaf(w, s − b, s)` — the product and the sum rounded once — while a host recompute (Python, or a spreadsheet)
rounds the product and then the sum. A difference of one unit in the last place is the expected result, and 1.9e-7
relative is that unit for values of this size. `tools/loopcd_check.py` reproduces the fused form with
`math.fma` and the weight *as a float* (`0.4f = 0.4000000059604645`, not 0.4), and then reports 0 differences for
both of the numbers above.

`h_R` and `h_1` are bit-identical between the `w = 0` and `w = 0.4` runs (0 of 145,152 differ in each): the
reference pass's capture is deterministic, and **only the blend moves the state**.

`tools/loopcd_check.py` reproduces the fused form (one rounding) and takes the weight as a float32, and then both
runs report **0 of 145,152 differ** — the 20,531 differences above were the checker's two-rounding emulation and the
double `0.4` (0.4000000059604645 is the float32 one), not the kernel.

Checked again on the merged tree (`loopcd-merged` at `aeff613`, the K8V4/ZHA/DFlash2 line with 420a0f5's
determinism + arena control, exe 02:51:13): hidden `w=0` is `h_R` (0 of 145,152 differ), hidden `w=0.4` is
`fmaf(0.4f, h_R - h_1, h_R)` (0 differ), the logits coda's input is the saved `h_1` (0 of 2,304 differ), and the
`off` arm of the fixed set reproduces **NLL 1.245707375, ppl 3.475392** item for item (w00 1.7144, w01 1.6386,
w02 0.2536, w03 1.0885, w04 1.1680, w05 1.3003, w06 1.5466, w07 1.2556) — the merge leaves the default path
bit-identical.

The logits and adaptive runs print `LoopCD check: the coda's input is the saved h_1 (0 of 2304 differ)` on every
token (2,304 = one row of 2,304 values); a 64-token answer completed that way, so the caches still answered after
the reference coda had written over their rows.

## 9. What was and was not verified

* Compiles: `cmake --build … --target strata-poly` exit 0 (Ninja, Release, sm_86, CUDA 12.8) at commit time.
* GPU sanity, 1K context, 64 ids a prompt, 64 generated tokens, temperature 0, one process a mode:
  * without a pinned expert cache the runs differ (`off` vs `off` too): the split, §7. The first matrix's `off` and
    `hidden --loopcd-w 0` diverged at token 6, `hidden 0.4` matched `off` for 10 tokens: not the blend.
  * `logits` / `adaptive` crashed with "operation not permitted on an event last recorded in a capturing stream"
    when graphs were on. **Fixed**: graphs are off for those two modes (§3).
  * with `STRATA_FREEZE_EXPERTS=1 STRATA_GPU_EXPERTS=1572 --expert-swaps 0 --no-graphs`, `off` twice gave the same
    ids, and `hidden --loopcd-w 0` the same ids as `off`; `hidden --loopcd-w 0.4` differed (results in the report).
  * `logits` / `adaptive` ran a full 64-token answer after the fix, one reference coda a token, with the KV check
    "the coda's input is the saved h_1 (0 of 2304 differ)" on every token — the caches still answered after it.
* The element checks (§8): hidden `w = 0` bit-identical to `h_R`, hidden `w = 0.4` equal to the fused
  `fmaf(w, h_R − h_1, h_R)` within one ulp (1.9e-7 relative), the reference coda's input exactly the saved `h_1`.
* **Not verified**: quality (no NLL run was made), the 32K/250K paths, `--layer-split`, `STRATA_INK_ZHA` (refused),
  `step()`'s batched rows (left unguided on purpose), and the single-graph "whole step" replay path.
* Expected, not measured: `logits`/`adaptive` cost one coda a step, and with graphs off their decode is slower than
  the rest of the engine's; `hidden` costs one launch.

## 10. Measured on real prose: the deciding table

Fixed set `D:/PolyStrata/terminal/fixed_set.json` (sha256 `92c8b65d…10e3f`), items **w00–w07** (4096-token prompts,
128-token continuations that are the document's next real tokens, never generated), 1024 scored tokens an arm, same
ids in every arm, pin `STRATA_GPU_EXPERTS=1200` + `STRATA_FREEZE_EXPERTS=1`, `--expert-swaps 0`, temperature 0.
Inkling 2 Mini (IQ2_M), RTX 3070 Ti Laptop 8 GB.

| arm | mean cont NLL | ppl | Δ NLL vs off (paired) | SE | % | decode tok/s |
| --- | --- | --- | --- | --- | --- | --- |
| off (3 passes) | 1.245707 | 3.4754 | — | — | — | 35.32 |
| hidden w=0.4 | 1.270819 | 3.5638 | +0.025112 | 0.009246 | **+2.02%** | 34.17 |
| passes=2, off | 2.231660 | 9.3153 | +0.985952 | 0.062860 | **+79.15%** | 45.82 |
| passes=2, hidden w=0.4 | 2.295505 | 9.9294 | +1.049797 | 0.076640 | **+84.27%** | 47.86 |

`passes=2 hidden` against `passes=2 off`: +0.063845 (SE 0.028542), i.e. hidden **does not recover** what two passes
lose — at two passes it costs a little more. Two `off` runs in separate processes gave per-item NLLs equal to four
decimals (w00 1.714363 both times), so the 0.35%-scale noise floor and the 79% gap are not sampling.

**What the eval says, plainly.** `hidden` costs about 2% NLL at three passes for no measured gain; `logits` costs
64% NLL and 24% decode on the friendly same-ids text, `adaptive` 33%; and the paper's half-depth lever costs 45–79%
on real prose on *this* model, so it needs training or distillation before it is usable — it is not a free 1.35x.
On the earlier same-ids text (the model's own loop) the ordering was the same, and 2 passes cost 348% there.
LoopCD is implemented, flag-gated, default off, element-verified and benchable; it is not a quality win on this
model as it stands.

The per-item numbers (`--items 8`): off 1.7144 1.6386 0.2536 1.0885 1.1680 1.3003 1.5466 1.2556; hidden 1.7491
1.6471 0.2600 1.1103 1.2268 1.2928 1.6128 1.2676; p2off 2.4926 2.4982 1.1648 2.4199 2.2266 2.3412 2.3846 2.3254;
p2hidden 2.5179 2.4817 1.2985 2.4811 2.3243 2.3276 2.3932 2.5397.

The 16K items and logits/adaptive on real prose were left out on purpose: context length is not what LoopCD touches
(K8V4 takes those), and the two modes already lose on the friendly text.

## 11. The same-ids table (a first pass, for ordering only)

One reference sequence: 64-id prompt, 128 greedy ids from `off`, then every arm scored **the same 128 ids** with
`--score-ids` (one `set D=` line in the batch, eight uses — the arms cannot have seen different text). Pin
`STRATA_GPU_EXPERTS=1200`, `STRATA_FREEZE_EXPERTS=1`, `--expert-swaps 0`, temperature 0. Inkling 2 Mini, 8 GB 3070 Ti
Laptop, one process an arm.

| arm | mean cont NLL (nats) | ppl | vs off | decode tok/s (median of 3 x 128) |
| --- | --- | --- | --- | --- |
| off | 0.176135 | 1.1926 | — | 11.18 |
| hidden w=0.4 | 0.183411 | 1.2013 | +4.1% | 11.06 |
| logits w=0.4 | 0.288586 | 1.3345 | +63.8% | 8.54 |
| adaptive w=0.5 | 0.234707 | 1.2645 | +33.3% | 12.02 (noise) |
| passes=2, off | 0.789645 | 2.2026 | **+348%** | 20.80 |
| passes=2, hidden w=0.4 | 0.967747 | 2.6320 | **+449%** | 21.98 |

`passes=3, hidden w=0.4` scored 0.183411 — the same digits as the 3-pass hidden arm, which is the consistency check
that the scored ids were the same.

Read this with its caveat: the scored ids are the model's **own greedy continuation**, a saturated loop (top
probability 0.998–0.9996), so the absolute NLLs are tiny and say nothing about real text. What it does show is the
ordering at equal tokens, and one result that is large enough to survive the caveat: **two passes of the core do not
keep the model's quality** — the same ids cost 4.5x the NLL, and `hidden` at two passes does not recover it. The
1.35x decode speed of two passes (20.8 vs 11.2 tok/s here) is therefore not a safe lever on this model without
training, and it is not the same thing as the paper's half-depth result (which is trained or distilled for it).

Selecting 1200 experts of 3072 means most tokens run on the CPU, so these tok/s are this box's pinned-split numbers,
not the model's ceiling. The per-run spread at this pin was large (7.5–17.8 tok/s over three runs), so differences
under about 20% are inside the noise.

The real benchmark is `tools/loopcd_fixed_eval.py` on the lead's fixed set (26 items, 4096/16384-token prompts,
128-token **real** continuations, 3328 scored tokens, sha256 `92c8b65d…10e3f`), which never generates:

```
python tools/loopcd_fixed_eval.py --exe build-loopcd/strata-poly.exe --model MODEL.gguf --all --json loopcd.json
```

One item an arm is one prompt read (4096 tokens at the pinned split, ~80 s) plus 128 scored tokens, so the full six
arms x 26 items x 2 runs is about 7 hours on this box: run it when the card is otherwise idle, or `--items 6` for a
paired subset in about 2 hours.

## 12. Exact commands for the GPU owner

```bash
# build (isolated worktree, its own build dir)
cmake -S D:/PolyStrata-loopcd/engine -B D:/PolyStrata-loopcd/build-loopcd -G Ninja \
      -DCMAKE_BUILD_TYPE=Release -DSTRATA_ENABLE_CUDA=ON -DSTRATA_ENABLE_HIP=OFF -DCMAKE_CUDA_ARCHITECTURES=86
cmake --build D:/PolyStrata-loopcd/build-loopcd --target strata-poly poly_loopcd_nll -j 4

# sanity (1K context, 16 tokens, temp 0; repeat with off/hidden/logits/adaptive)
D:/PolyStrata-loopcd/build-loopcd/strata-poly.exe --model MODEL.gguf --max-context 1024 \
    --tokens 1,2,3,4 --max-new 16 --temperature 0 --loopcd off
# ... --loopcd hidden | logits | adaptive, and --loopcd-w 0 for the bit-identity check

# quality (one process a mode; same ids every time)
python terminal/tools/...  # the held-out text -> heldout.ids (a token-id list, `1,2,3` or @file)
poly_loopcd_nll MODEL.gguf --ids @heldout.ids --max-context 4096 --loopcd off      --json
poly_loopcd_nll MODEL.gguf --ids @heldout.ids --max-context 4096 --loopcd hidden   --json
poly_loopcd_nll MODEL.gguf --ids @heldout.ids --max-context 4096 --loopcd logits   --json
poly_loopcd_nll MODEL.gguf --ids @heldout.ids --max-context 4096 --loopcd adaptive --json
```

The element check, in hidden mode, off the card (`--no-graphs`: a recorded layer never runs the hook again):

```
set STRATA_LOOPCD_DEBUG=1
set STRATA_LOOPCD_DUMP=D:\PolyStrata-loopcd\dump-h0
strata-poly.exe --model MODEL.gguf --max-context 1024 --tokens 100,101,... --max-new 1 --temperature 0 \
    --loopcd hidden --loopcd-w 0 --no-graphs
python tools/loopcd_check.py --mode hidden --w 0 --prefix D:/PolyStrata-loopcd/dump-h0
# D:\\...\\dump-h0.{hr,h1,in}.f32; expects "in == hr" for every element

set STRATA_LOOPCD_DUMP=D:\PolyStrata-loopcd\dump-h4
strata-poly.exe ... --loopcd hidden --loopcd-w 0.4 --no-graphs
python tools/loopcd_check.py --mode hidden --w 0.4 --prefix D:/PolyStrata-loopcd/dump-h4
# expects in == fma(w, hr - h1, hr) to the last bit, a worst |diff| of 0, and h_1 != h_R
```

The self-checks, once, before any quality run:

```
set STRATA_LOOPCD_DEBUG=1
poly_loopcd_nll MODEL.gguf --ids @heldout.ids --max-tokens 32 --loopcd hidden --no-graphs --json
poly_loopcd_nll MODEL.gguf --ids @heldout.ids --max-tokens 32 --loopcd logits --no-graphs --json
```

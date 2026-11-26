# CONTRACTS.md — DFlash2 + LoopCD + ZHA port (Phase 0 foundation)

Tree: D:\PolyStrata-zha @ 96a1a11 (ZHA PR #336). Target: Inkling-2-Mini-Unbound v2.1 IQ2_M,
arch inkling2_loop, 24 layers -> 48 visits, 3 passes of core layers 6..17, 3072 experts.
Resource rules: see RESOURCE_RULES.md (Phase 1 workers write NEW files only; no GPU/build).

## KEY REUSE INSIGHT
DFlash2 is ALREADY implemented in src/core/dflash2.cpp (1264 lines) + strata/kernels/dflash2.hpp
(df2_gemm Q4_0, df2_q4_tile, df2_quant_rows) with parity tests (dflash2_parity, dflash2_q4_parity,
dflash2_ring_test) and a bridge reference split/src/df2_bridge.cpp. These compile in the OTHER
engine (core/split), NOT strata-poly. The port is primarily a BRIDGE of the existing core DFlash2
into poly/Inkling2's tap/scratch/verify system — NOT a from-scratch rewrite. Workers reuse these
kernels; do not reinvent df2_gemm / the backbone if core/dflash2 already provides it.

## 1. TAP-FEATURE CONTRACT (critical gate)
Engine mechanism (inkling2.cpp:1607-1610, head_part):
  visit = visit_of(il, pass_of(il));
  if (visit == ds_visit_[k]) copy_rows(r_, ds_tap_ + k*rows_*n_embd_, n);   // k=0..2
- Captures r_ = residual ENTERING the layer run, BEFORE the layer's compute and BEFORE the
  core loop-reset (which occurs later in head_part at il==core_start_, pass_>0).
- ds_visit_[3] = target_layers[0..2] = [5,23,41]. target_layers[3] must == 48 (n_visits).
- Tap 4 (ds_tap_[3]): ds_commit() writes output_rows(0,n,...) = POST-output_norm final state.
DFlash2 requirement (sglang_inkling_dflash2.py): "native post-residual visit features and final
norm"; capture ids sorted, unique, ending at num_layer_visits=48; capture_final_norm=True.
HAZARD: [5,23,41] may be 0-based POST-visit (output of visit 5/23/41 = input to visit 6/24/42)
or PRE-visit. The engine captures ENTERING-residual at visit==ds_visit_[k]. Whether this equals
the reference's post-residual features must be VERIFIED empirically:
  GATE T: on a fixed prompt, compare the 4 tap tensors to llama.cpp/sglang reference hidden
  states; if acceptance is near zero, try the off-by-one convention (capture at visit==ds_visit_[k]+1
  or after the boundary mix()) and pick by acceptance parity. Do NOT assume. Make tap offset a
  tunable constant in the df2 bridge.
Valid vocab = 200058 (real), padded = 201024. Draft embeddings [anchor, MASK(200056)x7] borrow
target token_embd and MUST pass target tok_norm (RMSNorm). Logits sliced to 200058 before top_k.

## 2. BACKBONE I/O (reuse core/dflash2)
Input: 4 tap feature blocks [rows, n_embd=2304] + anchor token embd + mask embd + block positions.
Backbone: Qwen3-style 5 layers — NeoX RoPE (freq_base 10000), per-head Q/K RMSNorm, SwiGLU FFN,
grouped dynamic 2-tap convs (kernel 2, group 16; one proj -> input+output filter; zero-mask across
block boundaries r<t; skip during KV injection), NON-causal attention within the 8-token block,
SWA-2048 ring vs prior positions. O(1) ~40 MiB KV ring (all 5 layers sliding). Last-2048-only
prompt injection; reset ring write frontier on new sequence.
Output: hidden [block, n_embd].
NOTE: none of Inkling2's attention kernels apply (Inkling has no RoPE, learned distance bias,
sinks, SiTU). DFlash2 backbone is its own; reuse core/dflash2 kernels.

## 3. SELECTOR I/O
Input: backbone hidden [block, n_embd] + target lm_head logits [block, vocab] (sliced 200058).
Steps: top_k=16 candidates/position; unary = gathered logits; gate = selector_hidden @ hidden
[rank=256]; successor = selector_next[cand], predecessor = selector_prev[prev_cand or anchor];
cond = predecessor * gate; score = successor @ cond + unary; softcap(30) AFTER correction
(selector_softcap_after_correction=true). Position 1 predecessor = anchor token.
Reduced draft vocab option: score only top 16K-32K frequent tokens (cuts head GEMM 6-12x).
Output: lattice (top-16 ids + pairwise scores) -> deterministic greedy walk d_1..d_7 + draft probs q.
Reference: llama.cpp build_dflash2_selector (src/models/dflash2.cpp).

## 4. VERIFY I/O + ROLLBACK (temp-1 exact)
Poly window()/keep() has NO SamplerParams/spec_prob — NOT established temp-1 exact. Port
core/spec_prob rejection sampling:
  Dirac: accept d_i w.p. p_target(d_i) (after full target sampling transforms); on first rejection
  sample p_target with d_i zeroed + renormalized. OR sample draft from normalized q and apply
  min(1, p_target/q) + residual (p_target - q)_+.
Input: draft tokens + q + target logits/row. Output: accepted count k + resampled token.
ROLLBACK (B=8) must restore ALL of: short causal conv states (Slot.past), 40 SWA KV rings,
8 full KV caches, and the fold state (renoirvieir4 0280b55: "fold state follows positions").
Audit snap_of()/keep() covers all four. ZHA leaves/summaries/ring rollback via deferred commit.

## 5. ZHA COEXISTENCE
- Lift inkling2.cpp:335 guard for DFlash2 ONLY (keep DSpark refused if it needs full-context KV).
- ZHA decode is n_tokens=1 (host top-chunk selection/token, LRU VRAM pool over PCIe, split CUDA
  graph). DFlash2 verify submits B=8: either sequential over 8 rows OR batched B<=8 with far-chunk
  dedup across the 8 tokens (avoid PCIe explosion). Only 8 of 48 visits are full-attention.
- Deferred commit: attend against local ring + draft KVs during verify; append only the k accepted
  tokens into ZHA leaves (9216 B/tok) / summaries (592 B/tok) / 1024-ring in ds_commit.
- Restrict DFlash2 feature capture during 250K prefill to the FINAL 2048 tokens so ZHA
  prompt_begins()/prompt_ends() expert-cache lending stays intact (PR #316 layout-following).

## 6. PARITY GATES (Phase 3)
- Greedy parity: STRATA_FREEZE_EXPERTS=1 --tail-skip 0, PR #327 GPU routing applied.
- temp-1 distribution exact (chi-square vs target).
- Default path (no drafter/ZHA/LoopCD) bit-identical.
- 250K stable with drafting; --window 8 verify-cost probe (break-even decision).

## 7. CHERRY-PICKS
- PR #316: prompt scratch lending with drafter (scratch_layouts() currently disabled with drafter).
- PR #327: GPU routing parity for guessed tokens (route_card GPU expf vs window CPU std::exp).
Assess diffs vs the ZHA branch before applying; resolve conflicts; keep default bit-identical.
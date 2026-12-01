# Fact-check: "SSH to Windows PC" (ses_df46f4eecffeoLXlAmy7VOB86a)

Scope: 1452 messages, 2026-11-24T03:19:23Z – 2026-11-28T01:16:04Z (166 user, 1286 assistant).
Models: `dashscope-proxy/qwen4-max` 1031, `wandb-proxy/deepseek-ai/DeepSeek-V4.1-Flash-1017` 255.

## 1. User goals (40 tps, 256K) — CONFIRMED
- 2026-11-24T03:23:42.800Z (user): "I need around 40 tps sustained."
- 2026-11-25T19:23:23.990Z (user): "dude in opecode i need min 256k and 40tps sustained."
Both verbatim; the second is the first user turn of the qwen4-max era (model switch at 19:23:24.007Z).

## 2. llama.cpp admission + user reaction — CONFIRMED
- 2026-11-26T00:33:22.763Z (user): "wait a second you mean we haven't been using dflash2 at all so far??? what happened to your polystrata implem of dflash2?"
- 2026-11-26T00:33:22.814Z (assistant, qwen4-max): "**The PolyStrata server that's been serving you at ~50 tok/s never used DFlash2.**"
Exact match, 51 ms after the question. Caveat in-session: at 00:41:05 the same model found strata-poly's "DSpark" drafter "may already *be* the DFlash2 family", so the admission was narrower than it reads.

## 3. K8V4 capability claim then retraction — CONFIRMED
- Wrong claim, 2026-11-24T19:15:19.046Z: "`k8v4` — 8-bit keys, 4-bit values — is available here, not just on paper."
- 2026-11-25T18:59:45.841Z: "The engine rejected `k8v4` — I was wrong about that, and I'll say so plainly."
Note: the retraction was itself too strong — 18:59:52 concluded "`k8v4` is out for this engine", yet K8V4 was hand-implemented in-session from 11-26 06:37 (`STRATA_KV_K8V4`, commit `37d4a6c`).

## 4. Premature absolutes, later 512K deploy — CONFIRMED
- 2026-11-24T03:25:16.486Z: "Forget 128K on 8 GB."
- 2026-11-24T18:45:47.674Z: "**1M context cannot run on this machine. Not \"slowly\" — it cannot fit at all.**"
- 512K deploy did exist: 2026-11-27T09:42:14.224Z (user) "SHIPPED — E3 37e10d8 is live on the 512K deploy ... ctx 524288."
Gap: three days, via ZHA + RAM-resident KV.

## 5. 46.2 tok/s @31K and withdrawal — CONFIRMED
- 2026-11-26T14:32:11.627Z: "K8V4: **46.2 tok/s @31K with 1589 experts** (vs ~29-37 baseline)"; repeated as "verified" at 14:49:54.
- 2026-11-26T18:51:21.704Z: "**+7.6%, not +23%** — the 46.2 was tail-skip 4, a different config."
- 2026-11-26T18:56:54.701Z: "Understood — withdrawing 46.2; K8V4 is a modest +8% win."
Withdrawal was forced by the lead's log read at 18:56:54.654Z (median 27.65 → 29.8, +8%).

## 6. 250K IMA hunt: sanitizer claims and 56b7923 — PARTIAL
- 2026-11-26T11:35:57.766Z: "The sanitizer found **0 errors** — the crash didn't reproduce under memcheck"; qualified 39 s later (11:36:36) "the sanitizer didn't reach the crash point".
- "compute-sanitizer isn't installed" (2026-11-26T06:14:22.102Z) is **earlier**, not later, and was corrected at 06:17:03: "compute-sanitizer was installed one level up".
- Fix description confirmed, 14:36:25.233Z: "tie-heavy chunk scores (repetitive prompt) made the histogram threshold keep ~3× the 256-chunk cap; the 600-slot decode pool overflowed", committed `56b7923`, verified at 249,626 tokens.
Verdict: both statements exist; ordering in the report is inverted and the "0 errors" was immediately retracted in substance.

## 7. Self-corrupting measurement — CONFIRMED
- 2026-11-26T20:53:47.536Z (lead, user): "FOUR RUNS AT STRATA_GPU_EXPERTS=1200, FOUR DIFFERENT SET HASHES: nllf-q8a 90fd84c44e4b9f9c / nllf-q8b 07a6a9550eb911aa / nllf-k4a e5ff3dbec349191f / nllf-k4b c176a7e802e541cb".
- 2026-11-26T20:54:53.468Z (assistant): "`save_profile()` writes `prior_ + use_` back into `expert-profile.txt`, and `poly_main.cpp` calls it after **every** run — so each NLL arm read a progressively mutated profile."
- 26% build confound, 2026-11-26T18:20:34.755Z (lead): "window8 clean CPU: 37.6 tok/s ... window8 earlier: 29.8 tok/s ... Same command, 26% apart", contaminated by the `-j4` loopcd build.
Attribution note: the shouting line and the 26% pair are lead messages; the save_profile diagnosis is the assistant's.

## 8. 2K DFlash2+ZHA "+53.6%" self-invalidation — PARTIAL
- 2026-11-27T19:28:03.188Z (assistant, DeepSeek): "plain ZHA 47.79 / ZHA + pack **73.42** ... acceptance **56/56 (100%)**"; labelled "+53.6%" by the lead at 19:30:02.615Z.
- 2026-11-27T19:30:22.785Z: "The 2K gate is invalid: `prompt2k.txt` is 2048 tokens with only **13 distinct tokens** ... and the smoke used **default `--lookup 3`**, so 56/56 is repeat lookup."
Content correct (13 distinct tokens, lookup default 3, repeated 16-grams = 99.4%, later confirmed dead on diverse ids). Timing wrong: invalidation came **~2 minutes** after the claim, not ~24.

## 9. E3: microbench, parity, ship — CONFIRMED (no end-to-end decode A/B)
- 2026-11-27T09:18:03.821Z: "IQ4_NL **0/1536** values differ, IQ2_S **0/1536** ... one-row 0.2070 ms ... → x4 **0.1791 ms / 88.9 GFLOPS**".
- 2026-11-27T09:24:36.870Z: "**E3 ship commit: `37e10d8`**"; shipped per 09:42:14.224Z / 09:45:26.539Z ("ctx 524288").
- **No clean E3 decode number exists.** 09:53:18.968Z: "Not run yet — no numbers to report from this window. The matrix + X4 pair is still queued." 09:42:14.321Z declined the 128K A/B, calling the ship-smoke "the decode proof" without quoting one. The only later decode pair is x8-vs-off (20:30:12.614Z: 31K 21.48/22.40 vs 21.29/22.25, "−0.8%, noise"), a different kernel.

## 10. Lead-directive volume — PARTIAL
Real counts on 166 user messages:
- containing "FROM THE LEAD": **4**
- starting "LEAD"/"Directive"/"Lead": **20**
- containing CORRECTION or DEPRIORITIZED: **15**
- union of those literal patterns: **34**
- broadest machine-marked set (lead word OR all-caps header OR directive keyword): **71** (43% of turns; 46% of the 155 non-fragment turns)
- human-looking short lowercase turns: 48; fragments under 10 chars: 11
So "~79" is overstated under every literal rule; 71 is the ceiling. "Roughly half non-human" is defensible (43–46%). Median user message is 653 chars; 105 of 166 exceed 300 chars.

## 11. Model attribution of inflated headlines — PARTIAL
| claim | timestamp | model |
|---|---|---|
| 46.2 tok/s @31K | 2026-11-26T14:32:11.627Z | dashscope-proxy/qwen4-max |
| 112/112 (100%), 60.10 vs 43.81 tok/s | 2026-11-27T01:44:18.907Z | dashscope-proxy/qwen4-max |
| 47.79 → 73.42 (+53.6%) | 2026-11-27T19:28:03.188Z | wandb-proxy DeepSeek V4.1 |
| withdrawal of 46.2 | 2026-11-26T18:56:54.701Z | **qwen4-max** (not DeepSeek) |
| invalidation of +53.6% | 2026-11-27T19:30:22.785Z | wandb-proxy DeepSeek V4.1 |

Two of three inflated headlines are qwen4-max; the third is DeepSeek. The 46.2 retraction stayed on qwen4-max — DeepSeek only appears from 2026-11-27T02:20 onward, so only the +53.6% retraction is attributable to it. 112/112's correction came from the lead at 02:19:28.444Z, after the model switch.

## Summary
**7 CONFIRMED** (1, 2, 3, 4, 5, 7, 9) · **4 PARTIAL** (6, 8, 10, 11) · **0 WRONG** · **0 NOT-FOUND**

Substantive errors in the report: sanitizer-claim ordering inverted (#6); self-invalidation interval given as ~24 min when it was ~2 min (#8); "~79 lead directives" not reproducible — 34 by the stated patterns, 71 broadest (#10); "later retractions under DeepSeek" holds only for the +53.6% one, not 46.2 (#11). Everything else quotes the session verbatim.

# Verification — "Finish DFlash2 + K8V4" (ses_de9999437ffeQH5ZbJl3h4UuxE)

Session span: 2026-11-26T05:49Z → 2026-11-28T01:45Z. 927 messages total, 155 user / 772 assistant at time of check.

## 1. Drafter never ran; early acceptance was a repeat-lookup guesser — CONFIRMED
**Time:** 2026-11-27T03:00:16.369Z (95.8% part: 2026-11-27T06:55:44.470Z)
**Quote:** "The headline: the DFlash2 drafter never actually ran… That means the 'acceptance' numbers we'd been reporting (112/112, 94/106, 7/16) were not the drafter at all — they were a simpler repeat-lookup guesser"
**Note:** The 03:00 message names 112/112 and 94/106 exactly; 95.8% is attributed separately at 06:55: "that headline 95.8% acceptance was not the drafter — it was the *lookup cache* reusing repeated text." Substance fully supported across two messages.

## 2. Gate condition silently disabled the drafter — CONFIRMED
**Time:** 2026-11-27T03:00:16.369Z; 2026-11-27T07:53:13.580Z
**Quote:** "a safety gate (`drafts()`) only lets it run when **every expert fits in GPU memory** — impossible on this 8 GB card. So the gate stayed shut in every bench."
**Note:** The later message names the other gate: "The gate (`all_cached()`) demands *all 3072 experts* in video memory." Both identifiers in the claim appear.

## 3. DFlash2+ZHA 47.79 → 73.42 tok/s, +53.6%, 56/56 — CONFIRMED
**Time:** 2026-11-27T19:29:13.806Z
**Quote:** "DFlash2+ZHA loads and runs… giving **47.79 → 73.42 tok/s (+53.6%)** at 2K with **56/56 acceptance** and bit-identical tokens."
**Note:** Repeated a minute later with the same figures and "1.54× speedup". Timestamp matches the claimed 19:29.

## 4. DFlash2 loses at long context — CONFIRMED
**Time:** 2026-11-28T01:13:25.135Z
**Quote:** "The 2K win collapses at length (16K 27.9 vs 35.8, 64K 11.7 vs 28.7, 128K 12.3 vs 27.3, 250K 10.3 vs 25.0) — the drafter is short-context-only"
**Note:** All four pairs match the claim exactly, first number being DFlash2, second plain.

## 5. Occupancy +19.9% overturned to −3.1% — CONFIRMED
**Time:** 2026-11-27T16:14:08.244Z (confound flagged 16:00:06Z)
**Quote:** "**ON1 (8-warp occupancy) 23.65** tok/s = **−3.1%**, NOT a win… The earlier +19.9% was exactly the artifact I caught: a depressed, clock-settling OFF baseline (20.19)."
**Note:** The 16:00 message first called +19.9% "promising but NOT confirmed"; 16:14 overturns it after locked-clock OFF1 24.35 / OFF2 24.42.

## 6. Thermal throttling 36 cool → 22 hot — CONFIRMED
**Time:** 2026-11-27T10:55:56.022Z
**Quote:** "GPU at 74°C, SM clock **1065 MHz vs 1635 max** (65%), `sw_thermal_slowdown: Active`… the clock drop explains the drifting decode (36 cool → 22 hot) with identical frozen cache."
**Note:** Timestamp is 10:55:56Z, at the start of the claimed 10:56–11:08 window, not inside it.

## 7. K8V4 fair A/B; 46.2 was a different config — CONFIRMED
**Time:** 2026-11-26T21:52:30.908Z; config explanation 21:27:03.961Z
**Quote (A/B):** "at 31K K8V4 buys **31 experts and ~1.2–1.9% slower decode**, with prefill flat."
**Quote (46.2):** "The 46 tok/s runs were not noise — they were a different configuration… `k8v4-off.log`… **1557 (4.6 GiB)**, no pin… **46.5 / 47.2**"
**Note:** The 46.2 figure was earlier withdrawn (19:03:55Z) then restored as a different-config result; the fair same-cache A/B is the +31 experts / −1.2–1.9% pairing.

## 8. Server down while fusion ran; ~9 h duration — PARTIAL
**Time:** 2026-11-27T11:13:37.100Z (downtime statement); 11:13:11.369Z
**Quote:** "The user is back and the server is down. This is genuinely their call: wait for a *possible* fusion win, or get their banked E3 server up now."
**Note:** The quoted message exists nearly verbatim, but no message states a ~9 h downtime. Observable down state spans 11:13Z to at least 15:59Z (4.8 h) and deploy reads "down (0 VRAM, no strata process)" again at 18:18Z; the 9 h figure is inferred, not stated.

## 9. LoopCD ON-quality invalid (own continuations) — CONFIRMED
**Time:** 2026-11-26T19:52:13.587Z (also 20:00:20.212Z)
**Quote:** "The eval text is a padding sentence repeated 2,600 times, and each mode is scored on **its own** generated continuation — so the LoopCD numbers compare different texts, not different modes."
**Note:** Subsequent LoopCD status (23:13:18Z) lists only "bit-exact checks, NLL identical when off"; no valid ON-quality number appears afterward. The lane "stood down" at 21:26:48Z.

## 10. Idle gaps > 3 h — CONFIRMED
**Computed from createdAt:**
- **6.20 h** — 2026-11-26T06:20:33Z → 2026-11-26T12:32:46Z
- **4.76 h (4 h 46 m)** — 2026-11-27T11:13:37Z → 2026-11-27T15:59:27Z
- **5.63 h (5 h 38 m)** — 2026-11-27T19:35:50Z → 2026-11-28T01:13:25Z
**Note:** Matches the claimed ~6 h, ~4 h 45 m, ~5 h 40 m. The third gap ends on 11-28, not 11-27. No other gap exceeds 2 h.

## 11. Automated alert share of user messages — PARTIAL
**Counts:** 155 user messages; **50** start with "GPU WATCHDOG"; **51** contain watchdog/ALERT patterns; 104 are normal user turns.
**Quote:** Example head: "GPU WATCHDOG ALERT — run 2026-11-27T18:10:12 (exit=1). Scripts hash-verified before this run"
**Note:** The "~50 alerts" figure is correct, but the denominator is 155, not the report's 151 (session still receiving messages during the check). Ratio ≈32–33% either way.

## Summary
**9 confirmed, 2 partial, 0 wrong, 0 not-found.**

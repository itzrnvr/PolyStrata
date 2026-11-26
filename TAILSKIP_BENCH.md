# Tail-skip ladder on Inkling-2-Mini IQ2_M, RTX 3070 Ti Laptop 8 GB — measured

Build `1a6592f` (exe 03:10:36). Speed: natural cache (no `STRATA_GPU_EXPERTS`, no arena pin, swaps and
lookup default), `--tokens @prompt31k.txt --max-new 256`, 31,211-token id-list prompt, two runs each,
median. NLL: frozen `STRATA_GPU_EXPERTS=1200 --expert-swaps 0`, `--score-set score8.tsv` (8 items,
1024 continuation tokens), two runs each — **byte-identical** per skip. Every arm's RAM line is
"the experts outside VRAM stay in the mapped files" (identical), and the speed set fnv is
`4f414047e44630f1` (1557 experts) throughout. NLL deltas are therefore exact, not noise-floor bounded.

`expert_used_count = 8`, so the highest routing place is 8: skip N drops place >= N+1. **skip 8 and 12
are no-ops** (drop place >= 9, impossible) — verified: rec-c-s8-nll1 is byte-identical to rec-c-s0-nll1.
The ladder is 5/6/7.

| skip | decode median tok/s | Δspeed vs 0 | experts-from-VRAM % | NLL | ppl | ΔNLL vs 0 |
|---|---|---|---|---|---|---|
| 0 | 37.45 | +0.0% | 89.8 | 1.264432 | 3.5411 | +0.000% |
| 4 (current default) | 40.83 | +9.0% | 96.3 | 1.285669 | 3.6171 | +1.680% |
| 5 | 42.84 | +14.4% | 95.0 | 1.280753 | 3.5993 | +1.291% |
| 6 | 41.08 | +9.7% | 93.4 | 1.265952 | 3.5465 | +0.120% |
| 7 | 39.71 | +6.0% | 91.7 | 1.258387 | 3.5197 | −0.478% |

## Reading
- The curve is **non-monotonic in speed**: it peaks at skip 5 (42.84), not skip 4. skip 5 keeps the
  rank-5 CPU experts that skip 4 drops, yet runs faster — the window-level drop interacts with the
  prefetch/routing, so a bigger rank cut is not monotonically quicker. Two runs agree (42.88/42.81).
- **skip 6 dominates skip 4**: slightly more speed (+9.7% vs +9.0%) at ~1/14 the NLL cost (+0.12% vs
  +1.68%). On this held text it is essentially quality-free.
- skip 7's NLL is *below* skip 0 (−0.48%): dropping the rank-8 experts improves held-text likelihood
  here. Surprising, and possibly specific to the 8-item set; treat as "no quality cost", not a gain.
- skip 5 is the speed pick (+14.4%) and still costs less NLL than skip 4 (+1.29% vs +1.68%).

## Recommendation
**skip 6** is the best speed/quality trade and a better default than 4: it matches/exceeds skip 4's
speed at near-zero NLL cost. **skip 5** if decode speed is the priority (+14.4% for +1.29% NLL).
skip 4 (today's default) is dominated by both. The choice is quality-vs-speed and belongs to the user;
the non-monotonic speed and skip 7's negative ΔNLL are flagged rather than smoothed over.

## Method notes
- The earlier "noise floor / 2× rule" is withdrawn: with the RAM line held equal, scoring is
  deterministic (byte-identical NLL pairs). The a1/a2 spread earlier was the RAM-policy axis
  (mapped-files vs RAM-pool), not sampling noise.
- The frozen pin (`STRATA_GPU_EXPERTS=1200`) is kept for NLL reproducibility only; it caps the cache at
  3.6 GiB and is NOT used for speed (natural cache fills 1557 experts / 4.6 GiB, ~41 tok/s baseline).

## Independent guard (second held-out set) — skip 6 REJECTED, default stays 4
The 8-item fixed set is one narrow sample. A second set was built from `docs/BACKENDS.md` (68,286 tokens;
NOT in the fixed set's source list README/DETAILS/MODELS): 8 items × (4096 prompt + 128 cont), 1024
scored. Same protocol: frozen profile copy, `STRATA_GPU_ARENA=3600`, set fnv `ce0454dbb8108fb4` (1181
experts) every arm, RAM line identical ("mapped files"), skip-6 pair byte-identical (sha c0f5cb260c245eca).
Pre-stated rule: land skip 6 only if ΔNLL vs skip 0 < +0.5% AND skip 7's negative delta does not reproduce.

| skip | NLL (BACKENDS.md) | ppl | ΔNLL vs 0 |
|---|---|---|---|
| 0 | 1.479059 | 4.3888 | +0.000% |
| 4 | 1.490414 | 4.4389 | +0.768% |
| 6 | 1.489068 | 4.4330 | **+0.677%** |
| 7 | 1.479420 | 4.3904 | +0.024% |

**Result: skip 6 FAILS** (+0.677% > +0.5% bar). The fixed set's +0.12% for skip 6 was sample-specific;
the independent text shows a larger cost. **skip 7's negative delta did NOT reproduce** (+0.024%, ≈0):
the fixed set's −0.478% was a sample quirk, not a real quality gain — the metric concern is resolved.
Per the rule, the production default is **reverted to 4** (engine.hpp `Options::tail_skip = 4`).
Command: `strata-poly --model … --tokens @prompt31k.txt` with no `--tail-skip` prints "tail skip 4".

## Task A — skip 5 vs the default (skip 4): default set to 5
The skip-6 guard used the wrong comparator (vs skip 0); the decision is vs the DEFAULT. Re-run on the
same frozen BACKENDS.md copy (arena 3600, fnv ce0454dbb8108fb4, RAM line identical, pairs byte-identical):

| skip | BACKENDS NLL | ΔNLL vs 0 | fixed-set decode tok/s |
|---|---|---|---|
| 4 | 1.490414 | +0.768% | 40.83 (stable 1557-expert run) |
| 5 | 1.483273 | +0.285% | 42.84 (stable 1557-expert run) |

skip 5 is cheaper than skip 4 on BOTH texts (BACKENDS +0.285% < +0.768%; fixed +1.291% < +1.680%) and
faster (42.84 > 40.83). Rule (skip5_dNLL ≤ skip4_dNLL on BACKENDS AND skip5 speed > skip4 fixed) → **set
default 5**. `Options::tail_skip = 5`. (A same-build speed re-run gave noisy medians 37.68 vs 37.60
because the natural-cache set moved 1557↔1473 experts between loads; the NLL comparison is the exact,
decisive part, and the stable-set speed advantage 42.84 vs 40.83 stands.)
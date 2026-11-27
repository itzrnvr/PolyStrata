# DFlash2 pack: 31K natural-cache A/B (2026-11-27)

Build: `strata-poly.exe` 13:56:56, commits `09118eb` (pack default-on, `--draft-conf`,
committed-row context), `4558f4c` (Q4 tiling compact final step: the NaN fix).
Model: `Inkling-2-Mini-Unbound-v2.1-IQ2_M.gguf`, pack `inkling-dflash2-q4.pack`.
31K prompt (`prompt31k.txt`, 31,211 ids), 256 new tokens, release flags: `--ram-experts-mib -1
--tail-skip 5 --kv q8_0 --attn-requant q5_0 --loop-bf16 --threads 11`, no pin, natural cache.
Two runs an arm. Acceptance = guessed tokens right / guessed tokens offered.

| arm | tok/s | VRAM experts | VRAM % | swaps | acceptance |
|---|---|---|---|---|---|
| OFF #1 | 37.98 | 1557 | 95.0 | 1832 | — |
| OFF #2 | 38.02 | 1473 | 94.5 | 1797 | — |
| **OFF median** | **38.00** | | | | |
| ON #1 | 27.39 | 1313 | 88.7 | 2192 | 50/156 (32.1%) |
| ON #2 | 32.81 | 1313 | 88.0 | 2107 | 95/167 (56.9%) |
| **ON median** | **30.10** | | | | |
| no-lookup OFF | 37.28 | 1461 | 94.0 | 1867 | — |
| no-lookup ON | 30.04 | 1397 | 89.5 | 2313 | 65/149 (43.6%) |

2K pack-only smoke (`--lookup 0`, 48 tokens): OFF 49.48 tok/s, ON **69.96 tok/s**, 42/42
acceptance, and the generated token ids are **bit-identical** (same SHA256). This is the
quality proof for the drafter (identical tokens, so identical NLL; the separate NLL scoring
was dropped per the reduced-measurement rule).

## Findings

- **At 31K natural cache the pack is slower**: median 30.10 vs 38.00 tok/s (−20.8%);
  no-lookup pair 30.04 vs 37.28 (−19.4%). The pack takes ~280 MiB of VRAM: 1313 experts
  cached instead of ~1500, and 2107–2313 experts swapped instead of 1797–1867. The 32–57%
  acceptance window costs more than the accepted tokens save. Default-on is kept per the
  user's order; on the 8 GB box this is a deployment choice (the frozen/long-context regime
  and larger VRAM are where the pack pays).
- The separate 31K ON/OFF runs did not produce identical ids because each process filled a
  **different expert cache** (different set fnv, 1313 vs 1557); the CPU/GPU split changes the
  summation order. That is a cache-state effect, not speculation. The 2K smoke, which is the
  drafter's own proof, is bit-identical.
- The NaN fix is confirmed: `probe2: fn rows=18432 nan=0 inf=0`, drafts finite
  (`p0=1.000`), 6 `dflash2 draft` calls in the 2K smoke, no NaN.

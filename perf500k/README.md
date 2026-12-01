# perf500k: scripts from the 50 tok/s sessions (copy)

Copied on 30 Nov 2026 from the scratch folder `/tmp/poly-500k.fXqcjm/perf500k`.
macOS deletes files in `/tmp` that are not used for three days, so the scripts are kept here too.
Nothing in this folder is used by the engine on the PC. The PC has its own copies in `D:\perf500k`.

| folder or file | what it is |
| --- | --- |
| `patches/patch1_decode_stats.py` | prints the speed of the generation part only (`STRATA_DECODE_STATS=1`) |
| `patches/patch2_route_trace.py` | records which experts each token uses (`STRATA_ROUTE_TRACE`) |
| `patches/patch3_zha_time.py` | times the sparse-attention steps (`STRATA_ZHA_TIME`) |
| `patches/patch4*_oracle_tap.py` | writes the inputs that Betelgeuse's routing predictor needs (`STRATA_ORACLE_TAP`) |
| `oracle/` | the NumPy port of Betelgeuse's I2O2 routing predictor, its two weight files, and tests |
| `eval_oracle.py`, `eval_variants.py`, `eval_diag.py` | offline tests of the predictor against a route trace |
| `bench/` | run scripts for the benchmark runs on the PC (run-arm, seq-*, lock and restore scripts) |
| `tools/` | GGUF reader and tokenizer helpers used to build the prompts |
| `dl_v3_*.sh`, `hunt_diff.py` | download and byte-compare helpers for the v3 model file |

All patches are opt-in. With the environment variables unset, the engine behaves as before.

Checked on 30 Nov 2026 in this folder: `python3 test_i2o2.py` passes (8 of 8 groups), and the port is
bit-exact against Betelgeuse's compiled C++ (`clang++ -O2 -std=c++17 -o /tmp/ref_harness ref_harness.cpp`,
then `ref_compare.py` as described at the top of that script: `RESULT: PASS (bit-exact)`).

Not copied: `traces/` (169 MB) and `fixtures/` (127 MB). The test prompts are in `../fixtures/`.
The run outputs and traces are on the PC in `D:\perf500k\runs`.

Status of the work: `../session-analysis/PERF500K_SESSION_ANALYSIS.md`.

Added 1 Dec 2026 by the fork that works on the engine speed (`session-analysis/V3_SPEED_LOG.md`):
`bench/v3s_*.py` and `v3s_*.ps1` (file scan and repair tools, the test-copy builders, the GPU window runner with its
watchdog, the trace analysers, the CUDA launch probe) and `engine-include/strata/poly/kernels.hpp` (the header the
local source copy lacked). `engine-src/poly` now also carries the fork's engine changes; the built copy is the
worktree `D:\PolyStrata-v3`.

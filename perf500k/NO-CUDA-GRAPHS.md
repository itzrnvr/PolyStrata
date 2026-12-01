# CUDA graphs are banned on this machine

Set by the owner on 30 Nov 2026. This applies to every copy of the PolyStrata engine on this PC.

## The rule

Do not use CUDA graphs, and do not turn them on as an optimisation.

- No `--graphs` on the command line.
- No `o.graphs = true` in code, and no change of the default in `engine/src/poly/engine.hpp` (`Options::graphs`).
- No new `cudaStreamBeginCapture`, `cudaGraphInstantiate`, `cudaGraphLaunch` or `grab(...)` calls.

## The reason

On this PC (HP OMEN 16, Ryzen 7 6800H, RTX 3070 Ti Laptop with 8 GB), CUDA graphs destabilise the system into a
hard crash or reboot. The owner has seen this more than once.

## State on 30 Nov 2026

- `D:\PolyStrata-500k` (branch `perf/inkling-500k`): the default is off since 30 Nov 2026, set by
  `patches/patch5_no_cuda_graphs.py`. `--no-graphs` is the default. `--graphs` is an opt-in, and its help text says
  that it is banned here.
- The live server (`D:\PolyStrata-deploy\config\release.json`) passes `--no-graphs`.
- Every other checkout still has the old default, which is on. Pass `--no-graphs` whenever you run an engine that was
  built from them.

## What this costs, and what to do instead

With graphs off, every token pays its kernel-launch time. Measured once on 28 Nov 2026 at a 500K context: about
6 ms per token of launch time. So the lever is fewer and bigger launches per token, not graphs.

## Also fixed on this PC

- No changes to CPU or GPU power settings. The PC is limited on purpose, to keep temperatures low.
- No changes to the fan controller: OmenMon, and OmenDash in `D:\FanControl`.

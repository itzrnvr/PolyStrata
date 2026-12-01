## CUDA graphs are banned on this machine

Owner's rule, set 30 Nov 2026. Details are in `NO-CUDA-GRAPHS.md` in this folder.

- Do not use CUDA graphs, and do not enable them as an optimisation: no `--graphs`, no `o.graphs = true`, and no
  new graph capture or replay calls.
- Reason: on this PC (HP OMEN 16, RTX 3070 Ti Laptop) CUDA graphs destabilise the system into a hard crash or reboot.
- State: `D:\PolyStrata-500k` has them off by default since 30 Nov 2026, and the live server passes `--no-graphs`.
  Every other checkout still defaults to on, so pass `--no-graphs` when you run an engine from one of them.
- Also fixed by the owner: no changes to CPU or GPU power settings, and no changes to the fan controller
  (OmenMon, and OmenDash in `D:\FanControl`).

# v3 speed work: log of the fork that works on the engine

Started 1 Dec 2026, 01:30 IST. Request: "work on the inference engine speedup of unbound v3".
Target: 50 tok/s (20 ms per token) after 500,000 input tokens, with CUDA graphs off, on the RTX 3070 Ti Laptop 8 GB
and the Ryzen 7 6800H. Model: the owner's `D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf`.

This fork keeps to its own places on the PC, so it does not step on the original session:
`D:\perf500k-v3\` (scripts, runs, logs), worktree `D:\PolyStrata-v3` (branch `perf/v3-speed`), lock owner `lane-v3speed`.
The original session owns `D:\PolyStrata-500k` and `D:\perf500k`.

## 1. The v3 file is damaged. That is why the engine crashed (1 Dec, 01:35 to 02:05 IST, no GPU used)

**Measured.**
- v3 and v2.1 IQ3_M have the same layout: 63 metadata keys (only `general.name` differs), 704 tensors, same types,
  shapes and offsets (`D:\perf500k\runs\gguf-dump.json`, `gguf-types.json`). So the engine reads the file correctly.
- 31 float32 tensors of v3 hold NaN and values near 3.4e38; v2.1 has none. Among them the router weights
  `ffn_gate_inp` of layers 10, 12 and 13, the loop controllers of layers 6 and 9, and convolutions of layers 6, 7, 9.
  A router fed with NaN hands out invalid expert numbers; the engine then reads an address that does not exist:
  "illegal memory access" with ZHA, exit code 0xC0000005 without it.
- The damage comes in 4,096-byte pages. Page detector (`v3s_pages.py`): 13,970 junk pages (57 MB) between offsets
  4.28 GB and 9.09 GB, 1.19 % of the pages there, in 1,598 clusters. 13,677 of them are byte copies of other pages
  of the same file (mostly 130 to 370 MB away): valid pages were written at wrong offsets, and the real content of
  those positions is missing. There are no runs of zero bytes and the file is not sparse.
- 4,652 further groups of identical, clean-looking pages exist; 4,604 of them lie inside the same span. These are
  misplaced pages too, but no local detector can mark them. So a repair of the visible junk alone would stay wrong.
- Publisher's copy, fetched for a few pages (about 64 KB): at every damaged router page it holds clean weights
  (largest value 0.06 to 0.36, no NaN). An undamaged page is identical in both copies.
- Link to the publisher at 02:00 IST: 5.8 MB/s on one stream, 6.5 MB/s on four.
- The other model files are clean by the same detector: v2.1 IQ2_M, v2.1 IQ3_M, MXFP4: 0 junk pages (the quantized
  types of IQ2_M and MXFP4 are not all covered by the detector; every float tensor is).

**Not known.** How the pages were misplaced (the file's last write is 28 Nov 07:15 IST; the download is not in the
Codex threads). Whether the damage ends at 9.09 GB: every sign of it lies inside the span, but only the whole-file
hash can prove it.

**Decision asked of the owner at 01:57 IST** (the owner had said before not to spend time on a download of the
publisher's copy): repair the damaged span (bytes 4.0 to 9.5 GB, 5.5 GB, about 15 minutes), download the whole file
(about 35 to 40 minutes), or no download. Tool: `perf500k/bench/v3s_repair.py` (modes plan, span, full, sha, restore).
It backs up the old bytes before it writes and checks the whole file against the publisher's published SHA-256
`7744ceb97e843007661a7195a0bc9fbea1080fd8431f72ec080b6126feaf0884`.

## 2. Engine work

- Worktree `D:\PolyStrata-v3`, branch `perf/v3-speed` at `37e10d8`, with patches 1 (decode stats), 2 (route trace),
  3 (ZHA timing) and 5 (CUDA graphs off by default). Build started 02:02 IST at four jobs into `engine\build-v3`.
- Runner for GPU windows: `perf500k/bench/v3s_run.py`. It stops the live server, takes the lock as `lane-v3speed`,
  runs one measurement, and always starts the server again. Watchdog, written to `<tag>.mon.csv` twice a second:
  stop on a charger power drop (or when the charger stays away for N seconds: `--ac-policy abort-after:N`), stop at
  CPU 93 C or GPU 83 C for 10 s, stop under 1,536 MiB free RAM for 20 s.

Scripts in this folder: `perf500k/bench/v3s_*.py` and `v3s_*.ps1`. Scan outputs on the PC: `D:\perf500k-v3\scan-*.json`,
`pages-*.json`, `damage-v3.json`, `map-v3.json`, `dups-v3.json`.

## 3. What a kernel launch costs on this PC (1 Dec, 02:13 IST; a 12-second CUDA probe beside the running server, no model)

Probe: `perf500k/bench/v3s_probe.cu` (built with `v3s-probe-build.bat` on the PC). It mimics the engine's doorbell.
Traced once with Nsight Systems 2025.3.2 (`nsys profile -t cuda`), which works from the SSH session.

| Measurement | No worker threads | 11 workers, normal priority | 11 workers below normal, main above | 11 workers kept off CPUs 0 and 1, main pinned to CPU 0 | 6 workers |
| --- | ---: | ---: | ---: | ---: | ---: |
| CPU cost of one kernel launch | 9.73 us | 13.00 us | 12.52 us | 47.58 us | 10.82 us |
| GPU time per tiny kernel, back to back | 9.15 us | 11.71 us | 11.19 us | 24.45 us | 10.15 us |
| Kernel that reads 2 MB | 10.29 us | 11.57 us | 11.48 us | 32.30 us | 11.36 us |
| Kernel that reads 27.5 MB | 80.62 us (341 GB/s) | 80.01 us | 80.00 us | 84.13 us | 80.07 us |
| Doorbell round trip, no CPU work | 20.21 us (GPU waits 0.79 us) | 22.93 us | 28.97 us | 98.93 us | 19.28 us |
| Doorbell with 120 us of CPU work | 133.41 us (GPU waits 119.17 us) | 141.80 us | 139.46 us | 197.89 us | 136.28 us |

Other calls on the CPU: `cudaEventQuery` 0.11 us, `cudaEventRecord` 0.31 us, `cudaStreamQuery` 0.23 us,
`cudaMemsetAsync` of 9 KB 8.78 us, a 64-byte copy to the host 10.98 us. Two threads that each launch on their own
stream: 10.21 us per launch in total, so a second launching thread brings nothing. Graphics clock during the probe
1,635 MHz at 35 to 38 W of a 90 to 100 W limit; GPU 57 to 60 C. Hardware-accelerated GPU scheduling is on
(`HwSchMode = 2`). In the trace a tiny kernel runs for 1.63 us; the rest of the 9 us is the GPU waiting for work.

**What it means.**
- Every GPU operation costs about 10 us on the CPU on this PC, whatever kind it is. With graphs off a token makes
  about 40 GPU operations in each of its 48 layer visits (about 1,900), so about 19 ms of a 38 ms token is spent
  launching. That is the largest single cost, and it is why CUDA graphs helped.
- The doorbell handshake itself costs under 1 us of true waiting. Its cost is two launches and the CPU expert time,
  which the GPU waits out in full.
- The GPU memory is fast enough when the GPU is not starved: 341 GB/s on a plain read.
- Fewer worker threads help the launching thread a little (11 workers: 13.0 us a launch; 6 workers: 10.8 us).
- Thread priority changed nothing. Pinning the launching thread to CPU 0 made launches four times slower: do not do it.

**Consequence for the plan.** With graphs banned the number of GPU operations per token has to fall by about three
times, to about 600, and the CPU expert time has to be cut or overlapped. Rough floor with 600 operations:
6 ms of launching, about 4 ms for the attention weights (1.32 GB a token at 341 GB/s), 1.5 ms for the experts in
VRAM, 1.1 ms for the output head (380 MB), plus the exposed CPU expert time (5.9 ms measured at 500K). That is
about 19 to 20 ms a token if the fused kernels keep full memory speed: the target is in reach on paper, not yet
in a measurement.
Three helpers are listing the GPU operations of one layer visit from the source (attention part, the ZHA step, the
expert step and the per-token overhead) so the small consecutive ones can be fused.

## 4. First trace of the real engine (1 Dec, 02:35 to 02:45 IST)

**Test copy of the v3 file.** `D:\perf500k-v3\v3-zeroed-test.gguf`: the owner's v3 file with its 13,970 junk pages set
to zero (`v3s_fixture.py`). The original is untouched. The copy is used only to run the engine until the real file
is repaired: its activations are still NaN in places (the misplaced pages that look valid), so its text is one
repeated padding token. It is good for kernel traces; for token-by-token parity tests `v3s_fixture2.py` also zeros
the pages of every identical-page group and of the 31 float tensors that held garbage.

**Engine weakness found and fixed** (`kernels.cu`, `route_kernel`): when a layer's router scores are all NaN, no
comparison is true and the pick stays at its start value `n_expert` (128). That id was used unchecked by the slot
table on the GPU ("bell_add: an illegal memory access") and by the CPU thread (`0xC0000005`). The damaged v3 file
crashed through this hole. Fix: such a pick becomes expert 0 with weight 0; the line never runs on healthy weights.
With it, the damaged copy runs (exit 0).

**A fresh build folder lacks four CUDA runtime DLLs** (`cublas64_13.dll`, `cublasLt64_13.dll`, `cudart64_13.dll`,
`nvblas64_13.dll`); the engine then fails to start with `0xC00004BC`. Copied from the 500k build folder into
`D:\PolyStrata-v3\engine\build-v3`.

**Runs (test copy, 2K prompt, 128 new tokens, graphs off, my build `4257035E` plus the router fix).**
- Plain: exit 0, 21.2 s; `decode-stats produced=128 tok_s=42.18 gpu=48650 cpu=118 cpu_ms_per_token=0.245
  swapped=325`. 23.7 ms a token. Not a v3 speed number: the copy routes almost everything to one expert, so the CPU
  experts are 0.2 ms a token (5.9 to 11.7 on a healthy model). It shows the cost of the engine's own GPU work and
  launches when the CPU experts are absent.
- One traced run was stopped by the watchdog: the charger dropped at 02:40:20 (the PC went on battery); the server
  came back by itself. The retry ran: Nsight Systems trace `D:\perf500k-v3\runs\fx2-nsys.sqlite` (36 MB).

**The trace, decode part only (127 tokens after the prompt; `timeline.py`).**
- 1,343 kernel launches a token (46 kinds), 49 `cudaMemsetAsync`, 10 copies. Under the tracer 27.6 ms a token;
  the GPU runs kernels for 16.75 ms of it (61 %); the gaps between kernels add up to 10.9 ms (median 2 us,
  90 % below 25 us). `cudaLaunchKernel` costs 13.1 us of CPU time under the tracer (9.7 measured without).
- GPU kernel time a token: experts in VRAM 5.0 ms (`mmvq_slots_kernel` 3.07 at 64 us a visit,
  `native_mmvq_slots_kernel` 1.94 at 40.5 us); attention projections about 3.5 (`native_small_mmvq_many_kernel`
  2.10 at 43.8 us, `native_small_mmvq_kernel` 0.84); output head 1.05 (`native_q6_k_mmvq_kernel`, one launch);
  loop controllers about 1.7 (`ink_ctrl_down_kernel` 1.15 at 23.9 us a visit: about 74 GB/s);
  sparse attention 1.4, of which `zha_pick_select_dec_kernel` 0.77 (8 calls at 95.7 us: thread 0 loops over every
  chunk slot); sliding-window attention 1.0 (4 kernels a visit); the rest are about 25 small kernels a visit of
  2 to 14 us.

**Corrected picture.** The GPU is not mostly idle: it works about 17 ms a token, close to the 20 ms target before
any CPU expert time. Each small kernel costs about 10 us all told (its run time and the gap before it).

**Levers, by expected size.**
1. Fuse the small kernels of a visit (about 25 of them) into a few: roughly 8 ms a token.
2. `zha_pick_select_dec_kernel`: count in parallel: about 0.7 ms.
3. Doorbell server thread, so the CPU expert time (5.9 ms on a healthy model) leaves the launching thread.
4. Controllers: `STRATA_INK_FAST_CTRL=1`, or a better `ink_ctrl_down`: up to about 1 ms.
5. Dead work in the doorbell path: the host copy after the router (48 a token), the zeroing of the expert sum (48
   memsets), `count_picks` (48), and the tail launched after the wait.

## 5. First engine changes and what they gave (1 Dec, 02:50 to 04:20 IST)

All numbers below come from the test copy of the v3 file (section 4), 2K prompt, graphs off. They measure the engine's
own GPU work and launches. They are not v3 speed results, and this copy has almost no CPU expert work (0.13 to 0.3 ms
a token), so nothing here shows the CPU expert side. Identical runs spread by 3 to 6 tok/s (41.5 to 47.8 for the same
build), and the expert cache adapts with the timing, so counters are no parity check on this copy.

**Changes, in `D:\PolyStrata-v3`, branch `perf/v3-speed`, commit `b7bfcbf`** (exe sha256 `3E19613D`).
1. `route_kernel` (kernels.cu): a pick that nothing wins (all scores NaN) is expert 0 with weight 0. Before: id
   `n_expert`, used unchecked, which crashed the process on the damaged file.
2. `zha_pick_select_dec_kernel` (inkling2_zha.cu): the selection's count over all threads. It was one thread walking
   every chunk slot: 95.7 us a call, 8 calls a token. Now 16.0 us.
3. The doorbell path of a one-row call: `moe_router()` leaves out its copies of the scores and of the input to the
   host (nobody read them), `moe_shared()` leaves the zeroing of the experts' sum to the ring, and `bell_ring_full()`
   counts the picks in the same launch (`count_picks()` was its own). `doorbell_route(L)` decides; `run()` and
   `step()` make the copies again when the card cannot route a layer after all.
4. `STRATA_BELL_THREAD=1` (opt-in): the doorbell's host side on a thread of its own (`bell_thread_loop()`), so the
   launching thread never waits at a ring. Used in `run()` (`bell_layer()`, `bell_answered()`) and in `step()`.

**Trace before and after 1 to 3** (`D:\perf500k-v3\runs\fx2-nsys.sqlite`, `p1-nsys.sqlite`), a token:

| | before | after |
| --- | ---: | ---: |
| kernel launches | 1,343 | 1,247 |
| `cudaMemsetAsync` | 49 | 1 |
| pick kernel, a call | 95.7 us | 16.0 us |
| GPU kernel time | 16.75 ms | 15.92 ms |
| wall, no tracer | 23.0 ms (43.5 tok/s) | 21.5 ms (46.4 tok/s) |

**Why the thread.** The trace of one visit showed two gaps that were not launch cost: the launching thread learned
that the GPU was past a ring 35 to 55 us late (the Windows driver reports the event late), then took 20 to 28 us more
before the next visit's first launch. About 65 us at each of 48 doorbells: near 3 ms a token. And on a healthy model
the same thread also computes the CPU experts there (5.9 ms a token on v2.1 at 500K).

**Trace with the thread** (`p4t-nsys.sqlite`): the gaps after a doorbell are 1.7 us and 1.6 us; `cudaEventQuery`
calls a token went from 5,453 to 3; GPU idle a token under the tracer from 9.0 to 6.4 ms.

**Measured, 128 new tokens, thread off / on:**

| build | off | on |
| --- | ---: | ---: |
| before changes 1 to 3 | 43.5 | |
| after 1 to 3 | 46.4, 46.4 | |
| after 1 to 4 | 45.1, 41.5, 44.9, 46.4 (mean 44.6) | 47.8, 46.5, 47.3, 47.7 (mean 47.3) |

With 256 new tokens: off 47.8, on 48.9. So the thread gives 1 to 2.5 tok/s on this copy. Its other effect, taking the
CPU experts' own time off the launching thread, cannot show here and is not measured.

**Two bugs of mine, found by the watchdog and fixed the same hour.**
- The thread was switched off at the end of a call while rings were still on their way (`run()` returns before the
  GPU is past its last ring; `step()` syncs first). Nobody answered, the GPU's wait-kernel spun (100 % utilisation at
  38 W), and the runner stopped the run after 6 minutes. Fix: `bell_thread_pause()` first waits for the GPU to pass the
  last ring.
- The process did not end: the thread slept on its "on" word and the quit went out through another word, so the
  wake-up was lost. Fix: the quit goes through the word it sleeps on.
- Runner: a stop killed the tracer only, and the engine under it stayed on the GPU, so the server's start script
  refused. The live server was down from 03:16:40 to 03:22:10. Fixed: the runner kills the process tree, sweeps for an
  engine of its own executable before it releases the lock, and retries the server start once.

**`STRATA_INK_FAST_CTRL=1`:** 46.4 to 47.4 tok/s in one pair, inside the run-to-run spread. The plan says it changes
rounding. Not used; a quality question for the owner.

**Where a token is now** (test copy, 2K, thread on, about 20.4 to 21.2 ms): GPU kernel time 16 ms of which experts in
VRAM 5.0, attention weights about 3.5, output head 1.05, controllers about 1.7, attention steps 2.4, small kernels
about 2.4; then about 4 to 5 ms of gaps. The launching thread's own time is close to the GPU's now.

**Next, in order.**
1. Fuse the small kernels of a visit (about 20 launches of 2 to 16 us): router with pick and ring, the four
   sliding-window attention kernels, mix with norm, the activation into the down product, the sum into the add. Each
   removed launch is worth about 10 us of GPU time and gap.
2. The controllers (`ink_ctrl_down_kernel` at 74 GB/s): about 1 ms.
3. The expert gate and up product (285 GB/s against 358 for the down product): about 0.4 ms.
4. Then the CPU expert side, which needs a healthy model.

**The charger rule, refined by this fork (the owner can overrule it).** Of about 6 charger drops in 80 minutes, 3 fell
inside traced runs of 40 seconds each: GPU load provokes them. They last 1 to 3 s. Both crashes of 28 and 29 Nov
followed a loss that stayed (one never returned, one lasted 15 minutes). So the runner now stops a run when the charger
stays away for more than 3 seconds (`--ac-policy abort-after:3`) and logs every short drop. The strict rule had stopped
3 of 4 traced runs.

**To remember before the repair.** The test copy `D:\perf500k-v3\v3-zeroed-test.gguf` takes 13.26 GB; D: has 3.8 GB
free. Delete it first: the span repair needs 11 GB.

## 6. 1 Dec, 11:41 IST: the owner's decision on the model file

The owner: the newest revision in the repository is v3.1; delete the damaged file and download the latest IQ3.

- Repository `nokeepai/Inkling-2-Mini-Unbound-GGUF`, main branch: `Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf`,
  13,258,938,528 bytes, SHA-256 `83e6e3e151a1be296c26fcda1927ec15cb3d8d6a58e2803070b8784a11d73706` (the publisher's
  `SHA256SUMS`). Same size as v3 and v2.1, so the same layout. The readme: v3.1 was released on 30 Nov; v3 sometimes
  looped, v3.1 trains the Prime add-on 20 more steps against loops; same starting model and size.
  (The damaged copy's hash `4F08A788...` matched no file in the repository; the publisher's v3 IQ3_M is `7744ceb9...`.)
- Deleted at 11:41:43 on the owner's instruction: `D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf`
  (13.26 GB, written 28 Nov 07:15) and the fork's test copy `D:\perf500k-v3\v3-zeroed-test.gguf`. The scan results
  of the damaged file stay in `D:\perf500k-v3\` (`scan-v3.json`, `pages-v3.json`, `damage-v3.json`, `map-v3.json`,
  `dups-v3.json`). D: had 3.5 GB free before and 28.2 GB after.
- Download started at 11:41:43 with `v3s_download.py`: 5 parts by range requests, each moved into its place in
  `Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf.part` as soon as it is complete, then the whole file's SHA-256 against the
  publisher's; only then is it renamed to its final name. Progress in `D:\perf500k-v3\dl\progress.txt`.
- The second question of the night (v2.1 IQ3_M for token checks only) is settled by this: the healthy v3.1 file is the
  reference for every token check from now on. v2.1 IQ3_M is not needed for it.

## 7. 1 Dec, 12:00 to 12:35 IST: v3.1 downloaded, checked, first runs

- Download done at 12:01:06 after 19.1 minutes; SHA-256 `83e6e3e151a1be296c26fcda1927ec15cb3d8d6a58e2803070b8784a11d73706`,
  the publisher's. `D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf`.
- Page scan (`v3s_pages.py`): 0 junk pages. Against v2.1 IQ3_M (`v3s_check_model.py`): same 63 metadata keys (only the
  name differs), same 704 tensors (names, types, shapes). Identical bytes: routers, loop controllers, FFN mix and
  convolution, output head, token embedding. Different: the six main attention matrices of all 24 layers (144 tensors)
  and every expert tensor (48).
- The ZHA reference file (`D:\PolyStrata-deploy\zha\inkling-2-mini-refs-c64-r4.bin`) was trained for the base Inkling 2
  Mini (`docs/INKLING_ZHA.md`); the deploy used it with v2.1, whose attention differs from the base model too. So v3.1
  is in the same position. No tool to rebuild it is in this checkout. A quality item, not a speed item.
- First engine run on v3.1 (my build, graphs off, doorbell thread off, natural cache, 2K prompt, 256 new tokens):
  exit 0, **31.64 tok/s**, `gpu=88398 cpu=9522 cpu_ms_per_token=10.287 swapped=1324`. The output is coherent text
  that continues the prompt (122 distinct tokens in 256).
- Two more fusions are in the build (not yet measured on a healthy model): `bell_sum_add()` (the experts' sum and
  the wait for the host's experts in one launch) and `route_rows_ring()` (the pick and the ring in one launch).
- **A slip of mine, repaired.** My decode tool wrote its text under the input's own name and overwrote the prompt file
  `D:\perf500k\fixtures\ids-smoke2k.txt`. Restored from `D:\perf500k\runs\tiny-2048.txt` (the earlier sessions' copy of
  the same 2,048 ids): 10,924 bytes, SHA-256 `6ef9ce711e7476143464d715331c0aa3bdf3c65ee2f7c82d54946d68f4f449f7` on both,
  and the decoded text has the hash of the text kept from before the overwrite. The tool now writes `<file>.decoded.txt`.

## 8. 1 Dec, 12:30 to 13:30 IST: first numbers on v3.1, threads, parity, the routing oracle

All on `Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf`, 2K prompt (`ids-smoke2k.txt`, restored, see section 7), graphs off,
natural cache, my build with the two fusions `bell_sum_add()` and `route_rows_ring()` (1,153 launches a token).

**Speed.**

| setting | whole run | 512-token windows |
| --- | ---: | --- |
| 2,048 tokens, doorbell thread off | 36.9, 37.5 tok/s | 33.9 to 40.0 (first window slowest: 1,600 swaps) |
| 2,048 tokens, doorbell thread on | 39.2, 38.7 tok/s | 35.9 to 41.0 |
| 2,048 tokens, expert set frozen (v2.1 profile), off / on | 28.2 / 31.3 | 26.4 to 33.0 |

Steady state at 2K: about 39 tok/s off and 41 tok/s on (24.5 ms a token with the thread on).

**Worker threads** (512 tokens, thread on): 8: 36.0, 9: 35.8, 10: 36.2, 11: 36.9 / 37.0 / 36.7, 14: 34.3, 15: 31.4.
11, the benchmark's value, is the best.

**Where a token goes with the thread on** (trace `t1-nsys.sqlite`, warm 255 tokens, under the tracer: 26.8 ms a token):
GPU waiting at the doorbells for CPU experts 4.58 ms (15.5 visits a token wait, 283 us each on average); GPU
computing 16.2 ms (experts in VRAM 5.5, attention weights 3.0, controllers 1.5, output head 1.06, attention steps
1.3, the rest small kernels); gaps 6.05 ms. CPU expert uses: 21.1 a token (11 % of the picks): 33 % in layers 0 to 5,
30 % in the looped core, 37 % in layers 18 to 23. One expert on the CPU costs 230 to 420 us (gate and up 160 to 330,
down 60 to 110): the 3-bit decode on one core runs at about 1.5 GB/s, so the job is compute-bound, not bandwidth-bound.

**Token checks.** Thread off against on, back to back with the expert set frozen: 128 of 128 tokens identical, and all
3,766 CPU expert jobs identical in layer, experts, input sum and output sum (`STRATA_BELL_TRACE=<file>`, one line a
job). But two runs of the same setting also differ from each other (thread off against off: from token 25; natural
cache, from 57): the engine is not repeatable to the bit from run to run on its own (the plan says so for the sparse
attention: the order of the chunks it reads can vary). A token check is therefore only a pair of runs back to back, or
a run without the sparse index.

**Heat.** The third of three back-to-back 90-second runs with the expert set frozen (twice the CPU experts) was
stopped by the watchdog: CPU 93 C for 10 s. The fan guard had forced the fans to maximum from 85 C on. Changed: the
runner's CPU limit is 88 C (the fan guard's critical value), and the A/B scripts wait for 72 C before each run.

**The routing oracle (Betelgeuse I2O2), tested on v3.1.** Capture `cap1.taps` + `cap1.routes.csv` (2,048 tokens,
natural cache), bias from v3.1's routers, `eval_oracle.py` (the "coda" head, layers 18 to 23, 7.7 CPU uses a token):
recall of the CPU uses 8.9 % at 21.1 candidates a token; median per-token recall 0. Of the experts a token uses, the
median rank in the oracle's scores is 19 of 128; of the missing ones 37. Uploading its best 4 a layer (24 uploads,
93 MB of PCIe a token) would catch 9.6 % of the CPU uses (0.74), saving about 0.2 ms. "Same experts as the token
before" catches 15.5 % without any predictor. The predictor was trained on the base Inkling 2 Mini; v3.1 changed its
attention and experts. Not integrated: the uploads cost far more than the waits they would save.

**What this says.** On the real model three things cost: the doorbell waits for CPU experts (4.6 ms), the GPU's own
work (16 ms) and the gaps (about 4 ms without the tracer). The misses are the rarely used experts: not predictable
and not fit for VRAM. The lever that avoids all three at once is checking more than one token per pass: the dense
work and the launches are paid once per pass. Per step of two tokens, on paper: doorbell waits about 6.4 ms (both
tokens' misses in one job), dense GPU work about 11 ms, expert products 5.5 ms, gaps about 4 ms: 14 ms a token if
both guesses are right, about 17 ms at 1.5 tokens a step. Not measured. The engine has the machinery (`--window`,
`--lookup`, `--draft-model`); the lookup did not switch on in my runs (it is disabled while the cache swaps), and the
earlier DFlash2 attempt lost 160 experts of VRAM and fell to 10.29 tok/s with graphs on.


## 9. 1 Dec, 14:35 to 14:56 IST: Part 2 — multi-row cached ZHA + rollback-safe decode (`STRATA_ZHA_MULTI`)

Commit `714c2b9` on `perf/v3-speed` (`D:\PolyStrata-v3`), patch `perf500k/patches/patch6_zha_multi_row.py`. Opt-out A/B
switch: `STRATA_ZHA_MULTI=0` (default `1`).

**Three ZHA bugs fixed for multi-row speculative verify (`rows = 2..8`):**
1. `inkling2.cpp` (`zha_scratch` / `zha_attention`): sized `zwd_` for `clamp(opt_.window, 4, 8)` rows and lifted
   `small` from `n == 1` to `n <= zdec_max` when cached multi-row decode is active, preventing `zha_widen()` (which
   shrank the expert cache) on every verify step.
2. `inkling2.cpp` (`zha_attention`, `pos_ != S.zpos`): speculative rollbacks (`pos_ > 0 && S.zpos > pos_` within the
   draft window and well inside `zring_`) no longer wipe `S.zcache` or run the ~1,000-row PCIe `q4_to_q8` ring refill.
   If a rollback crosses a 64-token chunk boundary (`old_built > S.zbuilt`), only chunks `>= S.zbuilt` are evicted via
   `zha_cache_evict_from()`.
3. `inkling2_zha.cu/.hpp`: lifted `cached` / `dec` from `rows == 1` to `rows <= 8` (`per in 2..3`, `1 + max_sel <= P`),
   leaving `rows == 1` kernels untouched and adding multi-row kernels: `zha_score_dec_multi_kernel` (reads `khat` once
   across all `rows` tokens), `zha_pick_select_dec_multi_kernel` (joint top-B group selection with cache stickiness,
   guaranteed `<= P` slots), `zha_tail_dec_multi_kernel` (overlapped with side-stream `fill`), and
   `zha_exact_dec_group_multi_kernel` / `zha_exact_dec_multi_kernel` (`grid=(rows, segs, group)` for L2 reuse, shared
   `fr_0 = zha_far(pos)` with per-row causal mask `j <= pos + t`).

**Verification on `Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf` (`--no-graphs`, `ids-smoke2k.txt`, `inkling-dflash2-q4.pack`, `STRATA_DF2_HEAD=native`, `STRATA_BELL_THREAD=1`):**
- Debug smoke (`zm_dbg`, 32 tokens, `STRATA_ZHA_DEBUG=1`): exit 0, `ZHA-PATH rows=7 pos=2048 cached=1 dec=1`, zero
  `ZHA-TRAP`, zero `ZHA-FAULT`, zero `widen`.
- Controlled parity (`parity_zha_multi.ps1`, 64 tokens, `STRATA_FREEZE_EXPERTS=1`, `STRATA_GPU_EXPERTS=850`,
  `STRATA_ROUTE_TAIL_SKIP=0`): **`zp_plain` vs `zp_on8` = 64/64 identical** (vs old `zp_off8` diverging at 22/64;
  `zp_on4` 36/64).
- 256-token cold-cache A/B at 2K (`ab_zha_multi.ps1`, CPU max 75–81 °C, live server restored):
  - `zm_off` (`STRATA_ZHA_MULTI=0`, `window=8`): **25.61 tok/s**, 889 experts in VRAM, 78/155 accepted (50.3%).
  - `zm_on` (`STRATA_ZHA_MULTI=1`, `window=8`): **33.25 tok/s (+30%)**, 958 experts in VRAM, 144/226 accepted (63.7%).
  - `zm_on4` (`STRATA_ZHA_MULTI=1`, `window=4`): **33.24 tok/s (+30%)**, 963 experts in VRAM, 114/219 accepted (52.1%).
  - `zm_plain` (plain 1-token): **35.29 tok/s**, 1090 experts in VRAM.

**What remains for DFlash2 to beat plain and hit 50 tok/s:**
- Part 1 VRAM reclaim: `zm_on` still ran with 132 fewer VRAM experts than `zm_plain` (958 vs 1090), adding ~3 ms/tok of
  CPU expert time (`cpu_ms_per_token=12.99` vs `10.00`).
- Synchronous `route_wait` on multi-row verify (`Engine::moe` line 5313): `zm_on4` spent **2.84 ms/token** in
  `route_wait_ms` vs `0.00 ms/token` on `zm_plain` (`STRATA_BELL_THREAD=1` only covers `n == 1`).
- Steady-state (warm cache, 2,048 tokens) and long-context (128K/500K, where ZHA has 2K–8K far chunks instead of 15)
  measurements with `STRATA_ZHA_MULTI=1` are next.


## 10. 1 Dec, 15:06 to 15:20 IST: Part 1 — VRAM reclaim for DFlash2 (+192 GPU experts, 47.21 tok/s cold at 2K)

Commit `11f4e67` on `perf/v3-speed` (`D:\PolyStrata-v3`), patch `perf500k/patches/patch7_part1_vram_reclaim.py`.

**Changes:**
1. **Host-pinned selector codebooks (`STRATA_DF2_HOST_CB=1`, default on):** `candidate_selector.predecessor_codebook`
   and `successor_codebook` (55.2 MiB total) are allocated in mapped pinned host RAM instead of `blob_` VRAM
   (`df2_select` reads only 16 rows / ~2.3 KB per draft token).
2. **BF16 DFlash2 KV ring (`STRATA_DF2_KV_BF16=1`, default on):** `kring_[0..4]` and `vring_[0..4]` stored as BF16
   (`uint16_t`), halving ring VRAM (80.6 -> 40.3 MiB) and halving KV DRAM bandwidth in `attn_part_tc_bf16_kernel`
   (which already ran BF16 Tensor Core MMA).
3. **Graph-free eager DFlash2 by default:** `Dflash2Drafter::draft_launch()` no longer captures or replays CUDA graphs
   unless `STRATA_DF2_GRAPHS=1` is explicitly set, honoring the owner's no-CUDA-graphs policy on this PC.
4. **Lower `--vram-reserve-mib` clamp for `--no-graphs`:** `Engine::fill_expert_cache()` now clamps explicit
   `--vram-reserve-mib` at 64 MiB (instead of 256 MiB) when `--no-graphs` is active.

**512-token cold-cache A/B on `Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf` (`--no-graphs`, `ids-smoke2k.txt`, `ab_part1_vram.ps1`, CPU max 77–82 °C, live server restored):**

| Run | Speed (512 cold tok) | Experts in VRAM | CPU ms/tok | `route_wait` | Accepted / Guessed |
| --- | ---: | ---: | ---: | ---: | ---: |
| `p1_plain` (plain 1-token, doorbell thread on) | **36.91 tok/s** | 1,090 / 3,072 (3.9 GiB) | 8.95 ms | 0.00 ms | — |
| `p1_base` (DFlash2 + Part 2 ZHA, Part 1 off) | **35.67 tok/s** | 888 / 3,072 (3.2 GiB) | 15.45 ms | 1.80 ms | 306 / 435 (70.3%) |
| `p1_df2` (+ host codebooks + BF16 KV ring) | **33.79 tok/s** | 914 / 3,072 (+26 exp) | 12.79 ms | 3.56 ms | 259 / 545 (47.5%) |
| **`p1_full`** (+ `--vram-reserve-mib 96` + `STRATA_INK_ZHA_POOL=320`) | **47.21 tok/s (+28% vs plain)** | **1,080 / 3,072 (+192 exp, 3.9 GiB)** | **8.33 ms** | **3.82 ms** | **333 / 473 (70.4%)** |

- `p1_df2` gained exactly **+26 GPU experts** (~95.7 MiB, matching 55.2 + 40.3 MiB).
- `p1_full` gained **+192 GPU experts** (888 -> 1,080, matching plain's 1,090 within 10 experts), cut CPU expert time
  from 15.45 -> 8.33 ms/tok, kept acceptance at 70.4% (333/473), and jumped to **47.21 tok/s** even across the cold
  first 512 tokens (1,393 expert swaps included).
- Remaining visible bottleneck in `p1_full`: **3.82 ms/token** (`1.95 s` of `10.82 s`) spent in synchronous
  `route_wait_ms` inside `Engine::moe()` for multi-row verify steps (`STRATA_BELL_THREAD=1` only covers `n == 1`).


## 11. 1 Dec, 16:12 to 16:30 IST: Multi-row async doorbell MoE (`STRATA_BELL_MULTI=1`, 0.00 ms `route_wait`)

Commit `12fc884` on `perf/v3-speed` (`D:\PolyStrata-v3`), patch `perf500k/patches/patch8_bell_multi.py`. Opt-out A/B
switch: `STRATA_BELL_MULTI=0` (default `1`).

**Changes:**
- Bumped `kBellJobs` 32 -> 64 and added `rows` + `row[kBellJobs]` to `ExpertBell`.
- Extended `route_rows_ring` (1 warp/row across 256 threads for 1..8 rows), `bell_ring_full`, and `bell_sum_add` to
  support `rows = 1..8` (leaving `rows == 1` identical).
- Sized `g_` and `h_` in `Engine::shared_scratch()` for `max(buf_rows_, card_rows()) * 2 * n_ff_exp_` so multi-row
  `moe_card()` fits inside `scratch_few_`.
- Enabled `Engine::bell_on(n)` for `1 < n <= kCpuRows` (`n * n_used_ <= kBellJobs`), feeding `h_bell_->rows` and
  `h_bell_->row[j]` into `cpu_experts()` inside `bell_job()` on `STRATA_BELL_THREAD=1`, and skipping redundant
  `halves` / `like_alone` / `cudaEventRecord(ev_)`.

**Results on `Inkling-2-Mini-Unbound-v3.1-IQ3_M.gguf` (`--no-graphs`, `ids-smoke2k.txt`, `inkling-dflash2-q4.pack`, `ab_bell_multi.ps1`, CPU max 81–86 °C, live server restored):**
- **Controlled 64-token parity (frozen 850 experts, `--tail-skip 0`):**
  - `bm_p0` (`STRATA_BELL_MULTI=0`): 9.85 tok/s, `route_wait_ms = 4.570 ms/tok`
  - `bm_p1` (`STRATA_BELL_MULTI=1`): **10.87 tok/s (+10.4%)**, **`route_wait_ms = 0.000 ms/tok`**
  - **Parity `bm_p0` vs `bm_p1`: 64 / 64 identical.**
- **512-token cold-cache A/B (1,080 experts in VRAM, `--vram-reserve-mib 96`, `STRATA_INK_ZHA_POOL=320`):**
  - `bm_off` (`STRATA_BELL_MULTI=0`): **36.16 tok/s**, `route_wait_ms = 3.128 ms/tok` (289/517 accepted, 55.9%)
  - `bm_on` (`STRATA_BELL_MULTI=1`): **45.56 tok/s (+26%)**, **`route_wait_ms = 0.000 ms/tok`** (318/463 accepted, 68.7%)
- **2,048-token run (`bm_2k`, `STRATA_BELL_MULTI=1`, 1,080 experts in VRAM, CPU max 83 °C):**
  - Whole run: **74.13 tok/s**, `route_wait_ms = 0.000 ms/tok`, `cpu_ms_per_token = 4.330 ms`.
  - 512-token windows: **50.21** (1,554 swaps, 105 distinct tokens) -> **80.78** -> **92.24** -> **92.64 tok/s** (45
    distinct tokens/window in W2–W4 — greedy output entered a structured incrementing pattern, inflating W2–W4
    acceptance to 94.6%; W1's **50.21 tok/s** cold / ~69% acceptance is the honest non-repetitive 2K figure).

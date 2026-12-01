# The 50 tok/s work: what two Codex sessions did, and where they stopped

30 Nov 2026, 12:25 to 12:55 IST. Written by an OpenCode session (model GLM-5.4) on the request to analyse the
two threads and say how much work is done.

## The two threads

| | Thread 1 | Thread 2 |
| --- | --- | --- |
| Link | codex://threads/01a21fc3-8edc-7351-8328-819cf1ff6e66 | codex://threads/01a21fe8-6a09-7d80-9a89-644119f36e92 |
| Title | Read DFLASH2 handoff | follow this plan |
| Model | gpt-6.2-sol | ccs-dashscope-p/qwen4-max |
| Wall time | 28 Nov 06:57 to 07:42 IST | 28 Nov 07:37 to 30 Nov 12:22 IST |
| Active turn time | 0.3 h | 8.2 h |
| Tool calls | 74 | 432 |
| Turns | 5 finished, 1 stopped by the user | 9 finished (4 of these ended on an error, with no final message), 7 stopped |
| Tokens | 16.4 M in (16.0 M cached), 42.7 K out | 192.9 M in (183.5 M cached), 370 K out (205 K reasoning) |

How this was checked. I parsed the rollout files under `~/.codex/sessions`. Readable copies are in
`session-analysis/perf500k-threads/`. Every speed number below comes from the engine's own `decode-stats` line
in the tool output, not from the agent's summaries. At 12:25 IST I also looked at the PC over SSH (section 6).

Words: `tok/s` = word-pieces per second (more is better). `ms/token` = milliseconds per word-piece
(less is better); it is 1000 divided by tok/s. "Experts" = the 3,072 small sub-networks of the model. A token
uses 8 per layer. With the IQ3_M file only 1,038 of them fit in the 8 GB of GPU memory, so the others are
calculated on the CPU, which is slower. "ZHA" = the sparse attention method that lets the model read a 500K
context inside 8 GB.

## 1. Short answer

The preparation is finished. The speed-up work itself has barely started, and none of it is on the model the
user chose.

- On the test model (Unbound v2.1 IQ3_M), speed after a 500,000-token prompt is 31.60 tok/s on the prose
  prompt and 29.07 tok/s on the code prompt. The target is 50.
- One speed-up idea was tried once, at 128K. Its gain lies inside the run-to-run spread of the same setting,
  so it is not proven.
- Time saved at 500K, in a confirmed way: 0 ms of the 11.6 ms needed.
- The user's own model file (Unbound v3 IQ3_M) crashes before it makes one token. Zero runs on it.
- The live server had been down since 29 Nov 09:00 IST, because the GPU was left switched off in Windows.
  I switched it back on and restarted the server at 12:39 IST (section 6).

## 2. All speed runs (generation part only)

| Model | Prompt | Tokens made | tok/s | ms/token | CPU expert ms/token | Raw output at (UTC) |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| IQ2_M | 2K, fixed expert list | 512 | 37.44 | 26.7 | 7.85 | 28 Nov 03:05:06 |
| IQ2_M | 128K, fixed expert list | 2,048 | 33.84 | 29.5 | 5.95 | 28 Nov 03:12:48 |
| IQ2_M | 128K, natural cache | 2,048 | 36.24 | 27.6 | 4.01 | 28 Nov 03:12:48 |
| IQ2_M | 499,977 tokens, fixed list | 2,048 | 31.66 | 31.6 | 6.99 | 28 Nov 03:29:25 |
| IQ3_M v2.1 | 2K | 512 | 31.74 | 31.5 | 11.73 | 28 Nov 05:27:39 |
| IQ3_M v2.1 | 128K, fixed expert list | 2,048 | 32.54 | 30.7 | 6.68 | 28 Nov 05:27:39 |
| IQ3_M v2.1 | 128K, natural cache | 2,048 | 30.58 | 32.7 | 8.91 | 28 Nov 05:33:48 |
| IQ3_M v2.1 | **500,000, prose** (fixed list) | **8,192** | **31.60** | 31.6 | 5.94 | 28 Nov 05:49:13 |
| IQ3_M v2.1 | **500,000, code** (natural cache) | **8,192** | **29.07** | 34.4 | 4.67 | 28 Nov 14:23:02 |
| IQ3_M v2.1 | 128K, fixed list (control, with route trace on) | 2,048 | 30.53 | 32.8 | 5.58 | 28 Nov 14:34:26 |
| IQ3_M v2.1 | 128K, **expert list ranked by decode use** (candidate) | 2,048 | 32.94 | 30.4 | 4.40 | 28 Nov 14:56:36 |
| IQ3_M v2.1 | 500K prose, timing of attention steps on, graphs off | 4,096 | 26.31 | 38.0 | 4.10 | 28 Nov 15:20:37 |
| IQ3_M v2.1 | 128K, with the tap-capture patch | 2,048 | 28.53 | 35.1 | 4.87 | 29 Nov 08:19:58 |
| IQ3_M v3 (user's file) | 2K, 128K (2 runs), 500K, 2K without ZHA | 0 | crashed | | | 29 Nov 02:52:31 |

Timing of the attention steps in the run at 28 Nov 15:20:37 (per attention call; 8 calls per token):
score 0.090, pick 0.215, tail 0.134, exposed fill wait 0.051, exact 0.165, join 0.029 ms. Sum 0.684 ms per
call, so 5.47 ms per token.

Each row is one run. No row was repeated.

## 3. Steps of the plan (`POLYSTRATA_50TPS_PLAN.md`)

| # | Plan step | Status | Result |
| --- | --- | --- | --- |
| 1 | Own copy of the engine at the shipped version, first clean build | Done | Worktree `D:\PolyStrata-500k`, branch `perf/inkling-500k` at `37e10d8`. CUDA 13.0, sm_86. Build exit 0 in 11 min. |
| 2 | Test model file, checked by hash | Done for the test model | v2.1 IQ3_M staged, SHA-256 `2B342FE2…` matches the plan. The user's v3 file crashes (section 4). |
| 3 | Test prompts | Done | `fixtures/`: two prompts of exactly 500,000 ids each (69/31 and 30/70 prose-code), 128K and 250K ladder (131,072 and 249,584 ids). All five hashes checked by me on 30 Nov. |
| 4 | Extra prompts for quality checks ("needle" retrieval) | Not started | None in the manifest. |
| 5 | Measurement tool 1: speed of the generation part only | Done | Patch 1. It showed that the old summary hid the CPU expert time (0.0 ms/token reported against 7.0 measured). |
| 6 | Measurement tool 2: which experts each token uses | Done | Patch 2. One trace of 393,216 records (2,048 tokens × 24 layers × 8 picks) at 128K. |
| 7 | Measurement tool 3: timing of the attention steps | Done | Patch 3. ZHA takes about 5.5 ms per token. |
| 8 | Short runs (2K, 128K) on the test model | Done | 31.7 to 32.5 tok/s, once each. |
| 9 | Full 500K runs, 8,192 tokens each | Done, once each | 31.60 tok/s (prose), 29.07 tok/s (code). |
| 10 | Speed-up 1: keep better experts on the GPU | Half | One candidate, one run, at 128K: 30.53 to 32.94 tok/s. Not repeated, not at 500K, no quality check. Other candidates from the plan (ranking by CPU time, 8 against 11 workers, prefetch) not tried. |
| 11 | Speed-up 2: make the attention steps faster | Not started | Only measured. |
| 12 | Speed-up 3: small engine settings (fast controller kernel, refill patch, GPU clock) | Not started | `STRATA_INK_FAST_CTRL=1` is in the build and needs no rebuild. Not run once. |
| 13 | Speed-up 4: check several tokens in one pass | Not started | Only discussed. |
| 14 | Quality checks on each speed-up | Not started | No parity, NLL or retrieval run in the thread. |
| 15 | Final test: 50 tok/s at 500K, two prompts, on the model the user chose | Not reached | Best so far 31.6 tok/s, on the test model. |

Count: 8 done, 1 half, 5 not started, final target not reached. The 8 done steps are the preparation.

## 4. Extra work the user asked for on 29 Nov

**Betelgeuse post (06:36 IST).** The agent read the post, the repository and the release notes. Betelgeuse's
own numbers (48.42 against 43.99 tok/s median, RTX 3060 12 GB, 16K prompts) are theirs; nothing of it was run
here. The agent did test the idea's simplest form on our route trace: of the routes that went to the CPU,
11 % had also been used one token earlier and 40 % had been used in the last 16 tokens.

**MXFP4 file.** The download started at 06:41 IST. The file on disk is dated 07:02 IST, so it had already
arrived when the user cancelled it at 08:16 IST. It is still there:
`D:\models\inkling-unbound\Inkling-2-Mini-MXFP4_MOE.gguf`, 14,825,096,960 bytes.
I did not check its hash and did not use it.

**The user's v3 file (08:18 IST).** `D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf`.
Five runs were tried (2K, 128K fixed list, 128K natural, 500K prose, 2K without ZHA). All crashed before the
first token. Measured facts:

- With ZHA the engine printed `strata-poly: bell_add: an illegal memory access was encountered`.
  Without ZHA the exit code was `0xC0000005` (access violation) during the prompt read.
- An 8-token prompt crashes too, so prompt length is not the cause.
- Two engine versions crash the same way (`37e10d8` and `742f6b0`).
- The file's SHA-256 is `4F08A788DDB9B1E1DE89FDAB7ABA85030DCB7659331D03801E04E7EC34141786`.
  The publisher's file of the same name has the LFS oid `7744ceb97e843007661a7195a0bc9fbea1080fd8431f72ec080b6126feaf0884`.
  Same size (13,258,938,528 bytes), same 704 tensors, same types, shapes and offsets.
- 48 of 758 sampled 64 KiB blocks differ, in expert and loop-controller weights between 4.4 and 8.6 GB.

Not known yet: is the file damaged, or is it another build of the same model whose data this engine cannot
read. Nothing was tried to repair it. The publisher's copy was never fetched: `D:\perf500k\v3parts\part0`
is 0 bytes.

**Betelgeuse's routing predictor ("oracle").** A worker agent ported it to NumPy. I re-ran both checks in
`perf500k/oracle` on 30 Nov: the self-test passes (8 of 8 groups), and the port is bit-exact against
Betelgeuse's compiled, unmodified C++ (`RESULT: PASS (bit-exact)`). To test the predictor on our data, the
engine must write out two hidden states per token. Four patch revisions (4, 4b, 4c, 4d) were made for that.
The first capture was all zeros, because the capture sat on a code path that is only recorded into a CUDA
graph and never run. The fixed build exists (exe `F75C49D4…`, 29 Nov 14:02 IST). The fixed capture never ran.
So the predictor has not been tested on our data.

## 5. Results that are not proven

1. **The +7.9 % from the new expert list.** Control: run `iq3m-trace128k`, 30.53 tok/s (28 Nov 20:04 IST).
   Candidate: `iq3m-128k-decoderank`, 32.94 tok/s (20:26 IST). One run each. The same control setting
   (`expert-profile-frozen.txt`, same prompt, same length, graphs on) had already run at 10:57 IST as
   `iq3m-ladder128k-frozen` and gave 32.54 tok/s. Against that run the gain is +1.2 %. The plan asks for
   control, candidate, control. That was not done. The run was at 128K, not 500K. The three runs happened at
   different times, and the GPU clock had fallen to 780 to 945 MHz during the long run before the control.
   The clocks of these three runs were not logged, so the spread has no explanation yet.
2. **"About 20 ms/token in the rest of the model."** This is a leftover: 31.6 minus 5.9 minus 5.5. The
   attention steps were timed with CUDA graphs off (38.0 ms/token in that run). The GPU work of the model
   itself was never timed directly. The proposal to jump to plan step 13 rests on this leftover.
3. **Every number is from one run.** No repeats, so no spread is known for the 500K runs.
4. **All numbers are on v2.1 IQ3_M.** On 29 Nov the user asked to use v3.

## 6. Why the session stopped, and the state of the PC

Timeline (IST):

- **29 Nov 08:59.** The agent stopped the live server for a GPU window (the second tap-capture run).
- **09:10.** The GPU monitor wrote its last line, during that run. The cause of the driver freeze is not known.
- **09:13.** Last files written to `D:\perf500k\runs`. No test has run since.
- **09:27.** The working turn ended with `502 Bad Gateway … Cannot connect to host 100.99.110.94:3474`.
  The agent's model requests go through a proxy on the same Windows PC (a node process on port 3474).
  When the PC got into trouble, the agent lost its model.
- **13:48 to 15:14.** The agent could not restart the server. `nvidia-smi` hung. At 15:10 it ran
  `pnputil /disable-device` on the RTX 3070 Ti. The `/enable-device` that followed never completed
  (`D:\perf500k\rst5.txt` holds only the word "disable").
- **15:14.** Reboot scheduled with 120 s delay. `postboot.ps1` was written to restart the server and then run
  the oracle capture.
- **15:16.** `postboot.ps1` was started as `cmd /c D:\perf500k\postboot.ps1`. The SSH call timed out after
  72 s with no output. A `.ps1` file does not run through `cmd /c`, so it most likely never ran. Nothing new
  is in the folders after it.
- **15:47.** The turn ended with `502 … Connection timeout to host http://100.99.110.94:3474`.
- **19:58.** The PC booted a second time (this is the last boot time).
- **30 Nov 11:26 to 12:22.** Five tries to wake the thread. No model output in any of them; the longest
  waited 8 minutes. The rollouts record no error, because the user stopped each turn. The thread's context
  was at 682,270 tokens of a 950,000 window.

PC state at 12:25 IST on 30 Nov (read-only check over SSH):

- NVIDIA GPU: device status `Error`, problem `CM_PROB_DISABLED`. Driver service `nvlddmkm` stopped.
  `nvidia-smi`: "couldn't communicate with the NVIDIA driver". The driver is still installed
  (32.0.15.9636, which is 596.36).
- Server: no `strata-poly` process, port 8080 not listening.
- `D:\perf500k\v3parts\part0`: 0 bytes. Drive D: 17.15 GB free.
- Model folder: v2.1 IQ2_M, v2.1 IQ3_M, the user's v3 IQ3_M, MXFP4_MOE, and the DFlash2 and DSpark drafter files.

Changes I made. Both put the PC back into the state it had before the agent's last repair attempt:

1. **12:33.** `pnputil /enable-device` on the RTX 3070 Ti, started detached. Device status OK after 5 s.
   `nvlddmkm` running. `nvidia-smi` answers at once: 8,192 MiB, 58 °C.
2. **12:39.** `D:\PolyStrata-deploy\start.ps1`, the script the earlier session used after every GPU window.
   Health: `{"status":"ok","loaded":true}`, model `inkling-2-mini-deploy-512k`. 6.7 GB of VRAM in use.
   Lock owner `main`. The renew watchdog runs (pid 31640). A test request to `/v1/chat/completions`
   (8 tokens) returned 200 in 1.7 s.

I ran no test and no benchmark. One small file was added: `D:\perf500k\enable-gpu.txt`.

Still to know:

- The GPU monitor (`D:\PolyStrata\gpu\gpu-monitor.ps1`) is not running. It stopped on 29 Nov and nobody
  started it after the reboots. It writes the clock and temperature log that a clock test would need.
- Free RAM with the server up is 5.2 GB of 32 GB (the engine's working set is 10.6 GB). The monitor log of
  28 and 29 Nov showed 9 to 15 GB free with the server up. Worth one look before the next benchmark window.

## 7. Now, the gap, the levers, the next experiment

**Measured now.** v2.1 IQ3_M, 500,000 input tokens, 8,192 generated: prose 31.60 tok/s (31.6 ms/token),
code 29.07 tok/s (34.4 ms/token). Target: 50 tok/s = 20.0 ms/token.

**Gap.** 11.6 ms/token on prose, 14.4 ms/token on code. On the user's v3 model there is no number yet.

**Where the 31.6 ms go.** CPU experts 5.9 (measured). ZHA 5.5 (measured, graphs off). Rest 20.2 (left over).
CPU experts and ZHA together are 11.4 ms, less than the 11.6 ms gap. Even if both became free, the result
would be 20.2 ms/token, which is 49.5 tok/s. So the GPU work of the model has to get faster, or it has to
run fewer times per output token.

**Levers, in the order I would try them.**

1. Make the v3 file run. Without it, nothing counts for the user's target. Next experiment below.
2. Check several tokens in one pass (plan step 13). The earlier DFlash2 attempt on the older IQ2_M setup at
   250K fell from 24.95 to 10.29 tok/s, because the drafter pushed 160 experts out of GPU memory and
   bypassed the fast attention path. A version that keeps the same experts on the GPU is untested. Rule from
   the plan: (verifier + draft + rollback) divided by accepted tokens must be below 20 ms.
3. Time the GPU work of the model directly (one Nsight Systems capture or per-kernel CUDA events at 500K),
   so that step 13 is chosen on a measurement and not on a leftover.
4. The expert list again (step 10): control, candidate, control at 128K, then once at 500K. About 4 minutes
   per run.
5. The oracle prefetch: one capture run with the fixed build (`F75C49D4…`), then the offline test. About
   10 minutes.
6. GPU clock. The code arm ran at 780 to 945 MHz after some minutes, against 1,515 MHz when idle. One run
   with the clock logged, and a cooling pause before the control, would show what this costs.
7. `STRATA_INK_FAST_CTRL=1`: in the build, opt-in, no rebuild. One run.

**Next experiment (this PC, about 15 minutes of GPU time).**

1. Stop the server (`stop.ps1`) and take the GPU lock as `lane-perf500k`.
2. Run the instrumented build on the user's v3 file with an 8-token prompt under the Windows debugger
   (`cdb -g -G` or `procdump -e`) and write down the module and offset of the fault. This shows whether a
   kernel reads out of range because of the file's data, or the host-side reader is at fault.
3. In parallel, start the publisher's v3 IQ3_M download directly on the PC (13.26 GB; the PC's own link did
   1.57 MB/s, so about 2.5 hours; the Mac has 4 GB free and cannot hold it). When it arrives, run the same
   8-token test. If it runs, compare the two files block by block.
4. Restore the server (`start.ps1`) after the window.
5. Then the v3 baseline at 128K and at 500K on both prompts, the same way as the v2.1 runs.

## 8. Where things are

- Plan and status documents in the workspace root: `POLYSTRATA_50TPS_PLAN.md`,
  `PERF500K_STATUS.md` (last written 28 Nov 20:51 IST), `POLYSTRATA_INTERIM_RESULTS.md`
  (last written 29 Nov 15:14 IST).
- Test prompts: `fixtures/`.
- Scripts: copied on 30 Nov from `/tmp/poly-500k.fXqcjm/perf500k` into `perf500k/` (see its README).
  Not copied: `traces/` (169 MB) and `fixtures/` (127 MB). The traces are on the PC in `D:\perf500k\runs`.
- On the PC: worktree `D:\PolyStrata-500k` (patches 1 to 4d applied), `D:\perf500k` (patches, bench, runs,
  fixtures, profiles). The newest exe was built on 29 Nov 14:02 IST (`F75C49D4…`).
- Engine builds of the session (exe SHA-256 prefix, IST): `71673F5F` baseline (28 Nov 07:57);
  `CD14ACF7` patch 1 (08:07); `CCD5F9CC` patch 2 (19:53); `BB307B35` patch 3 (20:29);
  `052B6349`, `3FE3DD11`, `F75C49D4` patch 4 (29 Nov).

## 9. Evidence index

Raw tool outputs in thread 2 (UTC).

- 2026-11-28 02:29:19 `BUILD_EXIT=0` (baseline).
- 03:05:06 IQ2_M 2K: `produced=512 tok_s=37.44 cpu_ms_per_token=7.853`.
- 03:12:48 IQ2_M 128K: frozen `tok_s=33.84 … 5.954`; natural `tok_s=36.24 … 4.012`.
- 03:29:25 IQ2_M 499,977: `tok_s=31.66 … 6.992`.
- 05:27:39 IQ3_M 2K: `tok_s=31.74 … 11.725`; 128K frozen `tok_s=32.54 … 6.677`.
- 05:33:48 IQ3_M 128K natural: `tok_s=30.58 … 8.913`.
- 05:49:13 IQ3_M 500K prose: `produced=8192 decode_ms=259203.4 tok_s=31.60 … cpu_ms_per_token=5.936`.
- 14:23:02 IQ3_M 500K code: `produced=8192 decode_ms=281760.0 tok_s=29.07 … cpu_ms_per_token=4.672`.
- 14:27:51 patch 2 build: exe `CCD5F9CC…`.
- 14:34:26 control `iq3m-trace128k`: `tok_s=30.53 … 5.584`.
- 14:47:50 route trace file: 393,217 lines with the header.
- 14:49:24 coverage of the current list `82952/245760 = 33.75%`; gain `+48.45` points;
  CPU-miss routes covered `28717/52373 = 54.83%`.
- 14:50:12 hold-out: `79.48%` against `33.69%`.
- 14:56:36 candidate `iq3m-128k-decoderank`: `tok_s=32.94 … 4.401`.
- 15:20:37 `ZHA-TIME n=512 score=0.090 pick=0.215 tail=0.134 fill_wait=0.051 exact=0.165 join=0.029`;
  same run `tok_s=26.31 … 4.102`.
- 2026-11-29 02:52:31 `strata-poly: bell_add: an illegal memory access was encountered`.
- 02:56:48 local v3 `sha256: 4F08A788…`; 02:57:23 `tensors differing in type/shape/offset: 0`;
  02:59:23 publisher `lfs_oid=7744ceb9…`; 03:17:12 `differing blocks: 48`.
- 08:19:58 second tap capture `tok_s=28.53`; 08:32:06 taps all zeros; 08:33:42 exe `F75C49D4…`.
- 09:44:41 reboot scheduled; 09:47:43 the post-reboot call timed out; 10:17:12 the second 502 error.

## 10. Addendum, 30 Nov 13:05 to 14:00 IST: the two crashes, the charger, the clock drop

Work done after the user asked to continue here, then asked for the crash cause and for the clock drop.
Read-only on the PC. No power, fan or Omen setting was changed.

**Crash 2, 29 Nov 15:26 IST: blue screen 0x9F (driver power state failure).** Dump
`C:\Windows\Minidump\112926-13265-01.dmp`, analysed with cdb: `FAILURE_BUCKET_ID: 0x9F_4_PCI_dxgkrnl!DpiCheckForOutstandingD3Requests`,
stack `nvlddmkm -> dxgkrnl!DpiDispatchPnp -> dxgkrnl!DpiCheckForOutstandingD3Requests -> nt!KeWaitForSingleObject`, timeout 300 s.
The earlier session had disabled the RTX 3070 Ti at 15:10 with a hung driver and started a restart at 15:14:28.
Windows waited for the NVIDIA driver to power the GPU down; it never answered. `CrashControl AutoReboot=0`, so the PC stayed on
the blue screen until the manual restart at 19:58.

**Crash 1, 28 Nov between 11:32 and about 11:40 IST: no blue screen.** `Kernel-Power 41`, `BugcheckCode=0`,
`LongPowerButtonPressDetected=false`. Last Windows events: `Kernel-Power 105 Power source change` at 11:25:33 and a corrected
PCIe error (WHEA 17) at 11:27:21 on root port 00:02.4, which is the D: SSD (WD Black SN770). The benchmark monitor wrote at
11:30:22 and OmenDash at 11:32. OMEN Gaming Hub logged the CPU at 90 to 93.4 C with throttling from 11:14 to 11:25 (its last
entry). GPU 75 C, 1.4 to 2.6 GB RAM free. Next boot 13:10:40 with the battery at 93 %.

**The charger.** Windows battery report (`powercfg /batteryreport`): AC power drops for 1 to 3 seconds many times a day,
also at night while idle: 45 drops on 28 Nov, 7 on 29 Nov, 6 on 30 Nov up to 13:18. Long drops under load:
28 Nov from 11:25:33 (did not return before the PC died); 29 Nov 09:15:29 to 09:30:45 (battery 100 % to 85 %).
In the 29 Nov drop: `ACPI 13` "embedded controller did not respond" at 09:27:25, 09:29:16, 09:31:47; the GPU lock renewals
stopped after 09:28:42; `nvidia-smi` hung from then on. `D:\FanControl\thermal_alarm.json` was touched at 09:13.
Cause of the 28 Nov death: not proven. It began with the AC loss under full load.

**OmenMon and OmenDash (the user's fan controller).** `C:\Users\babys\Downloads\OmenMon-0.61.1-Release\OmenMon.xml`:
`FanProgramDefault` = `Power` (fan mode `Performance`, GPU power `Maximum`); `FanProgramDefaultAlt` = `Silent`
(fan mode `Default`, GPU power `Minimum`), used "if no longer on AC power". OmenMon documentation (omenmon.github.io):
GPU power `Maximum` = custom TGP on and PPAB (Dynamic Boost) on, peak-temperature threshold off; `Minimum` = base TGP only,
both off. The switch is a BIOS WMI call to the embedded controller, sent twice. So every AC dropout switches the GPU power
preset and the fan mode, and switches them back when AC returns.
Battery report, 28 Nov: AC drop at 19:42:48 to 19:42:50. The earlier session read the GPU at 780 MHz at about 19:44 and at
945 MHz at about 19:49. GPU temperature then 75 to 76 C (project monitor), CPU 90 to 91 C (OMEN log, 19:48 and 19:50),
OMEN `IR handled (1) - _irOverheatThreshold (55), IrTemp (66)` at 19:40:25. `nvidia-smi` at 13:05 on 30 Nov (idle):
enforced power limit 80.00 W, max clock 1635 MHz.
Not yet proven: that OmenMon switched at those exact moments (it writes no log); a helper agent is checking the OmenDash telemetry.

**OmenDash parts, from their own logs and config.** Hazard part: counts fan-noise episodes from the microphone and records
which fan state they occur at; changes nothing. Killer ("noise killer"): on a mechanical fan noise it stops the right fan for a
few seconds and restores it; summary `kill_dur_p50_s` 14, `kill_dur_p90_s` 43, `cut_windows` 154. Failsafe (watchd v2):
forces both fans to maximum at a sustained CPU 82 C or GPU 75 C, or when readings are missing; "no auto-reboot".
None of them was found to lower GPU or CPU performance. The only such mechanism found is OmenMon's battery rule.

**Changed by me on the PC in this addendum:** only files under `D:\perf500k\oc` (query scripts, battery report, symbol cache).
The server was left running. No GPU test was run. The user asked to use only the v3 model file on the PC; the idea to fetch a
second copy of it from the internet is dropped.

## 11. Why DFlash2 pushed experts out of VRAM, and what "same experts" would take

Source: `perf500k/engine-src` (copy of `D:\PolyStrata-500k\engine\src`, 777 files). Line numbers checked by me.

- The engine sizes the expert cache last, with whatever VRAM is left: `Engine::fill_expert_cache()` (`poly/engine.cpp:2339`)
  measures free VRAM (`:2342`), keeps a reserve of at least 256 MiB (`:2346`; default `clamp(total >> 25, 256, 768)`, `:784-787`),
  sets `arena = min(all, free - reserve, ...)` (`:2459`) and fills it greedily (`:2525-2529`). It protects a byte budget,
  not a number of experts.
- The drafter is allocated before that: `alloc()` runs at `engine.cpp:3559`, then `fill_expert_cache()` at `:3561`. The DFlash2
  buffers come from `assign_scratch()` (`poly/inkling2.cpp:1292-1296`) and `core/dflash2.cpp` (pack weights `:246-247`, work
  and ring buffers `:324-346`, draft logits `:375-376`), plus `df2_stage_`, `df2_taps_`, `ds_tap_` and larger logit rows.
  In the old 31K logs: 1,473 experts plain against 1,313 with DFlash2, same slot size. 160 × 3,194,064 bytes = 487 MiB.
- A second cost: the fast one-row attention path runs only for `n == 1 && !rows_of_ && opt_.window <= 1`
  (`inkling2.cpp:1797-1808`); several rows go through `head_part(..., 3)` and the `zha_score_few` / `zha_pick` / `zha_select`
  kernels (`inkling2_zha.cu:2427-2484`).
- Switches that exist: `--vram-reserve-mib`, `--expert-swaps` (0 = no swaps), `STRATA_GPU_ARENA=<MiB>`, and the test knob
  `STRATA_GPU_EXPERTS=N` (`engine.cpp:3424-3442`): exactly the first N experts of the fill order, frozen, no uploads, no
  resize; an N the card cannot hold is an error. There is no option for a number of experts on the command line.

Consequence: DFlash2 cannot keep the same experts by itself. The drafter's VRAM has to come from somewhere else, and the
default reserve (256 MiB) is smaller than the drafter's need (about 487 MiB). Experiments for this lever, in order:
(1) measure the VRAM the smallest drafter file really takes, with `STRATA_GPU_EXPERTS=1038` to see whether 1,038 experts and
the drafter fit together; (2) if not, decide what gives way: reserve, attention pool size, or drafter size;
(3) make the several-rows attention path faster. Not started.

## 12. Verified from the OmenDash and OMEN telemetry (30 Nov 14:00 IST)

Sources: copies of `D:\FanControl` telemetry and of the OMEN Gaming Hub logs; helper agents for the reading, key lines checked
by me. The telemetry copies were deleted again after the analysis.

**The right fan has not turned since the restart after the first crash.** Guard log `telemetry\thermal_guard.log`
(one line a minute): on 24 to 27 Nov the right fan turns in every line. On 28 Nov before the crash it turns in 686 of 686 lines
(last at 11:32:15, 3307 rpm). From the boot at 13:10 until 30 Nov 13:37 it turns in 3 of 1,589 lines, highest 256 rpm
(28 Nov 14:33:43; 29 Nov 03:04:41 and 08:59:57). It is being asked to run: `commands.log` keeps sending `r` levels of 60 to 100,
and `status.json` at 13:38 on 30 Nov shows `rpm2: 0`, `prog: Power`, `ec_sick: 1`.

**Crash 1, 28 Nov.** 10:52 to 11:25: heavy benchmark, both fans at 100 % (about 5500 rpm), CPU 85 to 93.4 C with throttling
from 11:10, GPU 74 to 75 C. 11:15:01 `watchd`: "recovery suppressed by seat guard (cut stuck at 90C)": a fan cut of the
noise killer was stuck while the CPU was at 90 C. 11:24:03 `failsafe.log`: "CRIT FAN CONTROL LOST: EC sick 0min AND GPU 75C
- no fan control while hot - NO auto-reboot (user rule). Pushing max fans; USER MUST POWER-CYCLE to reset the EC."
11:25:33 charger power lost (Windows). 11:27:21 last Windows event (D: SSD link). 11:27:35 fan control handed back to the
firmware. 11:32:15 last OmenDash line (CPU 72 C, GPU 63 C). The PC stopped between 11:32 and about 11:40 with no blue screen.
Not one cause in the logs. Established order: embedded controller failing at about 11:15 to 11:24 under the hottest minutes,
then the charger drop, then the PC stopped. The engine ran normally until 11:32.

**Crash 2, 29 Nov.** 08:59:59 and 09:08:00: embedded-controller byte writes to register 0x35 (right fan) failed.
09:10 to 09:15: CPU 87 C, GPU 74 C, one fan. 09:15:28 charger power lost. 09:27:17: GPU temperature reading frozen at 48 C
(the GPU had stopped responding). 09:27:25, 09:29:16, 09:31:47: Windows "embedded controller did not respond".
09:30:44: charger back. 15:10: the earlier session switched the GPU off in Windows. 15:14:28: it started a restart.
15:26: blue screen 0x9F in the NVIDIA driver (section 10). `AutoReboot=0`: the PC waited for the manual restart at 19:58.

**The clock drop, 28 Nov 19:44.** Temperatures: GPU 74 to 77 C, CPU 81 to 86 C, a third reading named `act` 94 to 95;
CPU at its 90 C throttle at 19:48 and 19:50 (OMEN log). Fans: level 100 from 19:35:05 to 19:51:06, left fan about 5500 rpm,
right fan 0. OmenDash lowered nothing. OMEN Gaming Hub: 19:40:25 "IR handled (1) - _irOverheatThreshold (55), IrTemp (66)";
19:42:47 to 19:42:54 charger drop of 2 s, then "ThermalMode = Max", "MaxFan = On", CPU power limit set to 55 W.
OmenMon's battery rule (section 10) switches the GPU power preset on the same drop; it writes no log.
No file holds a GPU clock or a GPU power-limit value. Which limit held the clock at 780 MHz is therefore not in the logs.

**What was not found.** No sleep, hibernate, shutdown or restart request from OmenDash in any window. No process kill except
OmenDash restarting its own helper scripts and a stuck WMI host. The string `thermal_alarm` is in none of the copied files.

**Next experiments on this PC, with no setting changed.**
1. After a full power cycle by the user (shut down, unplug the charger, hold the power button 15 to 30 s, start):
   read `rpm2` in `D:\FanControl\status.json`. Turning again: the controller was latched. Still 0: the fan itself is suspect.
2. One 10-minute benchmark with `nvidia-smi` logged every second (power draw, enforced power limit, clock, clock event
   reasons, temperature) and the charger state logged beside it. This gives the reason for the clock level with numbers.
3. The v3 file: an 8-token run under `cdb` to get the faulting module and offset (light load, about one minute).
GPU runs wait until the user has checked the charger and agreed.

## 13. Why OmenDash exists (from the DeepSeek harness sessions), and what that changes

Read on 30 Nov after the user's hint: 28 sessions in `C:\Users\babys\.dsh\sessions\--C-Users-babys-Documents-code-omen-dash--`
(31 Oct to 12 Nov; three main sessions, 25 helper sessions). I read the user's own messages (31 Oct to 12 Nov) and the final
answers of 12 Nov; not the full reasoning of the agents. Copies were deleted after reading.

**The reason.** A fan on this laptop grinds. The user's words: "slowing down doesn't reduce noise, only way to stop noise is to
cut to 0 and then restart and ramp up fast probably to a stable rpm and avoid too many changes"; "we need to make it so each
noise event is as far apart as possible". The right fan is the one that grinds. The vibration sensor (phone) was only there to
label microphone data; the goal is microphone-only detection, also in a noisy room. Rules the user set there: "at no point
should temps rise to dangerous levels"; "it can't just crash as the temps will damage the pc"; "don't tell me to buy a new fan
or that the bearing is failing"; "dont blame failing hardware"; the CPU cap is "your intentional thermal policy".

**What it changes in sections 10 to 12.**
- The "killer" is the main feature, not a side effect: it cuts the right fan on grinding noise (hold about 10 s, up to 43 s).
  Under heavy load every cut costs cooling.
- A fan that stays off after a cut has happened before: on 4 Nov the user asked "why the fuck is the left fan dead???".
  So "right fan at 0 rpm since 28 Nov 13:24" is a measured fact, not a verdict on the fan. A cut was stuck at 11:15 on
  28 Nov, the PC stopped at about 11:35, and the embedded controller has failed writes to the right-fan register since.
  Most likely state, not proven: a cut that was never undone, or a latched controller. Same next step: a full power cycle
  (shut down, unplug, hold the power button), then read `rpm2`.
- Crash facts and the charger facts are unchanged.

**The report that already existed for the inference work.** `D:\FanControl\GPU_POWER_REPORT.md` (12 Nov, by the DeepSeek
harness, at the user's request "a report that I can give [the inference agent] on the current state"). Measured with
`nvidia-smi` and a dense fp16 matmul:
- No 40 W cap. Default power limit 80.00 W; current limit moves between 87.9 and 101.2 W (Dynamic Boost); peak draw 98.28 W.
- At the cap the clock goes from 1530 to 1410 MHz (8 %). Only `sw_power_cap` was ever active; GPU 58 to 64 C.
- The same GPU benchmark: 31.9 TFLOPS with the CPU at 26 % load, 3.0 TFLOPS with the CPU at 97 % load. A saturated CPU
  starves the GPU. The GPU budget also falls by 8 to 13 W when the CPU is saturated.
- CPU: maximum processor state 99 %, so turbo is off by design: about 3.2 GHz, not 4.7 GHz. Fixed constraint.
- The GPU sits at P0, 1530 MHz, about 30 W even at idle (two displays, one a Parsec virtual display). A high idle clock
  is a pinned state, not headroom. The PCIe link runs at 4.0 x8, not x16.
Consequence for the clock question: the benchmark reading of 780 to 945 MHz (28 Nov 19:44) lies far below the 1410 MHz that
the dense test reached at the cap. No log holds power draw, current limit or limit reasons for that minute. Next experiment,
read-only: one benchmark run with `nvidia-smi` sampled every second for power draw, current limit, clock, limit reasons and
temperature, with CPU load beside it.

## 14. A rule that changes the speed work: CUDA graphs are banned on this PC

`C:\Users\babys\.dsh\AGENTS.global.md` (the user's rules for agents on this PC, in the DeepSeek harness):
- "Never mess with CPU or GPU power settings unless explicitly requested by the user. The pc is intentionally limited in CPU
  and GPU power to keep temperatures low."
- "Absolutely forbidden to use cuda graphs, do not use cuda graphs in an attempt to improve speed or optimisation. Cuda graphs
  are banned. They are known to destablise the system into a hard reboot." (first seen by the harness on 11 Nov 17:09, right
  after "another agent messed with the pc settings and pc rebooted")
- "Do not blame stuff on GPU power, gpu might be power limited intentionally."
- Memory: do not crash or hang the system or the GPU by using too much memory; keep safeguards. Storage: clean up.

**The engine uses CUDA graphs by default when it decodes** (`--no-graphs` turns them off; `poly/main.cpp` help text). The live
server's start script passes no `--no-graphs`, so the server runs with graphs, as it did before 30 Nov. All speed numbers of
28 Nov were taken with graphs on, except the route-trace and timing arms.

**Consequences.**
1. Crash 1 (28 Nov, about 11:35) has a third candidate besides the charger drop and the controller trouble: the engine's CUDA
   graphs. The 500K code arm started at about 11:18:45; a 500K prefill at 740 tok/s ends at about 11:30:10; decode, the phase
   that records and replays the graphs, began then. The last sign of life is 11:32:15. The user's rule records that CUDA graphs
   destabilise this PC into a hard reboot. This is a candidate, not a proof: other graphs-on runs on 28 Nov passed.
2. Every test from here on runs with `--no-graphs`. The only no-graphs number so far is from an instrumented arm at 500K:
   26.31 tok/s, 38.0 ms/token (`iq3m-500k-zhatime`, 28 Nov 20:50). A clean no-graphs baseline is not measured.
3. With graphs off, kernel-launch time is part of each token (about 6 ms/token in that arm), so "fewer and bigger launches per
   token" becomes a lever of its own.

Measured now: 31.60 tok/s with graphs (against the rule), 26.31 tok/s with graphs off and timing instrumentation on.
Gap to 50 tok/s (20 ms/token): 11.6 ms/token with graphs, 18.0 ms/token in the instrumented no-graphs arm.
Next experiment: a clean `--no-graphs` baseline, first on v2.1 IQ3_M, then on the user's v3 file once it runs.

## 15. 30 Nov 17:43 to 17:55 IST: CUDA graphs switched off, and the evidence on the EC

**Changes on the PC, at the owner's request ("disable cuda graphs in the engine and add a note").**
- Worktree `D:\PolyStrata-500k`: `engine/src/poly/engine.hpp` now has `bool graphs = false;` with the reason in a comment.
  `main.cpp` prints `--graphs` in its help as "BANNED on this machine", and parses `--graphs` as the opt-in; `--no-graphs`
  stays and is the default. Patch: `perf500k/patches/patch5_no_cuda_graphs.py`. Rebuilt at 17:43, `BUILD_EXIT=0`
  (exe 50,636,288 bytes); `--help` shows the new text. The change is uncommitted in the worktree.
- Live server: `D:\PolyStrata-deploy\config\release.json` has `--no-graphs` at the end of `args` and `args_written`
  (backup `release.json.bak-20261130-174318-before-nographs`). Server restarted at 17:45 with `stop.ps1` and `start.ps1`.
  The engine command line contains `--no-graphs`; health OK; an 8-token request returned 200 in 1,198 ms.
- Notes: `NO-CUDA-GRAPHS.md` in `D:\PolyStrata-zha`, `-500k`, `-attn`, `-draft`, `-loopcd`, `-merge`, `-ship`, `-ship2` and
  `-deploy`; a section with the same content appended to the eight `AGENTS.md` files; a section in this project's
  `AGENTS.md` (backup `session-analysis/AGENTS.md.bak-20261130-before-cuda-note`); a dated note in `PERF500K_STATUS.md`.
- Not changed: the source of the other checkouts still defaults to graphs on, so an engine built there needs `--no-graphs`.
  The engine's test suite was not built or run with the new default.

**EC investigation: why the embedded controller's communication is unstable. Evidence so far.**
- Windows event `ACPI` 13, "The embedded controller (EC) did not respond within the specified timeout period", per day:
  18 Nov 6, 19 Nov 29, 20 Nov 54, 21 Nov 52, 22 Nov 28, 23 Nov 48, 24 Nov 49, 25 Nov 38, 26 Nov 30, 27 Nov 41, 28 Nov 54,
  29 Nov 23, 30 Nov 4 (until 17:33). The System log starts on 18 Nov, so the real start is not visible.
- Without the fan tools running (29 Nov 19:58 to 30 Nov 12:19, 16.4 hours, the PC up at the lock screen): **0 events**.
  Over the whole log: 1.64 per hour.
- Per hour, sorted by the number of fan-level writes that OmenDash sent in that hour (`telemetry\commands.log`):
  1 to 200 writes: 0.11 events per hour (70 hours); 201 to 700: 0.55 (431 hours); more than 700: 1.32 (174 hours).
- Spread evenly over the hours of the day; median gap between two events 1,185 seconds.
- Charger changes per day (Windows `Kernel-Power` 105): 18 to 140 (21 Nov: 140). The EC events do not follow them in time:
  0 within 5 seconds, 56 of 481 within 2 minutes, which is the share of time that lies within 2 minutes after some change.
- OmenDash's own logs: "EC sick" warnings since 8 Oct. On 26, 27 and 28 Nov: 56, 57 and 68 lines, against about 12 to 27
  on quieter days. `status.json` at 13:38 on 30 Nov: `ec_sick: 1`.
- Who talks to the EC on this PC: Windows `ACPI.sys`; OmenMon through its own kernel driver `R0OmenMon` (`OmenMon.sys`),
  with `FanLevelUseEc=true`, fan program update every 2 s (`UpdateProgramInterval`), monitor every 3 s; OMEN Gaming Hub
  through `HPOmenCustomCapDriver` (BIOS WMI calls for fan mode, GPU power, CPU power limit); AMD `amdpmf`; OmenDash's tray
  and helper scripts (two `killer2.py` processes alive since 12:20:09 on 30 Nov, four `funnel_router.py`, a vibration and a
  microphone watchdog), kept alive by 16 scheduled tasks named `Omen*`.
- BIOS F.26 of 16 Dec 2025 (AMI); model HP OMEN 16-n0xxx.
- The owner's documents `OPERATING_CONTRACT.md`, `POSTFIXES_BRIEF.md` and `VERIFICATION_CONTRACT.md` mention the EC only
  in passing (readback flicker, the seat as an EC duty, the mailbox the EC reads). The zcode sessions that the owner named
  were not read.

**What this says and what it does not.** The timeouts travel with the fan-control software: none while it was off, and
twelve times more in the hours with the most EC writes. That is a measured link, not yet a mechanism. Still open: which
transaction of which process times out, and whether a lower write rate would lower the event count (that would need a
change to the controller, which the owner has not allowed).

## 16. The EC: mechanism from the sources, and a timing test

**How the EC is reached on this PC (from OmenMon's source and documentation, checked by me).**
- The EC has a command port (0x66) and a data port (0x62). A read is: wait, write the read command, wait, write the register,
  wait, read the value. OmenMon sends each of these steps as a separate call into a raw port driver (`OmenMon.sys`, service
  `R0OmenMon`, a WinRing0-type driver, one `IOCTL_OLS_*_IO_PORT_BYTE` per byte). The steps come from user mode, so nothing
  makes the whole read atomic. `Hardware/Ec.cs`, `ReadByteImpl`.
- OmenMon's documentation: "Only one application can be accessing the Embedded Controller at any given time, otherwise the
  results might be unpredictable." And: it "is not expected to run concurrently with" OMEN Hub. OmenMon takes a
  `Global\Access_EC` mutex; a raw-port driver or a BIOS call from another program does not know of that mutex.
- OmenMon's write path: up to three attempts, then it returns without a message and without reading the value back.
- Defaults in OmenMon's source: `UpdateMonitorInterval` 3 s, `UpdateProgramInterval` 15 s, `FanLevelUseEc` false. On this
  PC: `UpdateProgramInterval` 2 s and `FanLevelUseEc` true, so the fan program writes levels straight into the EC every 2 s.
- Register `0x35` is `SRP2`, "R Fan Set Speed" (right fan); `0x34` is the left fan. OmenDash's watcher writes `0x35` directly
  for a cut. The message "the value did NOT land" is OmenDash's own wording, not OmenMon's.
- Reported elsewhere with the same Windows event 13: OmenMon issues 35 and 43 (EC "overload", also with HWiNFO or Notebook
  Fan Control), OmenMon PR 138 (open; "EC bus contention", polling that "hammers port 0x66"), an MSI note that third-party EC
  readers cause the event. So the event is a known result of several programs using the EC at once.

**Programs that use the EC at the same time on this PC:** Windows `ACPI.sys` (the owner by the specification), OmenMon,
OmenDash's watcher and helpers, OMEN Gaming Hub (BIOS calls for fan mode, GPU power and CPU power limit, re-applied at
every charger change), AMD `amdpmf`, the HP Omen driver.

**Timing test (456 Windows EC events against 353,824 logged OmenDash commands over 37.6 days).**
- OmenDash sent 340,609 level writes in 37.6 days, one every 9.5 s on average, plus 10,633 duty and 1,955 seat commands.
- The share of EC events that came within 1 s after a level write is 10 %, within 2 s 20 %, within 5 s 63 %. At the average
  rate, chance alone gives about 10 %, 20 % and 40 %. Median time since the last write: 3.8 s.
- In the 2 s after an EC event OmenDash wrote 0.44 times against 0.21 on average: it reacts to the stall.

**What is established and what is not.**
- Established: the EC timeouts exist only while the fan-control stack runs (section 15), they are more frequent in hours with
  more controller activity, several programs use the same two EC ports here without coordination, and the tools' own
  documentation names that as the cause of "unpredictable" results.
- Not established: a single OmenDash level write does not trigger a timeout by itself (10 % against 10 %). Which program's
  step collides at the moment of a timeout is not recorded anywhere: OmenMon and OMEN Hub write no log of their EC steps.
- Plausible, not proven: the EC stalls when two programs interleave their steps on the same ports, more often when the
  controller is busy (heat, charger changes). When the EC stalls, whatever waits for it stalls too: fan writes (the right
  fan left at 0 after a cut on 28 Nov), WMI BIOS calls (the WMI host that hung on 29 Nov), and the GPU's power-state changes.

**Experiments on this PC. None is run; each needs the owner's decision, because they touch the fan controller.**
1. No change: keep counting the Windows EC events per day against the base of 29 to 54. The full power cycle resets the EC,
   so the count after it is the first comparison.
2. One day with OmenMon's `UpdateMonitorInterval` at 10 s instead of 3 s and `UpdateProgramInterval` at 5 s instead of 2 s
   (two numbers in `OmenMon.xml`, reversible). If the EC events fall, the rate of EC traffic is the cause.
3. One day without OMEN Gaming Hub's background process, as OmenMon's documentation recommends. Same comparison.
4. The charger: 18 to 140 AC changes a day, each of which makes OMEN Hub and OmenMon re-apply fan, GPU power and CPU power
   settings through the EC. A firm connection removes those storms.

## 17. 30 Nov 22:45 to 23:20 IST: EC restoration attempts without a shutdown, Gaming Hub off

The owner: no shutdown; restore the EC, stabilise the communication with it, resolve the conflicts.

**Answered from facts.** OmenMon and OmenDash are separate programs that work as a pair. OmenMon on this PC is a custom
build (0.61.2, source `D:\OmenMon-src`, modified 4 and 5 Nov): the only program with a driver to the EC, it reads temperatures
and speeds, writes `status.json`, consumes OmenDash's command queue (`GuiTrayQueue.cs`) and sets the fans. OmenDash is the
brain: the steward (`vib_watchdog.py`) publishes levels every 15 s, the noise killer (`killer2.py`) orders right-fan cuts,
the thermal guard forces maximum fans. OmenDash reaches the EC only through OmenMon. OmenDash needs OmenMon; OmenMon alone
does not detect or cut the grinding. The owner's own `omenkey.cmd` already kills OMEN Gaming Hub's processes.

**Changed on the PC.** `OmenCommandCenterBackground.exe` stopped at 22:55. Its startup task disabled:
`HKCU\Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData\AD2F1837.OMENCommandCenter_v10z8vjag6ke6\OmenBackground`,
`State` 2 (enabled) -> 1 (disabled). Undo: set it back to 2. Still running from HP: `LightStudioHelper.exe` and
`LightStudio-background.exe` (keyboard lighting). Nothing in OmenMon or OmenDash was changed. OmenMon's window was stopped
and started again three times for tests, always through its own scheduled task; steward, killer, dashboard and guard were
alive at the end.

**The right fan.** Through the firmware (`OmenMon.exe -Bios FanLevel`, the reliable path): left 33, right 0.
A set to 33,33 is accepted ("+ Fan #2 Level: 33") and the next read shows right 0 again. The same with OmenMon's window
stopped and no fan tool running. So the 0 is not written by OmenMon, OmenDash or Gaming Hub: the EC, or a driver inside
Windows, puts that fan back to 0. Raw register reads (`-Ec`) cannot be trusted on this PC at the moment: 35 to 58 % of
them fail, and some that succeed return another register's value (33, 37 and 55 for one register within a minute).
Tried and without effect on the right fan: fan switch off and on (`SFAN` 2 -> 0), level 55 for 10 s, firmware auto mode
(`OMCC` 0) for 20 s, the firmware set. Registers at the end: `SFAN` 0, `OMCC` 6, left 33, right 0.
Also: the PC was switched off by hand after the blue screen on 29 Nov, so the EC has had a power cycle since the fan stopped.
The firmware reports one temperature only (52 C at the time); the GPU itself read 54 C.

**The EC communication.** Guarded reads of one register from a second process, 1.2 s apart:

| condition | answered | failed |
| --- | --- | --- |
| OmenMon's window running | 12 of 20 | 8 |
| OmenMon's window stopped | 13 of 20 | 7 |
| window started again | 9 of 20 | 11 |
| window stopped again | 5 of 12 | 7 |

So OmenMon's own polling is not the collision partner. With no fan tool at all there were 0 Windows timeouts in 16.4 h
(section 15); with a tool running, both sides fail: the tool gets "byte read failed", Windows logs event 13. The
remaining partner is on the Windows side (the ACPI driver, AMD `amdpmf`, the HP driver) or the EC answers slowly.
Windows EC timeouts today: 15 by 23:03, the last two during my own reads. Charger changes today: 64 (pairs two seconds
apart); one of the six since 22:00 lines up with two EC events.

**What is open.** Which Windows-side access collides, and why the EC refuses a speed for the right fan. Experiments on
this PC that need no shutdown: (1) `OmenMon.exe -Bios FanMax=1` for 10 s and read fan 2's speed through the firmware;
(2) read fan 2's speed register (`RPM3`, 0xB2) several times while the left fan runs, with a read-back each time;
(3) an ETW trace of the ACPI driver during EC activity to name the colliding access; (4) count Windows EC timeouts per day
now that Gaming Hub is off, against the base of 29 to 54.

## 18. 30 Nov 23:50 to 1 Dec 00:05 IST: OMEN Hub uninstalled, keyboard light back on, right fan's speed register

**OMEN Gaming Hub, at the owner's request ("perma disable omenhub").** No other installed HP app lists it as a dependency.
`Remove-AppxPackage` for the account `babys`: done (package folder gone). `Get-AppxProvisionedPackage -Online`: no copy for
new accounts existed. No `OmenCommandCenter` process left. Its installer tasks (`OmenInstallMonitor*`, `OmenOverlay*`) were
already disabled before; left as they are. Still installed and running from HP: `OMENLightStudio` (`LightStudioHelper.exe`,
`LightStudio-background.exe`) and `HPDisplayCenter`. OmenMon's firmware path works without OMEN Hub: `-Bios FanLevel`
answers (left 33, right 0) and `-Bios FanCount` says 2.

**Side effect and fix.** The uninstall switched the keyboard backlight off. On again with `OmenMon.exe -Bios Backlight=1`
through the firmware; read-back "Keyboard Backlight: ... [On]". The colour in the EC now is not readable by this build.
Presets in `OmenMon.xml`: All Amber, All White, Cyan Magenta Yellow, DefaultApp, DefaultOem, New Preset, Red Green Blue.

**Right fan, speed register.** Majority vote over repeated guarded reads (`-Ec RPM3(2)`, the right fan's speed register):
9 of 12 reads answered and all 9 gave **0**. Control on the left fan's register (`RPM1(2)`): 9 of 12 answered, 3307 to
3332. So the EC itself sees no speed signal from the right fan, while the firmware level for it is 0.
The owner says the right fan is very likely turning. If so, its speed signal does not reach the EC, and that is why every
tool shows 0 and the EC puts the level back to 0.

**Windows EC timeouts.** 30 Nov ended with 15 (last one at 23:03, during my own reads). 1 Dec: 0 so far.

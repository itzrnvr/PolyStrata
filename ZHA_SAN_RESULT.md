# ZHA_SAN_RESULT.md - W10: compute-sanitizer trace of the ZHA CUDA fault

Worker W10. GPU lock held as `w10-sanitizer`; servers parked and restored. **No engine source was
edited and nothing was built.**

## 0. Correction to the brief: compute-sanitizer IS installed

The brief said it was absent from `...\CUDA\v12.8\bin\` and `...\v13.0\bin\`. It is not in `bin\`,
but the toolkit ships it in its own directory, and a `.bat` shim is on `PATH`:

```
where compute-sanitizer
  C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\bin\compute-sanitizer.bat
      -> "%~dp0\..\compute-sanitizer\compute-sanitizer.exe"
  C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\compute-sanitizer\compute-sanitizer.exe
  Version 2025.1.0.0 (build 35583870) (public-release)
```

So a trace **was** obtained. It is in `D:\PolyStrata\terminal\san4.log` (212,453 bytes,
`ERROR SUMMARY: 2538 errors`). Everything below is from that log, not from source reading.

## 1. The fault the trace found

`--tool memcheck` reports **2538 errors, all the same kernel and site**:

| field | value |
|---|---|
| **kernel** | `strata::poly::<unnamed>::ink_qkv_win_kernel<(int)2>` (templated on 2) |
| **object file** | `inkling2_cu` (mangled `_GLOBAL__N__bcd84adf_11_inkling2_cu_fd7d56a5`) - i.e. **inkling2.cu, not inkling2_zha.cu** |
| **fault** | `Invalid __global__ write of size 1 bytes` |
| **device PC** | `+0x5980` into the kernel |
| **thread / block** | thread (96,0,0) in block (79,0,0); later reports walk thread 96,97,98... i.e. consecutive |
| **address** | `0x3e0` (first report), `0x3e1`, `0x3e2`, ... one byte per thread |
| **why invalid** | `2,585,159,172 bytes before the nearest allocation at 0x604e00000 of size 804,096 bytes` |

`0x3e0` is 992 decimal. The nearest allocation is at `0x604e00000` (~24.1 GiB). So the kernel is
writing a **1-byte store through a base pointer of ~0** plus a small per-thread offset: a null /
uninitialised pointer, not an off-the-end-of-a-buffer overrun. The stride of 1 byte per thread and
the size-1 store point at a `uint8_t`/`char` output plane (a scale, a flag or a mask byte) whose
pointer was never set for this launch.

Host side of the same launch (from the log's backtrace):

```
inkling2.cpp:1922   Inkling2::head_part      -> ink_qkv_win(...)
inkling2.cpp:1646   Inkling2::layer_head
engine.cpp:7304     Engine::run (lambda_2)
engine.cpp:7525     Engine::run
engine.cpp:8169     Engine::eval
engine.cpp:8429     Engine::read
main.cpp:490        Session::generate<...>
main.cpp:1611       serve
main.cpp:2347       main
```

**Device source line:** the build carries no `-lineinfo`, so the log gives `ink_qkv_win_kernel+0x5980`
and not an `inkling2.cu:NNN` device line. Pinning the exact line needs one rebuild with
`-lineinfo` (or `nvdisasm` against `inkling2.cu`'s SASS at that offset). Neither was done:
the brief forbids builds.

## 2. It is not a sanitizer artifact - it reproduces natively

The same engine, same flags, **without** compute-sanitizer, dies identically on the same request:

```
READY 262144 stop
RESUME 0
ERR the index's prompt buffers: an illegal memory access was encountered
strata-poly: cudaMemGetInfo: an illegal memory access was encountered
```

`"the index's prompt buffers"` is a `cudaStreamSynchronize` at **inkling2.cpp:2919** (also 2953) -
a *reporter* exactly like the doorbell. The sticky error it sees was set by the
`ink_qkv_win_kernel` launch above, which runs **before** it. Under memcheck the same sync reports
`unknown error`, which is the sanitizer's own context state, not a different failure.

## 3. What this does and does not explain

* It fires at **position 0 with a 4-token prompt** (`GEN 4 371,157021,161319,220`), i.e. **not** at
  131,072 tokens. It is therefore **not** the 140K/200K/250K bug by itself, and it does **not**
  confirm the 200K root cause. It is a separate, deterministic null-pointer store in the
  QKV path that is live in this build whenever ZHA is enabled.
* Because it fires on the first request, **no 140K memcheck run can get past it**: the first
  fault in any trace of this configuration will be this one. The 140K crash therefore remains
  **unconfirmed by trace**. Clearing it (it needs a source fix, which this worker may not make)
  is a prerequisite for tracing the >131,072 fault.
* Caveat worth carrying forward: prior logs show 100K prompts succeeding on this same engine
  build, so this pos-0 fault is *not* reached by that harness (its launcher passes extra
  wrapper-side flags/env: `lib_dirs` = CUDA 13 cuBLAS, `--conversation-cache-mib 0`, and the
  python `server.py` in front). The direct-engine invocation used here reaches it every time.

## 4. Best source-analysis candidate for the >131,072 crash (from ZHA_OOB.md) - still open

`engine/src/poly/inkling2_zha.cu:1433`

```c
} else {   // 4-bit chunk of the staging buffer: its keys back to back
    const size_t slot = (size_t) cmap[c];
    const uint8_t* kc = (const uint8_t*) stage.kc + slot * C * 64;
```

`cmap[c]` is `-1` for a chunk the union never staged (`zha_union_kernel` stages only `c < nch =
built`, `.cu:436-450`; `zha_attend` resets the map at `.cu:2261-2266`). `(size_t)(-1)` is
`SIZE_MAX`, so `slot * C * 64` wraps to `stage.kc - 4096`: a wild address the moment a chunk
reaches this branch with `cmap[c] < 0`.

The branch is taken when `c < c_ring` (`.cu:1414`, `c_ring = fr_first/C`, `.cu:1519`), and
`c_ring` is computed from the **block's first token** while selection uses **each token's own**
`nf` (`.cu:1527` vs `.cu:709/720`). It fires when `c_ring > built`, i.e.
`t0 + 1 > recent + C - (pos mod C)`, equivalently **`rows > recent`**.

With the config under test `rows = recent = 1024` and `pos % 64 == 0`:
`c_ring(last block) = built-1` and `nf(last token) = built-1`, so every selected chunk is either
staged or recent - **safe by exactly one chunk**. That is why `--prompt-batch 1024` does not
trip it, and why the candidate needs `--prompt-batch 2048` (as in `docs/INKLING_ZHA.md:79`).

**Verdict: our 1024 config is safe by one chunk, so this candidate does not explain the 1024
crash. The 200K/<250K root cause remains open.** Fix if it is ever the trigger:
`const int sl = cmap[c]; if (sl < 0) return; const size_t slot = (size_t) sl;` and/or
`need(rows <= zha_.recent, ...)` at load.

## 5. The exact command that pins it (rerun once the pos-0 fault is fixed)

Engine has no HTTP server: `--serve` reads `GEN <max_new> <ids>` lines on **stdin** and prints
`READY`, `RESUME`, `PP`, `T <id>`, `DONE` on stdout. `--port/--host` belong to the python
`server.py`, not the engine. stdin must stay **open** (EOF makes the engine end the session and
races the request), so a driver holds the pipe:

```bat
@echo off
set STRATA_INK_ZHA=D:\PolyStrata-zha\terminal\data\zha\inkling-2-mini-refs-c64-r4.bin
set W10_OUT=D:\PolyStrata\terminal\w10_C.out
set W10_GEN=D:\PolyStrata\terminal\w10_gen_140k.txt
set W10_TIMEOUT=21600
del /q D:\PolyStrata\terminal\san.log 2>nul
"D:\PolyStrata\terminal\.venv\Scripts\python.exe" D:\PolyStrata\terminal\w10_drive.py ^
  "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\compute-sanitizer\compute-sanitizer.exe" ^
  --tool memcheck --launch-timeout 900 --print-limit 8 --target-processes all ^
  --log-file D:\PolyStrata\terminal\san.log --error-exitcode 99 ^
  "D:\PolyStrata-zha\engine\build-zha\strata-poly.exe" --serve ^
  --model "D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v2.1-IQ2_M.gguf" ^
  --max-context 262144 --kv q8_0 --no-graphs ^
  --expert-profile "D:\PolyStrata-data\packs\inkling-inkling-2-mini-unbound-v2.1-iq2_m\expert-profile.txt" ^
  --conversation-cache-mib 0 --attn-requant q5_0 --loop-bf16 --tail-skip 4
```

`w10_drive.py` (already on the box): starts the command with `stdin=PIPE`, writes the whole
`GEN` line from `w10_gen_140k.txt` (**140,405 ids**, tokenizer
`D:\PolyStrata-data\packs\inkling-...\tokenizer`), holds stdin open, polls the output for
`DONE`/`ERR`, then sends `QUIT`. `--launch-timeout` is 900 s, not 120 s, because the model load
alone leaves a >120 s gap between launches on occasion and the tool then exits early.
Read the **first** `Invalid __global__` block in `san.log`.

## 6. san.log excerpt (first 20 lines, verbatim)

```
========= COMPUTE-SANITIZER
========= Invalid __global__ write of size 1 bytes
=========     at void strata::poly::<unnamed>::ink_qkv_win_kernel<(int)2>(strata::poly::<unnamed>::QkvArgs, int, float *, float *, unsigned long long, unsigned int)+0x5980
=========     by thread (96,0,0) in block (79,0,0)
=========     Address 0x3e0 is out of bounds
=========     and is 25,85,15,91,712 bytes before the nearest allocation at 0x604e00000 of size 8,04,096 bytes
=========     Saved host backtrace up to driver entry point at kernel launch time
=========         Host Frame: cuLaunchKernel [0x7ffcd4c6eef8] in nvcuda64.dll
=========         Host Frame:  [0xbc38] in cudart64_12.dll
=========         Host Frame:  [0xbaf6] in cudart64_12.dll
=========         Host Frame: cudaLaunchKernel [0x7ffcca81ed31] in cudart64_12.dll
=========         Host Frame: strata::poly::_GLOBAL__N__bcd84adf_11_inkling2_cu_fd7d56a5::ink_qkv_win_kernel<2> [0xeb29c] in strata-poly.exe
=========         Host Frame: strata::poly::ink_qkv_win [0x100c47] in strata-poly.exe
=========         Host Frame: strata::poly::Inkling2::head_part in inkling2.cpp:1922 [0xd548a] in strata-poly.exe
=========         Host Frame: strata::poly::Inkling2::layer_head in inkling2.cpp:1646 [0xd7a48] in strata-poly.exe
=========         Host Frame: `strata::poly::Engine::run'::`2'::<lambda_2>::operator() in engine.cpp:7304 [0x4d15e] in strata-poly.exe
=========         Host Frame: strata::poly::Engine::run in engine.cpp:7525 [0x80a4a] in strata-poly.exe
=========         Host Frame: strata::poly::Engine::eval in engine.cpp:8169 [0x5df60] in strata-poly.exe
=========         Host Frame: strata::poly::Engine::read in engine.cpp:8429 [0x7ad40] in strata-poly.exe
=========
```

## 7. Artifacts left on the box

| file | what |
|---|---|
| `D:\PolyStrata\terminal\san4.log` | the memcheck log above (212,453 B, 2538 errors) |
| `D:\PolyStrata\terminal\w10_san4.cmd` | exact sanitizer invocation used |
| `D:\PolyStrata\terminal\w10_drive.py` | stdin driver (holds the pipe, feeds `GEN`, sends `QUIT`) |
| `D:\PolyStrata\terminal\w10_gen_140k.txt` | the 140,405-id `GEN` line |
| `D:\PolyStrata\terminal\w10_gen_small.txt` | the 4-id line that reproduces the pos-0 fault in 10 s |
| `D:\PolyStrata\terminal\w10_{small,A,B,C}.out` | native (no san) runs; all die at `the index's prompt buffers` |

## 8. Three-line answer

1. **Faulting kernel: `ink_qkv_win_kernel<(int)2>` in `inkling2.cu`** (host: `inkling2.cpp:1922`
   `Inkling2::head_part`), device PC `+0x5980` - no `inkling2.cu` line number because the build
   has no `-lineinfo`.
2. **Fault:** `Invalid __global__ write of size 1` from thread (96,0,0) of block (79,0,0) to
   address `0x3e0`, ~2.585 GB below the nearest allocation at `0x604e00000` - a ~null base
   pointer, 2538 identical reports.
3. It fires at **pos 0 with 4 tokens**, natively as well as under memcheck, so it is a real bug
   but **not** the >131,072 crash; that one stays **unconfirmed**, with `inkling2_zha.cu:1433`
   (`slot = (size_t) cmap[c]`, needs `rows > recent`) still the top source candidate and safe by
   one chunk under `--prompt-batch 1024`.

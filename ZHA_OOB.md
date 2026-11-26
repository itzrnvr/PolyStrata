# ZHA_OOB.md - W9: where the >131,072-token CUDA fault comes from (source only)

Read-only worker. **No GPU command, no build, no server start/stop, no source edit was made.**
Read on `winpc`, tree `D:\PolyStrata-zha` (HEAD `96a1a11` + the local test hooks
`STRATA_INK_ZHA_KEEP_FROM` / `STRATA_INK_ZHA_GROW`, `git diff` checked):
`engine/src/poly/inkling2_zha.cu` (all 2491 lines), `inkling2_zha.hpp` (97),
`inkling2.cpp` (zha_load/alloc/recap/room/scratch/widen/attention), `inkling2.hpp`,
`engine.hpp`, `engine.cpp` (alloc, read, use_scratch, the doorbell),
`tools/zha250-test.ps1`, `terminal/zha250-test.log`, `docs/INKLING_ZHA.md`.

Config under test (from `tools/zha250-test.ps1` and the log's `engine started:` line):
`--max-context 262144 --kv q8_0 --attn-requant q5_0 --loop-bf16 --tail-skip 4`, **no
`--prompt-batch`**, so `rows_ = opt_.prompt_batch = 1024` (`engine.hpp:77`),
`zha_max_chunks_ = 4096` (`inkling2.cpp:2640`), `zring_ = 2240` (`2639`),
`zha_.C = 64`, `zha_.R = 4`, `zha_.recent = 1024`, `n_head = 24`, `n_kv = 8`, `per = 3`.

---

## 0. Bottom line

**I did not find a chunk index or stride that overruns for this configuration, and I say so
plainly.** Every buffer the prompt path indexes is allocated for `zha_max_chunks_ = 4096`
chunks and the largest chunk index at a 200K prompt is 3108 - 76 % of capacity. There is no
literal `2048` anywhere in `inkling2_zha.cu` (`findstr 2048` over the file: no hit), and no
per-head stride of 2048.

What *is* true at exactly 131,072 tokens in this build is one arithmetic coincidence, and it
is the only thing in the ZHA path that changes discontinuously there:

```
built = pos/C = 131072/64                    = 2048 chunks
zha_room_all(): need = chunks(read_end) + 1  = 2049            (inkling2.cpp:2761)
zha_room():      cap 1024 -> 2048 -> 4096                      (2769-2774)
  => zq_rows(q8n) = n_kv*cap*R : 65536 -> 131072               (zha.hpp:287-288, .cu:95)
  => the summaries: 8 slots x 9.7 MB -> 8 x 19.4 MB (77 -> 155 MB VRAM)
```

So "2048 chunks" is the last room that `cap` can hold below the doubling, not a buffer size.
The top-ranked candidate below is a genuine wild-address path in `zha_exact_kernel` which is
**one chunk away from firing at this configuration** and fires deterministically as soon as
`rows > recent` (i.e. `--prompt-batch > 1024`). Section 4 lists the two measurements that
decide between it and the summaries' room.

---

## 1. The index audit (prompt / prefill path), with arithmetic at a 200K prompt

`built(200000) = 200000/64 = 3125`; `nf(pos) = floor((pos+1-1024)/64) - 1 = 3108`;
`c_end = (pos+rows-1)/64 + 1 = 3156`.

| buffer | allocated | from | largest index at 200K | verdict |
|---|---|---|---|---|
| `wk.score` (`zfull_[0]`) | `(per+1)*hs_alloc*4 B`, `hs_alloc=rows_*max_chunks=4,194,304` = 16,777,216 floats (`inkling2.cpp:2804`) | `(g*per+p)*hs + t*max_chunks + c`, `hs=rows*max_chunks` (`.cu:569,1749,1816`) | `2*hs + 1023*4096 + 3155` = 12,582,911 < 16,777,216 | OK (exact fit at `rows==rows_` for `rstar`/`sel`) |
| `wk.rstar` / `wk.sel` (`zfull_[1]`,`[2]`) | `per*hs_alloc` = 12,582,912 B each (`2805`) | same shape, 1 byte an entry | 12,582,911 | OK, **0 slack**; overflows iff `rows > rows_` |
| `wk.cmap` | `n_kv*max_chunks` ints (`2797`) | `c < built <= 4096` (`.cu:426,436,448`) | 4095 | OK |
| `wk.glist` | `n_kv*(max_chunks+1)` ints (`2799`) | `glist[1+atomicAdd(glist[0])]`, count <= built (`.cu:450`) | `max_chunks` | OK, exact |
| `wk.stage.kc/.vc/.ks/.vs` | one head's `max_chunks*C` keys: 16,777,216 B; **only 1/8 is mapped** when KEEP is off (`2838-2843`) | `slot = cmap[c]`, `slot*C*64` (`.cu:1433-1437`) | `4095*4096+...` = 16,777,216 | OK, exact |
| summaries `S.zk/zv/zb` | `n_kv*cap*R` rows (`2709,2723`) | `(g*zq_cap(q8n,..) + c)*R + r` (`.cu:181,226,499,1257,1677,1787`) | `131071` at `cap=4096` | OK, exact |
| `S.kc/ksc/vc/vsc` (leaves, pinned) | `max_context*512 B` etc. (`2659-2662`) | `row = pos + r`, `% (max_context+1)` for the rebuild (`.cu:251-254`) | `262143` | OK |
| ring `S.rkc/...` | `zring_ = 2240` rows (`2639,2663-2666`) | `(c*C+j) % n_ring`, `j % n_ring` | 2239 | OK **iff `zring_ % 64 == 0`** - see C2 |
| `wk.S` bias/bits/part | `s_floats = need + 1 MB` (`2783-2785`) | `part = bits + blocks*words + 64`, checked at `.cu:2457` | 6.34 M of 8.32 M floats | OK |
| `att_`, `q_`, `gate_`, `a.work` | `n*...` for the call's rows | `t < rows` | - | OK |

Both the exact kernel's 1024-chunk window (`want[32]` + `lst[1024]`, `.cu:1490-1491,1579-1600`)
and the select kernels' dynamic shared `comb` (`max_chunks*4` B) are sized from
`max_chunks`/1024-chunk windows, not from 2048; at 200K they use 4 windows of <= 1024 chunks.

**Conclusion of the audit:** for `rows = 1024` there is no chunk-domain overrun at any prompt
length up to `max_context`. A chunk-index OOB would need `built > 4096`, i.e. > 262,144
tokens - the run crashed at 140K.

---

## 2. Candidates, ranked by likelihood of being *this* crash

### C1 (highest) - `(size_t) cmap[c]` on a chunk that was never staged: a wild address
`engine/src/poly/inkling2_zha.cu:1433`

```c
1431  } else {   // 4-bit chunk of the staging buffer: its keys back to back
1433      const size_t slot = (size_t) cmap[c];
1434      const uint8_t* kc = (const uint8_t*) stage.kc + slot * C * 64;
```

`cmap[c]` is `-1` for every chunk the union did not stage (`zha_union_kernel` only stages
`c < nch = built`, `.cu:436-450`, and `zha_attend` resets the map, `.cu:2261-2266`).
`(size_t)(-1)` is `SIZE_MAX`, so `slot*C*64` wraps to `stage.kc - 4096`: an illegal address
the moment a chunk reaches this branch with `cmap[c] < 0`.

The branch is taken when `c < c_ring` (`.cu:1414`, `c_ring = fr_first/C`, `.cu:1519`), and
`c_ring` is computed from the **block's first token** (`pos + t0`), while the *selection* uses
each **token's own** `nf` (`.cu:1527`, `.cu:709/720`). So the fault needs

```
exists c with  built <= c < c_ring(t0)   and   c <= nf(t)  for some t in the block
c_ring(t0) > built   <=>   t0 + 1 > recent + C - (pos mod C)  ~  t0 >= recent
```

With the defaults `rows = recent = 1024` and `pos % 64 == 0`:
`c_ring(last block) = ((pos+961)/64) = built-1`, and `nf(last token) = built-1`, so
`c_ring <= built` and every selected chunk is either staged (`c < built`) or recent
(`c >= c_ring`) - **safe by exactly one chunk.**

With `--prompt-batch 2048` (`rows > recent`), for the last 64-token block
`c_ring = built+15`, `nf` reaches `built+15`, and chunk `built+14` is selected, not staged
(`>= built`), and `c_ring > built` so it takes the staging branch: `cmap = -1` -> wild read.
That is a hard fault on the first call, at pos 0.

Why it is still my first pick: it is the only place in the whole path that turns a *signed*
index into an address, it is one chunk from firing, and the ZHA doc's own command line
(`docs/INKLING_ZHA.md:79`) says `--prompt-batch 2048` - if the failing server was started with
that flag (or with any value > 1024), this is the crash, and the 131072-token story is then a
red herring caused by where the first *long* prompt was sent.
Fix: `const int sl = cmap[c]; if (sl < 0) return; const size_t slot = (size_t) sl;`, and/or a
`need(rows <= zha_.recent || ...)` at load.

### C2 - ring read without the modulo, safe only while `zring_ % C == 0`
`inkling2_zha.cu:1415-1423`

```c
1415  const long long r0 = ((long long) c * C) % n_ring;
1423  const size_t at = (size_t) (r0 + j) * row + ...;   // j = 0..63, no % n_ring
```

`r0` is the *first* row of the chunk; the 64 rows `r0..r0+63` are read unmasked. This is only
in range because `zring_ = recent + 2*C + max(prompt_batch,64) + 64` (`inkling2.cpp:2639`) is a
multiple of 64: 1024+128+1024+64 = **2240 = 35*64**. With any `--prompt-batch` that is not a
multiple of 64 (1000, 1500, 2047, 3000 -> `zring_` = 2216, 2716, 3263, 4216) the read runs up
to 63 rows (63 KB of codes) past the ring, and whether it does is a function of
`(c*64) % n_ring` - i.e. it starts at one deterministic chunk and never stops. That is exactly
the "deterministic threshold" shape of the symptom, but it needs that flag, so it is not the
crash for `--prompt-batch 1024`.
Fix: `% n_ring` on `r0 + j`, or `need(zring_ % C == 0, ...)` at load.

### C3 - the int8 summary branches use the packed `q8n` as a row count
`inkling2_zha.cu:219-220` (and the same idiom at `144`, `529`)

```c
219  reinterpret_cast<uint16_t*>(kc + q8n * kZhaDim)[row * 4 + lane / 8] = ...
```

`q8n` is `rows | (cap << 32) | (1<<62)`, not a row count, so `kc + q8n*kZhaDim` is a pointer
~2^62 bytes away. Dead today because every call passes `q4 = true`
(`inkling2.hpp:287-289`, `zha_attend` refuses `!leaves.q4`, `.cu:2245`), so it cannot be this
crash - but any future int8 summary or a `q4=false` experiment turns it into an instant
illegal address. Fix: use `zq_rows(q8n)` there, as `zq_scales()` already does.

### C4 - a per-KV-head stride sized `per` instead of `kv_heads`
`inkling2_zha.cu:750` (`sel += (size_t) g * hs;`), also `1224-1226`

The decode kernels write/read one selection per KV group at `sel + g*hs`, needing
`kv_heads*hs` bytes; `zfull_[2]` is `per*hs` = 3/8 of that (`inkling2.cpp:2805`). It survives
only because `zha_attend`'s `hs` is built from the *call's* rows: decode has `rows = 1`, so
`g*hs` tops out at 32 KB against a 12.6 MB buffer, and `n==1` additionally swaps in `zwd_`
(`sel = n_head*hd`, `2829-2831`). Not this crash (2.67x mis-size, but always inside), yet it
is a real contract violation: `ZhaWork` documents `sel` as "heads a group * rows * max_chunks"
(`inkling2_zha.hpp:49-50`).

### C5 - the summaries' room doubling itself (resource, not an index)
`inkling2.cpp:2760-2774`, `2694` - see §0. 131,072 tokens is the unique point where `cap`
goes 2048 -> 4096, i.e. +78 MB of VRAM (8 slots) taken from the expert cache through
`zha_recap`/`shrink_cache` (`2713-2721`). No index in the summaries is `cap`-dependent in a
way that breaks (`zq_cap` is used consistently at every site listed in §1), so if this is the
mechanism it is a driver/WDDM fault, not an OOB - and `POOL=200` freeing 225 MB did not help,
which argues against it.

---

## 3. What I verified so as not to waste the reader's time

* all `int` chunk indices in the file stay `<= built <= max_context/C = 4096`; the only
  `int` products with `pos` are divisions (`.cu:842, 1059, 1520, 2138`);
* every leaf/ring/pool/summary byte address is `size_t`/`long long` before use (the prior
  audit's §1 still holds; I re-checked the new lines 493-509, 1244-1259, 2026-2039);
* `zha_build`'s guard (`c1 <= zq_cap`, `.cu:2235`) and `zha_recap`'s `cap == S.zcap` keep the
  room and the `q8n` in step at every call site (`2929-2943`);
* the exact kernel's ring/staging split is consistent: `c >= built` is always
  `>= c_ring` (ring path) and `c < built` is always staged, **for `rows <= recent`** (§C1);
* `bits` and `part` in `wk.S` are placed after the bias and bounds-checked (`.cu:2452-2458`);
  the `(sub/64+1)*zha_max_chunks_` in `inkling2.cpp:2783` is a 34x over-reservation for the
  bit-word array (`blocks*words` = 2048 words at `rows=1024`), not an under-size.

---

## 4. Two cheap measurements that decide it (no sanitizer needed)

1. **`STRATA_INK_ZHA_GROW=0` on the 100K prompt.** If 100K still succeeds, `cap = 4096` is
   not the trigger and C5 is dead; if it now fails, the summaries' room is the trigger.
   (This has not been run: every logged 100K success shows `1331 of 3072 routed experts`,
   i.e. `GROW=1`, `cap` grown to 2048 - see `terminal/zha250-test.log`.)
2. **`--prompt-batch 2048` (or 1536) on the same 140K prompt.** C1 predicts a fault within
   the first second, at pos 0, not at 131K. If that happens, C1 is confirmed and the fix is
   the two lines above; if 2048 runs to 131K first, C1 is out.
3. Then `131000` vs `131100` tokens to place the cliff, as the earlier audit suggested.

## 5. If none of that lands: the exact memcheck command

Cheapest first step is not sanitizer but the error's own location:
`set CUDA_LAUNCH_BLOCKING=1` in the same command line. Every launch then returns its own
error, so the `ck()` that reports stops being the doorbell (`engine.cpp:5770`) and becomes the
host statement after the faulting launch (the ZHA launches in `zha_attend` are unchecked, so
add `ck(cudaGetLastError(), "zha: after <kernel>")` after each group if you may edit).

Then, holding the GPU lock (`powershell -File D:\PolyStrata\tools\reslock.ps1 -Action acquire
-Name gpu -Owner W9`), the shim below reuses `tools\zha250-test.ps1` unchanged (`$exe` is passed
to the wrapper, so a `.cmd` shim works and `%*` carries the same argv the log shows):

```bat
@echo off
"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.0\bin\compute-sanitizer.exe" ^
  --tool memcheck --launch-timeout 900 --print-limit 8 --target-processes all ^
  --log-file D:\PolyStrata\terminal\zha-memcheck.log ^
  D:\PolyStrata-zha\engine\build-zha\strata-poly.exe %*
```

```powershell
$env:TEST_REPS   = '15700'          # ~141K tokens of the 45-char sentence
$env:TEST_GROW   = '1'              # and repeat with '0'
$env:TEST_KEEP_FROM = '999999999'
# in a copy of zha250-test.ps1: $exe = 'D:\PolyStrata\terminal\memcheck-engine.cmd'
powershell -File D:\PolyStrata\tools\zha250-test.ps1
```

It is slow: the 140K prefill is 102 s at 975 tok/s natively and memcheck costs 30-100x on this
path, so budget 1-3 hours; `--destroy-on-device-error kernel` stops at the first fault instead
of after the context is torn down. The report to read is the *first* `Invalid __global__ read`
(or `write`) block in `zha-memcheck.log`: its `#blockIdx`/`#threadIdx` plus the kernel name
pin the buffer directly (a `zha_exact_kernel` frame with a huge `slot` is C1; a
`zha_raw_issue`-inlined frame reading past `ring.kc` is C2).

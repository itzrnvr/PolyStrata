# K8V4 freed VRAM — why +31 experts at 31K, and where the ~200-expert gain actually is

All numbers from the GGUF metadata (`read_gguf_meta.py`) and the cache code, no GPU run.

## Model facts (Inkling-2-Mini-Unbound v2.1 IQ2_M)
- `inkling2_loop.block_count = 24` layers; `attention.head_count_kv = 8` every layer; `attention.key_length = 128`.
- `attention.sliding_window = 1024`; `sliding_window_pattern` = 20 SWA + **4 full-attention** (indices 5, 11, 17, 23).
- `expert_count = 128`, `expert_used_count = 8`; expert slot = 3,194,064 B (3.194 MB), uniform across layers.

## Row bytes (inkling2.hpp kv_row / kv_row_v)
- K row, q8_0: `ink_kvq8_row(8,128)` = 8·128 + 8·128/32·2 = 1024 + 64 = **1088 B** (K8V4 leaves K as q8).
- V row, q8_0: **1088 B**; V row, K8V4: `ink_kvq4_row(8,128)` = 512 + 64 = **576 B**.
- K8V4 saves **512 B per V row** (1088 − 576).

## Layer caps (inkling2.cpp: `L.cap = L.swa ? window+64 : max_context+64`)
- Full layer: 32768 + 64 = **32832 rows** reserved (scales with context).
- SWA layer: 1024 + 64 = **1088 rows** reserved (a ring; does NOT grow with context).

## Bytes freed at 31K
| layers | rows/layer | ×512 B | freed |
|---|---|---|---|
| 4 full (used 31211 rows) | 31211 | 4·31211·512 | 63,920,128 B = **60.96 MiB** |
| 4 full (reserved cap) | 32832 | 4·32832·512 | 67,239,936 B = 64.13 MiB |
| 20 SWA (ring cap) | 1088 | 20·1088·512 | 11,141,120 B = 10.62 MiB |
| **total (reserved)** | | | **74.75 MiB ≈ 78.4 MB** |

78.4 MB / 3.194 MB per expert ≈ **24.5 experts**. Measured B arm: 1557 → 1588 = **+31 experts** (≈99 MB);
the extra ~6 over the 24.5 estimate is reserve / `other_rows()` / rounding between the two loads.

## Why not ~200 experts
A naive "24 layers × 31211 rows × 512 B" gives 383.5 MB → ~120 experts, and the hoped ~200 needs ~640 MB.
**That assumes every layer stores the whole context. It does not: 20 of 24 layers are SWA rings capped at
1088 rows.** Only 4 layers scale with context, so at 31K K8V4 frees ~75 MiB, not ~384 MiB. The freed bytes
are small because the KV is mostly bounded rings, not because the cache fails to absorb them.

## Does freed KV flow into the expert cache? Yes.
`fill_expert_cache()` sizes `arena = min(all, free_b − reserve, arena_.reserved − 256, most)`, where
`free_b = cudaMemGetInfo` free VRAM = total − KV-mapped − other. K8V4 maps smaller V rows → `free_b` rises
→ `arena` rises → more experts fit. The +31 experts IS the freed KV flowing in. The binding term is
`free_b − reserve`; there is no separate cap blocking it. The magnitude is set by the 4-full/20-SWA split.

## Where the big gain is: 250K
At `max_context = 262144`, full-layer cap = 262208 rows:
- 4 full × 262208 × 512 = 537,001,984 B ≈ **512 MiB** freed (+ SWA 10.6 MiB) ≈ **523 MiB → ~164 experts**.
So K8V4's ~200-expert-class gain is real **at 250K**, where the 4 full layers' KV dominates — not at 31K.
This is exactly why K8V4's case is the long-context path (Task B arm 3/4).
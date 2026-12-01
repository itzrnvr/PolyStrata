"""patch8_bell_multi.py — Multi-row async doorbell MoE (n = 2..8, STRATA_BELL_MULTI=1).

Eliminates the ~3.8 ms/token synchronous `route_wait_ms` on multi-row speculative verify
passes (DFlash2 / --window 2..8) by extending the GPU-routed doorbell + STRATA_BELL_THREAD=1
path from n == 1 to 1 <= n <= kCpuRows (8):

  1. kernels.hpp / kernels.cu:
     - Bump kBellJobs 32 -> 64 and add `rows` + `row[kBellJobs]` to ExpertBell.
     - Extend route_rows_ring / route_ring_kernel (8 warps = 1 warp per row for rows 1..8),
       bell_ring_full / bell_ring_kernel, and bell_sum_add / bell_sum_add_kernel to accept
       `rows` in 1..8 (leaving rows == 1 identical).
  2. engine.hpp / engine.cpp:
     - Size g_ and h_ in shared_scratch() for max(buf_rows_, card_rows()) * 2 * n_ff_exp_
       so multi-row moe_card() never overruns scratch_few_ (buf_rows_ = 31 < card_rows_ = 64).
     - Enable bell_on(n) for 1 < n <= kCpuRows when n * n_used_ <= kBellJobs and
       STRATA_BELL_MULTI != 0 (default on).
     - Pass `n` through moe_card() -> bell_ring_full / route_card_ring / bell_sum_add, and
       pass `h_bell_->rows` + `h_bell_->row[j]` into cpu_experts() in bell_job().
     - Disable halves / like_alone / redundant router event record when bell_on(n) is active.
"""

import pathlib
import sys


def patch_one(path: pathlib.Path, replacements: list[tuple[str, str]]) -> None:
    raw = path.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    for idx, (old, new) in enumerate(replacements):
        count = text.count(old)
        if count != 1:
            raise RuntimeError(f"{path}: hunk #{idx} matched {count} times (expected 1)")
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"patched {path} ({len(replacements)} hunks)")


KERNELS_HPP_HUNKS = [
    (
        "constexpr int kBellJobs = 32;\n"
        "struct ExpertBell {\n"
        "    volatile uint32_t ring;    ///< the card's rings so far; a new value is a new job\n"
        "    uint32_t pad0[15];\n"
        "    volatile uint32_t ack;     ///< the ring the host has answered\n"
        "    uint32_t pad1[15];\n"
        "    volatile uint32_t abort;   ///< the host gave up: every wait ends at once\n"
        "    uint32_t pad2[15];\n"
        "    int32_t layer, n;          ///< the job: layer and how many experts\n"
        "    int32_t e[kBellJobs];      ///< their ids\n"
        "    float w[kBellJobs];        ///< their router weights\n"
        "};",
        "constexpr int kBellJobs = 64;\n"
        "struct ExpertBell {\n"
        "    volatile uint32_t ring;    ///< the card's rings so far; a new value is a new job\n"
        "    uint32_t pad0[15];\n"
        "    volatile uint32_t ack;     ///< the ring the host has answered\n"
        "    uint32_t pad1[15];\n"
        "    volatile uint32_t abort;   ///< the host gave up: every wait ends at once\n"
        "    uint32_t pad2[15];\n"
        "    int32_t layer, n, rows;    ///< the job: layer, how many experts, how many token rows (1..8)\n"
        "    int32_t e[kBellJobs];      ///< their ids\n"
        "    float w[kBellJobs];        ///< their router weights\n"
        "    int16_t row[kBellJobs];    ///< each job's token row in [0, rows)\n"
        "};",
    ),
    (
        "void bell_ring_full(const void* const* slots, const int32_t* ids, const float* w, int n_used, int skip_from, int layer,\n"
        "                    const float* x, float* hx, int n, ExpertBell* bell, uint32_t* seq, int n_expert, int32_t* uses,\n"
        "                    float* zero, void* stream);",
        "void bell_ring_full(const void* const* slots, const int32_t* ids, const float* w, int n_used, int skip_from, int layer,\n"
        "                    const float* x, float* hx, int n, ExpertBell* bell, uint32_t* seq, int n_expert, int32_t* uses,\n"
        "                    float* zero, void* stream, int rows = 1);",
    ),
    (
        "void bell_sum_add(const float* x, const float* w, float* acc, int n, int n_used, const ExpertBell* bell,\n"
        "                  const uint32_t* seq, const float* hy, void* stream);",
        "void bell_sum_add(const float* x, const float* w, float* acc, int n, int n_used, const ExpertBell* bell,\n"
        "                  const uint32_t* seq, const float* hy, void* stream, int rows = 1);",
    ),
]

KERNELS_CU_HUNKS = [
    (
        "__global__ void bell_ring_kernel(const void* const* __restrict__ slots, const int32_t* __restrict__ ids,\n"
        "                                 const float* __restrict__ w, int n_used, int skip_from, int layer,\n"
        "                                 const float* __restrict__ x, float* hx, int n, ExpertBell* bell, uint32_t* seq,\n"
        "                                 int n_expert, int32_t* uses, float* __restrict__ zero) {\n"
        "    if (zero) for (int i = threadIdx.x; i < n; i += blockDim.x) zero[i] = 0.f;   // the sum this layer's experts add into\n"
        "    __shared__ int jobs;\n"
        "    if (threadIdx.x == 0) {\n"
        "        if (uses)   // count_picks(): every pick, the ones the card holds too\n"
        "            for (int k = 0; k < n_used; ++k) {\n"
        "                const int e = ids[k];\n"
        "                if (e >= 0 && e < n_expert) atomicAdd(&uses[e], 1);\n"
        "            }\n"
        "        int j = 0;\n"
        "        for (int k = 0; k < n_used && j < kBellJobs; ++k)\n"
        "            if (ids[k] >= 0 && ids[k] < n_expert && !slots[ids[k]] && k < skip_from) {\n"
        "                bell->e[j] = ids[k];\n"
        "                bell->w[j] = w[k];\n"
        "                ++j;\n"
        "            }\n"
        "        jobs = j;\n"
        "    }\n"
        "    __syncthreads();\n"
        "    if (jobs == 0) {\n"
        "        if (threadIdx.x == 0) seq[1] = 0;\n"
        "        return;\n"
        "    }\n"
        "    for (int i = threadIdx.x; i < n; i += blockDim.x) hx[i] = x[i];\n"
        "    __threadfence_system();   // the input and the jobs are the host's before the ring (bell_poke())\n"
        "    __syncthreads();\n"
        "    if (threadIdx.x == 0) {\n"
        "        bell->layer = layer;\n"
        "        bell->n = jobs;\n"
        "        __threadfence_system();\n"
        "        const uint32_t s = ++seq[0];\n"
        "        bell_poke(&bell->ring, s);\n"
        "        __threadfence_system();\n"
        "        seq[1] = s;\n"
        "    }\n"
        "}",
        "__global__ void bell_ring_kernel(const void* const* __restrict__ slots, const int32_t* __restrict__ ids,\n"
        "                                 const float* __restrict__ w, int n_used, int skip_from, int layer,\n"
        "                                 const float* __restrict__ x, float* hx, int n, ExpertBell* bell, uint32_t* seq,\n"
        "                                 int n_expert, int32_t* uses, float* __restrict__ zero, int rows) {\n"
        "    const int total = rows * n;\n"
        "    if (zero) for (int i = threadIdx.x; i < total; i += blockDim.x) zero[i] = 0.f;\n"
        "    __shared__ int jobs;\n"
        "    if (threadIdx.x == 0) {\n"
        "        if (uses)\n"
        "            for (int r = 0; r < rows; ++r)\n"
        "                for (int k = 0; k < n_used; ++k) {\n"
        "                    const int e = ids[r * n_used + k];\n"
        "                    if (e >= 0 && e < n_expert) atomicAdd(&uses[e], 1);\n"
        "                }\n"
        "        int j = 0;\n"
        "        for (int r = 0; r < rows; ++r)\n"
        "            for (int k = 0; k < n_used && j < kBellJobs; ++k) {\n"
        "                const int id = ids[r * n_used + k];\n"
        "                if (id >= 0 && id < n_expert && !slots[id] && k < skip_from) {\n"
        "                    bell->e[j] = id;\n"
        "                    bell->w[j] = w[r * n_used + k];\n"
        "                    bell->row[j] = (int16_t) r;\n"
        "                    ++j;\n"
        "                }\n"
        "            }\n"
        "        jobs = j;\n"
        "    }\n"
        "    __syncthreads();\n"
        "    if (jobs == 0) {\n"
        "        if (threadIdx.x == 0) seq[1] = 0;\n"
        "        return;\n"
        "    }\n"
        "    for (int i = threadIdx.x; i < total; i += blockDim.x) hx[i] = x[i];\n"
        "    __threadfence_system();   // the input and the jobs are the host's before the ring (bell_poke())\n"
        "    __syncthreads();\n"
        "    if (threadIdx.x == 0) {\n"
        "        bell->layer = layer;\n"
        "        bell->n = jobs;\n"
        "        bell->rows = rows;\n"
        "        __threadfence_system();\n"
        "        const uint32_t s = ++seq[0];\n"
        "        bell_poke(&bell->ring, s);\n"
        "        __threadfence_system();\n"
        "        seq[1] = s;\n"
        "    }\n"
        "}",
    ),
    (
        "__global__ void bell_sum_add_kernel(const float* __restrict__ x, const float* __restrict__ w, float* __restrict__ acc,\n"
        "                                    int n, int n_used, const ExpertBell* bell, const uint32_t* __restrict__ seq,\n"
        "                                    const float* hy) {\n"
        "    const uint32_t s = seq[1];\n"
        "    if (threadIdx.x == 0 && s != 0) bell_wait(bell, s);\n"
        "    __syncthreads();\n"
        "    __threadfence_system();\n"
        "    for (int i = threadIdx.x; i < n; i += blockDim.x) {\n"
        "        float t = 0.0f;\n"
        "        for (int k = 0; k < n_used; ++k) t += w[k] * x[k * n + i];\n"
        "        acc[i] = s != 0 ? t + *(volatile const float*) (hy + i) : t;\n"
        "    }\n"
        "}",
        "__global__ void bell_sum_add_kernel(const float* __restrict__ x, const float* __restrict__ w, float* __restrict__ acc,\n"
        "                                    int n, int n_used, int rows, const ExpertBell* bell, const uint32_t* __restrict__ seq,\n"
        "                                    const float* hy) {\n"
        "    const uint32_t s = seq[1];\n"
        "    if (threadIdx.x == 0 && s != 0) bell_wait(bell, s);\n"
        "    __syncthreads();\n"
        "    __threadfence_system();\n"
        "    const int total = rows * n;\n"
        "    for (int idx = threadIdx.x; idx < total; idx += blockDim.x) {\n"
        "        const int r = rows == 1 ? 0 : idx / n;\n"
        "        const int i = rows == 1 ? idx : idx - r * n;\n"
        "        const float* xr = x + (size_t) r * n_used * n;\n"
        "        const float* wr = w + (size_t) r * n_used;\n"
        "        float t = 0.0f;\n"
        "        for (int k = 0; k < n_used; ++k) t += wr[k] * xr[(size_t) k * n + i];\n"
        "        acc[idx] = s != 0 ? t + *(volatile const float*) (hy + idx) : t;\n"
        "    }\n"
        "}",
    ),
    (
        "void bell_ring(const void* const* slots, const int32_t* ids, const float* w, int n_used, int skip_from, int layer,\n"
        "               const float* x, float* hx, int n, ExpertBell* bell, uint32_t* seq, void* stream) {\n"
        "    bell_ring_kernel<<<1, 256, 0, cs(stream)>>>(slots, ids, w, n_used, skip_from, layer, x, hx, n, bell, seq, 0x7fffffff,\n"
        "                                                nullptr, nullptr);\n"
        "    if (const cudaError_t e = cudaGetLastError(); e != cudaSuccess)\n"
        "        throw std::runtime_error(std::string(\"bell_ring: \") + cudaGetErrorString(e));\n"
        "}\n\n"
        "void bell_ring_full(const void* const* slots, const int32_t* ids, const float* w, int n_used, int skip_from, int layer,\n"
        "                    const float* x, float* hx, int n, ExpertBell* bell, uint32_t* seq, int n_expert, int32_t* uses,\n"
        "                    float* zero, void* stream) {\n"
        "    bell_ring_kernel<<<1, 256, 0, cs(stream)>>>(slots, ids, w, n_used, skip_from, layer, x, hx, n, bell, seq, n_expert,\n"
        "                                                uses, zero);\n"
        "    if (const cudaError_t e = cudaGetLastError(); e != cudaSuccess)\n"
        "        throw std::runtime_error(std::string(\"bell_ring: \") + cudaGetErrorString(e));\n"
        "}",
        "void bell_ring(const void* const* slots, const int32_t* ids, const float* w, int n_used, int skip_from, int layer,\n"
        "               const float* x, float* hx, int n, ExpertBell* bell, uint32_t* seq, void* stream) {\n"
        "    bell_ring_kernel<<<1, 256, 0, cs(stream)>>>(slots, ids, w, n_used, skip_from, layer, x, hx, n, bell, seq, 0x7fffffff,\n"
        "                                                nullptr, nullptr, 1);\n"
        "    if (const cudaError_t e = cudaGetLastError(); e != cudaSuccess)\n"
        "        throw std::runtime_error(std::string(\"bell_ring: \") + cudaGetErrorString(e));\n"
        "}\n\n"
        "void bell_ring_full(const void* const* slots, const int32_t* ids, const float* w, int n_used, int skip_from, int layer,\n"
        "                    const float* x, float* hx, int n, ExpertBell* bell, uint32_t* seq, int n_expert, int32_t* uses,\n"
        "                    float* zero, void* stream, int rows) {\n"
        "    bell_ring_kernel<<<1, 256, 0, cs(stream)>>>(slots, ids, w, n_used, skip_from, layer, x, hx, n, bell, seq, n_expert,\n"
        "                                                uses, zero, rows);\n"
        "    if (const cudaError_t e = cudaGetLastError(); e != cudaSuccess)\n"
        "        throw std::runtime_error(std::string(\"bell_ring: \") + cudaGetErrorString(e));\n"
        "}",
    ),
    (
        "template<int PER>\n"
        "__global__ void route_ring_kernel(const float* __restrict__ logits, int n_expert, int n_used, int gate, float in_scale,\n"
        "                                  const float* __restrict__ bias, const float* __restrict__ escale, bool norm,\n"
        "                                  float w_scale, int32_t* __restrict__ ids, float* __restrict__ w, int32_t* uses,\n"
        "                                  const void* const* __restrict__ slots, int skip_from, int layer,\n"
        "                                  const float* __restrict__ x, float* hx, int n, ExpertBell* bell, uint32_t* seq) {\n"
        "    const int tid = threadIdx.x;\n"
        "    if (tid < WARP) {\n"
        "        route_row_warp<PER>(logits, n_expert, n_used, gate, in_scale, bias, escale, norm, w_scale, ids, w, 0);\n"
        "        if (uses && tid < n_used) {\n"
        "            const int e = ids[tid];\n"
        "            if (e >= 0 && e < n_expert) atomicAdd(&uses[e], 1);\n"
        "        }\n"
        "    }\n"
        "    __syncthreads();   // the ids and weights the warp wrote are every thread's from here\n"
        "    __shared__ int jobs;\n"
        "    if (tid == 0) {\n"
        "        int j = 0;\n"
        "        for (int k = 0; k < n_used && j < kBellJobs; ++k)\n"
        "            if (ids[k] >= 0 && ids[k] < n_expert && !slots[ids[k]] && k < skip_from) {\n"
        "                bell->e[j] = ids[k];\n"
        "                bell->w[j] = w[k];\n"
        "                ++j;\n"
        "            }\n"
        "        jobs = j;\n"
        "    }\n"
        "    __syncthreads();\n"
        "    if (jobs == 0) {\n"
        "        if (tid == 0) seq[1] = 0;\n"
        "        return;\n"
        "    }\n"
        "    for (int i = tid; i < n; i += blockDim.x) hx[i] = x[i];\n"
        "    __threadfence_system();   // the input and the jobs are the host's before the ring (bell_poke())\n"
        "    __syncthreads();\n"
        "    if (tid == 0) {\n"
        "        bell->layer = layer;\n"
        "        bell->n = jobs;\n"
        "        __threadfence_system();\n"
        "        const uint32_t s = ++seq[0];\n"
        "        bell_poke(&bell->ring, s);\n"
        "        __threadfence_system();\n"
        "        seq[1] = s;\n"
        "    }\n"
        "}\n\n"
        "void route_rows_ring(const float* logits, int n_expert, int n_used, int rows, int gate, float in_scale, const float* bias,\n"
        "                     const float* escale, bool norm, float w_scale, int32_t* ids, float* w, const void* const* slots,\n"
        "                     int skip_from, int layer, const float* x, float* hx, int n, ExpertBell* bell, uint32_t* seq,\n"
        "                     int32_t* uses, void* stream) {\n"
        "    if (rows != 1 || n_expert > ROUTE_PER * WARP || n_used > WARP)\n"
        "        throw std::invalid_argument(\"route_rows_ring: one row, at most 512 experts and 32 a token\");\n"
        "    const auto launch = [&](auto kernel) {\n"
        "        kernel<<<1, 256, 0, cs(stream)>>>(logits, n_expert, n_used, gate, in_scale, bias, escale, norm, w_scale, ids, w,\n"
        "                                          uses, slots, skip_from, layer, x, hx, n, bell, seq);\n"
        "    };",
        "template<int PER>\n"
        "__global__ void route_ring_kernel(const float* __restrict__ logits, int n_expert, int n_used, int rows, int gate, float in_scale,\n"
        "                                  const float* __restrict__ bias, const float* __restrict__ escale, bool norm,\n"
        "                                  float w_scale, int32_t* __restrict__ ids, float* __restrict__ w, int32_t* uses,\n"
        "                                  const void* const* __restrict__ slots, int skip_from, int layer,\n"
        "                                  const float* __restrict__ x, float* hx, int n, ExpertBell* bell, uint32_t* seq) {\n"
        "    const int tid = threadIdx.x, warp = tid / WARP, lane = tid % WARP;\n"
        "    if (warp < rows) {\n"
        "        route_row_warp<PER>(logits, n_expert, n_used, gate, in_scale, bias, escale, norm, w_scale, ids, w, warp);\n"
        "        if (uses && lane < n_used) {\n"
        "            const int e = ids[warp * n_used + lane];\n"
        "            if (e >= 0 && e < n_expert) atomicAdd(&uses[e], 1);\n"
        "        }\n"
        "    }\n"
        "    __syncthreads();   // the ids and weights the warps wrote are every thread's from here\n"
        "    __shared__ int jobs;\n"
        "    if (tid == 0) {\n"
        "        int j = 0;\n"
        "        for (int r = 0; r < rows; ++r)\n"
        "            for (int k = 0; k < n_used && j < kBellJobs; ++k) {\n"
        "                const int id = ids[r * n_used + k];\n"
        "                if (id >= 0 && id < n_expert && !slots[id] && k < skip_from) {\n"
        "                    bell->e[j] = id;\n"
        "                    bell->w[j] = w[r * n_used + k];\n"
        "                    bell->row[j] = (int16_t) r;\n"
        "                    ++j;\n"
        "                }\n"
        "            }\n"
        "        jobs = j;\n"
        "    }\n"
        "    __syncthreads();\n"
        "    if (jobs == 0) {\n"
        "        if (tid == 0) seq[1] = 0;\n"
        "        return;\n"
        "    }\n"
        "    const int total = rows * n;\n"
        "    for (int i = tid; i < total; i += blockDim.x) hx[i] = x[i];\n"
        "    __threadfence_system();   // the input and the jobs are the host's before the ring (bell_poke())\n"
        "    __syncthreads();\n"
        "    if (tid == 0) {\n"
        "        bell->layer = layer;\n"
        "        bell->n = jobs;\n"
        "        bell->rows = rows;\n"
        "        __threadfence_system();\n"
        "        const uint32_t s = ++seq[0];\n"
        "        bell_poke(&bell->ring, s);\n"
        "        __threadfence_system();\n"
        "        seq[1] = s;\n"
        "    }\n"
        "}\n\n"
        "void route_rows_ring(const float* logits, int n_expert, int n_used, int rows, int gate, float in_scale, const float* bias,\n"
        "                     const float* escale, bool norm, float w_scale, int32_t* ids, float* w, const void* const* slots,\n"
        "                     int skip_from, int layer, const float* x, float* hx, int n, ExpertBell* bell, uint32_t* seq,\n"
        "                     int32_t* uses, void* stream) {\n"
        "    if (rows < 1 || rows > 8 || n_expert > ROUTE_PER * WARP || n_used > WARP)\n"
        "        throw std::invalid_argument(\"route_rows_ring: 1..8 rows, at most 512 experts and 32 a token\");\n"
        "    const auto launch = [&](auto kernel) {\n"
        "        kernel<<<1, 256, 0, cs(stream)>>>(logits, n_expert, n_used, rows, gate, in_scale, bias, escale, norm, w_scale, ids, w,\n"
        "                                          uses, slots, skip_from, layer, x, hx, n, bell, seq);\n"
        "    };",
    ),
    (
        "void bell_sum_add(const float* x, const float* w, float* acc, int n, int n_used, const ExpertBell* bell,\n"
        "                  const uint32_t* seq, const float* hy, void* stream) {\n"
        "    bell_sum_add_kernel<<<1, 768, 0, cs(stream)>>>(x, w, acc, n, n_used, bell, seq, hy);\n"
        "    if (const cudaError_t e = cudaGetLastError(); e != cudaSuccess)\n"
        "        throw std::runtime_error(std::string(\"bell_sum_add: \") + cudaGetErrorString(e));\n"
        "}",
        "void bell_sum_add(const float* x, const float* w, float* acc, int n, int n_used, const ExpertBell* bell,\n"
        "                  const uint32_t* seq, const float* hy, void* stream, int rows) {\n"
        "    bell_sum_add_kernel<<<1, 768, 0, cs(stream)>>>(x, w, acc, n, n_used, rows, bell, seq, hy);\n"
        "    if (const cudaError_t e = cudaGetLastError(); e != cudaSuccess)\n"
        "        throw std::runtime_error(std::string(\"bell_sum_add: \") + cudaGetErrorString(e));\n"
        "}",
    ),
]

ENGINE_HPP_HUNKS = [
    (
        "        bell_ring_full(slots, ids, w, n_used, skip_from, il, x, hx, n_embd, bell, seq, n_expert, uses, nullptr, st_);",
        "        bell_ring_full(slots, ids, w, n_used, skip_from, il, x, hx, n_embd, bell, seq, n_expert, uses, nullptr, st_, n);",
    ),
]

ENGINE_CPP_HUNKS = [
    (
        "    g_ = fbuf(ff);   // a routed expert's gate and up rows come out of one launch, back to back\n"
        "    u_ = fbuf(ff);\n"
        "    h_ = fbuf(ff);",
        "    const size_t ff_exp = std::max(ff, (size_t) card_rows() * 2 * (size_t) n_ff_exp_);\n"
        "    g_ = fbuf(ff_exp);   // a routed expert's gate and up rows come out of one launch, back to back\n"
        "    u_ = fbuf(ff);\n"
        "    h_ = fbuf(ff_exp);",
    ),
    (
        "    [[maybe_unused]] const bool rings = bell_ && n == 1;",
        "    [[maybe_unused]] const bool rings = bell_ && (n == 1 || (n <= kCpuRows && n * n_used_ <= kBellJobs));",
    ),
    (
        "        if (picked)\n"
        "            bell_ring_full(table, d_ids_, d_wts_, n_used_, skip_from, il, xn_, h_x_, n_embd_, h_bell_, d_bell_seq_, n_expert_,\n"
        "                           uses, nullptr, st_);\n"
        "        else\n"
        "            route_card_ring(L, il, n, d_ids_, d_wts_, n_used_, n_expert_, uses, table, skip_from, xn_, h_x_, n_embd_,\n"
        "                             h_bell_, d_bell_seq_);\n"
        "        table = d_zslots_ + (size_t) il * n_expert_;\n"
        "        trace_route(il);   // the one-row path's picks, for the decode-only ranking (STRATA_ROUTE_TRACE)",
        "        if (picked)\n"
        "            bell_ring_full(table, d_ids_, d_wts_, n_used_, skip_from, il, xn_, h_x_, n_embd_, h_bell_, d_bell_seq_, n_expert_,\n"
        "                           uses, nullptr, st_, n);\n"
        "        else\n"
        "            route_card_ring(L, il, n, d_ids_, d_wts_, n_used_, n_expert_, uses, table, skip_from, xn_, h_x_, n_embd_,\n"
        "                             h_bell_, d_bell_seq_);\n"
        "        table = d_zslots_ + (size_t) il * n_expert_;\n"
        "        if (n == 1) trace_route(il);   // the one-row path's picks, for the decode-only ranking (STRATA_ROUTE_TRACE)",
    ),
    (
        "    else if (rings)   // the card's experts and, once the host answered, its: one launch (bells(): no sum later)\n"
        "        bell_sum_add(d_, d_wts_, fo_, n_embd_, n_used_, h_bell_, d_bell_seq_, h_cpu_, st_);",
        "    else if (rings)   // the card's experts and, once the host answered, its: one launch (bells(): no sum later)\n"
        "        bell_sum_add(d_, d_wts_, fo_, n_embd_, n_used_, h_bell_, d_bell_seq_, h_cpu_, st_, n);",
    ),
    (
        "bool Engine::bell_on(int n) const {\n"
        "#if defined(STRATA_GPU_METAL)\n"
        "    (void) n;\n"
        "    return false;\n"
        "#else\n"
        "    return n == 1 && h_bell_ && !all_cached() && !card_far_ && !pool_ && !split_ && !block_pass_ && !opt_.dump;\n"
        "#endif\n"
        "}",
        "bool Engine::bell_on(int n) const {\n"
        "#if defined(STRATA_GPU_METAL)\n"
        "    (void) n;\n"
        "    return false;\n"
        "#else\n"
        "    static const bool multi_ok = [] {\n"
        "        const char* e = std::getenv(\"STRATA_BELL_MULTI\");\n"
        "        return !(e && e[0] == '0' && e[1] == '\\0');\n"
        "    }();\n"
        "    const bool rows_ok = n == 1 || (multi_ok && n > 1 && n <= kCpuRows && n * n_used_ <= kBellJobs);\n"
        "    return rows_ok && h_bell_ && !all_cached() && !card_far_ && !pool_ && !split_ && !block_pass_ && !opt_.dump;\n"
        "#endif\n"
        "}",
    ),
    (
        "void Engine::bell_job(BellCounters* to) {\n"
        "    const int il = h_bell_->layer, n = std::min<int>(h_bell_->n, kBellJobs);\n"
        "    const Layer& L = layers_[(size_t) il];\n"
        "    CpuExpert host[kBellJobs];\n"
        "    for (int j = 0; j < n; ++j) {\n"
        "        const size_t e = (size_t) h_bell_->e[j];\n"
        "        const float w = L.h_s_down.empty() ? h_bell_->w[j] : h_bell_->w[j] * L.h_s_down[e];   // NVFP4's down scale\n"
        "        const float gs = L.h_s_gate.empty() ? 1.f : L.h_s_gate[e], us = L.h_s_up.empty() ? 1.f : L.h_s_up[e];\n"
        "        if (const uint8_t* m = mirror(il, (int) e))\n"
        "            host[j] = {m, m + L.gu_bytes, m + L.gu2(), w, 0, gs, us};\n"
        "        else\n"
        "            host[j] = {L.exp_gate + e * L.gu_stride, L.exp_up + e * L.u_stride, L.exp_down + e * L.d_bytes, w, 0, gs, us};\n"
        "    }",
        "void Engine::bell_job(BellCounters* to) {\n"
        "    const int il = h_bell_->layer, n = std::min<int>(h_bell_->n, kBellJobs);\n"
        "    const int m = std::clamp<int>(h_bell_->rows, 1, kCpuRows);\n"
        "    const Layer& L = layers_[(size_t) il];\n"
        "    CpuExpert host[kBellJobs];\n"
        "    for (int j = 0; j < n; ++j) {\n"
        "        const size_t e = (size_t) h_bell_->e[j];\n"
        "        const int row = m > 1 ? std::clamp<int>(h_bell_->row[j], 0, m - 1) : 0;\n"
        "        const float w = L.h_s_down.empty() ? h_bell_->w[j] : h_bell_->w[j] * L.h_s_down[e];   // NVFP4's down scale\n"
        "        const float gs = L.h_s_gate.empty() ? 1.f : L.h_s_gate[e], us = L.h_s_up.empty() ? 1.f : L.h_s_up[e];\n"
        "        if (const uint8_t* mp = mirror(il, (int) e))\n"
        "            host[j] = {mp, mp + L.gu_bytes, mp + L.gu2(), w, row, gs, us};\n"
        "        else\n"
        "            host[j] = {L.exp_gate + e * L.gu_stride, L.exp_up + e * L.u_stride, L.exp_down + e * L.d_bytes, w, row, gs, us};\n"
        "    }",
    ),
    (
        "    cpu_experts(*workers_, host, n, 1, (int) L.gu_type, (int) L.u_type, (int) L.d_type, n_embd_, n_ff_exp_, h_x_,\n"
        "                clamp_exp_[(size_t) il], gelu_, h_cpu_, nullptr, nullptr, nullptr, situ_beta_, situ_lb_);",
        "    cpu_experts(*workers_, host, n, m, (int) L.gu_type, (int) L.u_type, (int) L.d_type, n_embd_, n_ff_exp_, h_x_,\n"
        "                clamp_exp_[(size_t) il], gelu_, h_cpu_, nullptr, nullptr, nullptr, situ_beta_, situ_lb_);",
    ),
    (
        "    const bool halves = n > 1 && windowed_ && !card_routes() && halves_;\n"
        "    const bool like_alone = n > 1 && windowed_ && !halves && picks_like_alone();",
        "    const bool bell_now = bell_on(n);\n"
        "    const bool halves = n > 1 && windowed_ && !card_routes() && !bell_now && halves_;\n"
        "    const bool like_alone = n > 1 && windowed_ && !halves && !bell_now && picks_like_alone();",
    ),
    (
        "        card_picks = like_alone && picks_like_alone(L) && route_card(il, m, h_ids_, h_wts_);\n"
        "        ck(cudaEventRecord((cudaEvent_t) ev_, cs(st_)), \"router\");",
        "        card_picks = like_alone && picks_like_alone(L) && route_card(il, m, h_ids_, h_wts_);\n"
        "        if (!doorbell_route(L)) ck(cudaEventRecord((cudaEvent_t) ev_, cs(st_)), \"router\");",
    ),
    (
        "    const bool like_alone = R > 1 && !guesses && picks_like_alone();",
        "    const bool like_alone = R > 1 && !guesses && !bell_ && picks_like_alone();",
    ),
]


def main() -> None:
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(r"D:\PolyStrata-v3")
    patch_one(root / "engine" / "include" / "strata" / "poly" / "kernels.hpp", KERNELS_HPP_HUNKS)
    patch_one(root / "engine" / "src" / "poly" / "kernels.cu", KERNELS_CU_HUNKS)
    patch_one(root / "engine" / "src" / "poly" / "engine.hpp", ENGINE_HPP_HUNKS)
    patch_one(root / "engine" / "src" / "poly" / "engine.cpp", ENGINE_CPP_HUNKS)


if __name__ == "__main__":
    main()

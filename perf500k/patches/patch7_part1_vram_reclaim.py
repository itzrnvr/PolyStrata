"""patch7_part1_vram_reclaim.py — Part 1: reclaim VRAM so DFlash2 keeps GPU experts.

Changes:
  1. DFlash2 selector codebooks in mapped pinned host RAM (STRATA_DF2_HOST_CB, default 1):
     moves candidate_selector.predecessor_codebook + successor_codebook (55.2 MiB) out of VRAM.
     df2_select only reads 16 rows (~2.3 KB) per draft token, so PCIe cost is negligible.
  2. DFlash2 KV ring in BF16 (STRATA_DF2_KV_BF16, default 1):
     cuts kring_[0..4] + vring_[0..4] in half (80.6 MiB -> 40.3 MiB) and halves KV DRAM traffic
     in attn_part_tc_kernel (which already converts K/V to BF16 for Tensor Cores).
  3. Honor the no-CUDA-graphs rule inside Dflash2Drafter::draft_launch() (no capture/replay
     when STRATA_DF2_GRAPHS is not enabled; default off on this branch).
  4. Lower the --vram-reserve-mib clamp in Engine::fill_expert_cache() from 256 MiB to 64 MiB
     when --no-graphs is active (256 MiB was sized for graph capture).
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
        "void df2_attention(const float* q, const float* kring, const float* vring, const float* kblk, const float* vblk, const int32_t* anchor_pos,\n"
        "                   int ring_slots, int window, float* part, void* xq, float* xd, void* stream, const int64_t* tag = nullptr, const int32_t* epoch = nullptr);",
        "void df2_attention(const float* q, const float* kring, const float* vring, const float* kblk, const float* vblk, const int32_t* anchor_pos,\n"
        "                   int ring_slots, int window, float* part, void* xq, float* xd, void* stream, const int64_t* tag = nullptr, const int32_t* epoch = nullptr);\n"
        "void df2_attention_bf16(const float* q, const uint16_t* kring, const uint16_t* vring, const float* kblk, const float* vblk, const int32_t* anchor_pos,\n"
        "                        int ring_slots, int window, float* part, void* xq, float* xd, void* stream, const int64_t* tag = nullptr, const int32_t* epoch = nullptr);",
    ),
    (
        "void df2_kv_ring(const float* kin, const float* vin, const float* gk, const int32_t* pos, const float* table, float* kring, float* vring, int slots, int rows,\n"
        "                 int heads, float eps, void* stream, int64_t* tag = nullptr, const int32_t* epoch = nullptr);",
        "void df2_kv_ring(const float* kin, const float* vin, const float* gk, const int32_t* pos, const float* table, float* kring, float* vring, int slots, int rows,\n"
        "                 int heads, float eps, void* stream, int64_t* tag = nullptr, const int32_t* epoch = nullptr);\n"
        "void df2_kv_ring_bf16(const float* kin, const float* vin, const float* gk, const int32_t* pos, const float* table, uint16_t* kring, uint16_t* vring, int slots, int rows,\n"
        "                      int heads, float eps, void* stream, int64_t* tag = nullptr, const int32_t* epoch = nullptr);",
    ),
]

CORE_HPP_HUNKS = [
    (
        "    uint8_t* blob_ = nullptr;\n"
        "    bool blob_shared_ = false;      ///< blob_ (and the bound head) belong to the parent drafter (clone_for_slot)",
        "    uint8_t* blob_ = nullptr;\n"
        "    bool blob_shared_ = false;      ///< blob_ (and the bound head) belong to the parent drafter (clone_for_slot)\n"
        "    uint8_t* cb_pred_h_ = nullptr;  ///< host-pinned selector codebooks (STRATA_DF2_HOST_CB=1, -55 MiB VRAM)\n"
        "    uint8_t* cb_pred_d_ = nullptr;\n"
        "    uint8_t* cb_succ_h_ = nullptr;\n"
        "    uint8_t* cb_succ_d_ = nullptr;\n"
        "    bool kv_bf16_ = false;          ///< kring_/vring_ stored as BF16 uint16_t (STRATA_DF2_KV_BF16=1, -40 MiB VRAM)",
    ),
]

BF16_KERNELS_CU = r"""
// BF16 KV ring write: same as kv_ring_kernel, storing BF16 bits (uint16_t) to halve ring VRAM and DRAM traffic.
__global__ void kv_ring_bf16_kernel(const float* __restrict__ kin, const float* __restrict__ vin, const float* __restrict__ gk, const int32_t* __restrict__ pos,
                                    const float* __restrict__ table, uint16_t* __restrict__ kring, uint16_t* __restrict__ vring, int slots, int heads, float eps,
                                    int64_t* __restrict__ tag, const int32_t* __restrict__ epoch_ptr) {
    const int r = blockIdx.x, h = blockIdx.y, d = threadIdx.x;
    __shared__ float red[4];
    __shared__ float y[HD];
    const float x = kin[((size_t) r * heads + h) * HD + d];
    float ss = x * x;
    ss = df2_wave_sum(ss);
    if ((d & 31) == 0) red[d >> 5] = ss;
    __syncthreads();
    const float v = x * rsqrtf((red[0] + red[1] + red[2] + red[3]) / (float) HD + eps) * gk[d];
    y[d] = v;
    __syncthreads();
    const int i = d & 63;
    const float c = table[(r * 2 + 0) * 64 + i], sn = table[(r * 2 + 1) * 64 + i];
    const int slot = (int) (pos[r] % slots);
    const size_t at = ((size_t) h * slots + slot) * HD + d;
    const float kv = d < 64 ? v * c - y[d + 64] * sn : v * c + y[d - 64] * sn;
    const float vv = vin[((size_t) r * heads + h) * HD + d];
#if defined(__HIPCC__)
    uint32_t kb = __float_as_uint(kv), vb = __float_as_uint(vv);
    kb += 0x7fffu + ((kb >> 16) & 1u);
    vb += 0x7fffu + ((vb >> 16) & 1u);
    kring[at] = (uint16_t) (kb >> 16);
    vring[at] = (uint16_t) (vb >> 16);
#else
    const __nv_bfloat16 kb = __float2bfloat16_rn(kv), vb = __float2bfloat16_rn(vv);
    uint16_t ku, vu;
    memcpy(&ku, &kb, 2);
    memcpy(&vu, &vb, 2);
    kring[at] = ku;
    vring[at] = vu;
#endif
    if (tag != nullptr && h == 0 && d == 0) tag[slot] = ((int64_t) *epoch_ptr << 32) | (int64_t) pos[r];
}

// BF16-ring attention (Tensor Core path on SM80+): loads uint2 (4 BF16s = 8 bytes) directly into smem without FP32->BF16 conversion.
__global__ void __launch_bounds__(128) attn_part_tc_bf16_kernel(
    const float* __restrict__ q, const uint16_t* __restrict__ kring, const uint16_t* __restrict__ vring,
    const float* __restrict__ kblk, const float* __restrict__ vblk,
    const int32_t* __restrict__ anchor_pos, int ring_slots, int window, float* __restrict__ part, int variant,
    const int64_t* __restrict__ tag, const int32_t* __restrict__ epoch_ptr) {
#if STRATA_DF2_TC_SM80
    __shared__ __align__(16) uint16_t Qs[32 * AS16];
    __shared__ __align__(16) union {
        uint16_t K[32 * AS16];
        uint16_t VT[HD * VS16];
    } kv_s;
    __shared__ __align__(16) uint16_t Ps16[32 * VS16];
    __shared__ float Sc[32 * 33];
    __shared__ float m_s[32], l_s[32], corr_s[32];
    __shared__ unsigned char kvalid[32];

    const int kvh = blockIdx.x, chunk = blockIdx.y, tid = threadIdx.x;
    const int warp = tid >> 5, lane = tid & 31;
    const int wq = warp >> 1;
    const int wk = warp & 1;
    const int g = lane >> 2;
    const int tig = lane & 3;

    const int s = *anchor_pos;
    const int lo = s - (window - 1) > 0 ? s - (window - 1) : 0;
    const int nctx = s - lo;
    const int nkeys = nctx + kDf2Rows;
    const int k_begin = chunk * kDf2Chunk;
    const int64_t ep = tag != nullptr ? ((int64_t) *epoch_ptr << 32) : 0;
    float* const pbase = part + (((size_t) chunk * kDf2Kv + kvh) * 32) * 130;
    if (k_begin >= nkeys) {
        for (int i = tid; i < 32 * 130; i += 128) pbase[i] = (i % 130 == 0) ? -INFINITY : 0.0f;
        return;
    }

    auto f2bf16x2 = [](float a, float b) -> uint32_t {
        const __nv_bfloat162 h = __floats2bfloat162_rn(a, b);
        uint32_t u;
        memcpy(&u, &h, 4);
        return u;
    };

    const float scale = rsqrtf((float) HD);
    for (int i = tid; i < 32 * (HD / 4); i += 128) {
        const int a = i / (HD / 4), d4 = i % (HD / 4);
        const int row = a >> 2, gq = a & 3;
        const float4 v = *reinterpret_cast<const float4*>(q + ((size_t) row * 32 + kvh * kDf2Gqa + gq) * HD + d4 * 4);
        const uint32_t p0 = f2bf16x2(v.x * scale, v.y * scale);
        const uint32_t p1 = f2bf16x2(v.z * scale, v.w * scale);
        *reinterpret_cast<uint2*>(&Qs[a * AS16 + d4 * 4]) = make_uint2(p0, p1);
    }
    if (tid < 32) { m_s[tid] = -INFINITY; l_s[tid] = 0.0f; }

    float O[8][4];
#pragma unroll
    for (int nd = 0; nd < 8; ++nd) { O[nd][0] = 0.0f; O[nd][1] = 0.0f; O[nd][2] = 0.0f; O[nd][3] = 0.0f; }

    const int k_end = min(k_begin + kDf2Chunk, nkeys);
    auto fetch = [&](int k0, uint2 (&reg)[8], const uint16_t* ring, const float* blk) {
#pragma unroll
        for (int u = 0; u < 8; ++u) {
            const int i = tid + u * 128, t = i / (HD / 4), d4 = i % (HD / 4), k = k0 + t;
            uint2 v = make_uint2(0u, 0u);
            if (k < nctx) {
                v = *reinterpret_cast<const uint2*>(ring + ((size_t) kvh * ring_slots + (lo + k) % ring_slots) * HD + d4 * 4);
            } else if (k < nkeys) {
                const float4 fv = *reinterpret_cast<const float4*>(blk + ((size_t) (k - nctx) * kDf2Kv + kvh) * HD + d4 * 4);
                v = make_uint2(f2bf16x2(fv.x, fv.y), f2bf16x2(fv.z, fv.w));
            }
            reg[u] = v;
        }
    };
    auto put_k = [&](const uint2 (&reg)[8]) {
#pragma unroll
        for (int u = 0; u < 8; ++u) {
            const int i = tid + u * 128, t = i / (HD / 4), d4 = i % (HD / 4);
            *reinterpret_cast<uint2*>(&kv_s.K[t * AS16 + d4 * 4]) = reg[u];
        }
    };
    auto put_vt = [&](const uint2 (&reg)[8]) {
#pragma unroll
        for (int u = 0; u < 8; ++u) {
            const int i = tid + u * 128, t = i / (HD / 4), d4 = i % (HD / 4);
            const int d0 = d4 * 4;
            kv_s.VT[(d0 + 0) * VS16 + t] = (uint16_t) (reg[u].x & 0xffffu);
            kv_s.VT[(d0 + 1) * VS16 + t] = (uint16_t) (reg[u].x >> 16);
            kv_s.VT[(d0 + 2) * VS16 + t] = (uint16_t) (reg[u].y & 0xffffu);
            kv_s.VT[(d0 + 3) * VS16 + t] = (uint16_t) (reg[u].y >> 16);
        }
    };

    uint2 kreg[8], vreg[8];
    fetch(k_begin, kreg, kring, kblk);

    for (int k0 = k_begin; k0 < k_end; k0 += 32) {
        __syncthreads();
        put_k(kreg);
        if (tid < 32) {
            const int k = k0 + tid;
            kvalid[tid] = (tag == nullptr || k >= nctx || k >= nkeys) ? 1 : (tag[(lo + k) % ring_slots] == (ep | (int64_t) (lo + k)) ? 1 : 0);
        }
        fetch(k0, vreg, vring, vblk);
        __syncthreads();

        float sc0[4] = {0.f, 0.f, 0.f, 0.f};
        float sc1[4] = {0.f, 0.f, 0.f, 0.f};
        const int q0 = wq * 16;
        const int kb0 = wk * 16;
        if (!(variant & 1)) {
#pragma unroll
            for (int d = 0; d < HD; d += 16) {
                const uint32_t a0 = *reinterpret_cast<const uint32_t*>(&Qs[(q0 + g) * AS16 + d + 2 * tig]);
                const uint32_t a1 = *reinterpret_cast<const uint32_t*>(&Qs[(q0 + g + 8) * AS16 + d + 2 * tig]);
                const uint32_t a2 = *reinterpret_cast<const uint32_t*>(&Qs[(q0 + g) * AS16 + d + 8 + 2 * tig]);
                const uint32_t a3 = *reinterpret_cast<const uint32_t*>(&Qs[(q0 + g + 8) * AS16 + d + 8 + 2 * tig]);
                const uint32_t b0 = *reinterpret_cast<const uint32_t*>(&kv_s.K[(kb0 + g) * AS16 + d + 2 * tig]);
                const uint32_t b1 = *reinterpret_cast<const uint32_t*>(&kv_s.K[(kb0 + g) * AS16 + d + 8 + 2 * tig]);
                df2_mma_bf16_m16n8k16(sc0, a0, a1, a2, a3, b0, b1);
                const uint32_t b2 = *reinterpret_cast<const uint32_t*>(&kv_s.K[(kb0 + 8 + g) * AS16 + d + 2 * tig]);
                const uint32_t b3 = *reinterpret_cast<const uint32_t*>(&kv_s.K[(kb0 + 8 + g) * AS16 + d + 8 + 2 * tig]);
                df2_mma_bf16_m16n8k16(sc1, a0, a1, a2, a3, b2, b3);
            }
        }
        auto store_sc = [&](int qi, int t, float val) {
            const int k = k0 + t, row = qi >> 2;
            bool ok = k < nkeys;
            if (ok && k < nctx) ok = (lo + k) > (s + row - window) && kvalid[t];
            Sc[qi * 33 + t] = ok ? val : -INFINITY;
        };
        store_sc(q0 + g,     kb0 + 2 * tig,     sc0[0]);
        store_sc(q0 + g,     kb0 + 2 * tig + 1, sc0[1]);
        store_sc(q0 + g + 8, kb0 + 2 * tig,     sc0[2]);
        store_sc(q0 + g + 8, kb0 + 2 * tig + 1, sc0[3]);
        store_sc(q0 + g,     kb0 + 8 + 2 * tig,     sc1[0]);
        store_sc(q0 + g,     kb0 + 8 + 2 * tig + 1, sc1[1]);
        store_sc(q0 + g + 8, kb0 + 8 + 2 * tig,     sc1[2]);
        store_sc(q0 + g + 8, kb0 + 8 + 2 * tig + 1, sc1[3]);
        __syncthreads();

        {
            const int qi = tid >> 2, sub = tid & 3;
            float v[8], tmax = -INFINITY;
#pragma unroll
            for (int u = 0; u < 8; ++u) { v[u] = Sc[qi * 33 + sub * 8 + u]; tmax = fmaxf(tmax, v[u]); }
            tmax = fmaxf(tmax, __shfl_xor_sync(0xffffffffu, tmax, 1));
            tmax = fmaxf(tmax, __shfl_xor_sync(0xffffffffu, tmax, 2));
            const float m_old = m_s[qi];
            const float mn = fmaxf(m_old, tmax);
            const float corr = (m_old == -INFINITY) ? 0.0f : __expf(m_old - mn);
            float psum = 0.0f;
            float pf[8];
#pragma unroll
            for (int u = 0; u < 8; ++u) {
                const float p = v[u] == -INFINITY ? 0.0f : __expf(v[u] - mn);
                pf[u] = p;
                psum += p;
            }
            uint32_t* pdst = reinterpret_cast<uint32_t*>(&Ps16[qi * VS16 + sub * 8]);
            pdst[0] = f2bf16x2(pf[0], pf[1]);
            pdst[1] = f2bf16x2(pf[2], pf[3]);
            pdst[2] = f2bf16x2(pf[4], pf[5]);
            pdst[3] = f2bf16x2(pf[6], pf[7]);
            psum += __shfl_xor_sync(0xffffffffu, psum, 1);
            psum += __shfl_xor_sync(0xffffffffu, psum, 2);
            if (sub == 0) { l_s[qi] = l_s[qi] * corr + psum; m_s[qi] = mn; corr_s[qi] = corr; }
        }
        __syncthreads();

        put_vt(vreg);
        if (k0 + 32 < k_end) fetch(k0 + 32, kreg, kring, kblk);
        __syncthreads();

        const float cr0 = corr_s[q0 + g];
        const float cr1 = corr_s[q0 + g + 8];
#pragma unroll
        for (int nd = 0; nd < 8; ++nd) {
            O[nd][0] *= cr0; O[nd][1] *= cr0;
            O[nd][2] *= cr1; O[nd][3] *= cr1;
        }
        if (!(variant & 2)) {
            const int d_base = wk * 64;
#pragma unroll
            for (int t = 0; t < 32; t += 16) {
                const uint32_t a0 = *reinterpret_cast<const uint32_t*>(&Ps16[(q0 + g) * VS16 + t + 2 * tig]);
                const uint32_t a1 = *reinterpret_cast<const uint32_t*>(&Ps16[(q0 + g + 8) * VS16 + t + 2 * tig]);
                const uint32_t a2 = *reinterpret_cast<const uint32_t*>(&Ps16[(q0 + g) * VS16 + t + 8 + 2 * tig]);
                const uint32_t a3 = *reinterpret_cast<const uint32_t*>(&Ps16[(q0 + g + 8) * VS16 + t + 8 + 2 * tig]);
#pragma unroll
                for (int nd = 0; nd < 8; ++nd) {
                    const int d_row = d_base + nd * 8 + g;
                    const uint32_t b0 = *reinterpret_cast<const uint32_t*>(&kv_s.VT[d_row * VS16 + t + 2 * tig]);
                    const uint32_t b1 = *reinterpret_cast<const uint32_t*>(&kv_s.VT[d_row * VS16 + t + 8 + 2 * tig]);
                    df2_mma_bf16_m16n8k16(O[nd], a0, a1, a2, a3, b0, b1);
                }
            }
        }
    }

    __syncthreads();
    if (tid < 32) { pbase[tid * 130] = m_s[tid]; pbase[tid * 130 + 1] = l_s[tid]; }
    const int q0 = wq * 16;
    const int d_base = wk * 64;
#pragma unroll
    for (int nd = 0; nd < 8; ++nd) {
        const int d_off = 2 + d_base + nd * 8 + 2 * tig;
        *reinterpret_cast<float2*>(pbase + (size_t) (q0 + g) * 130 + d_off) = make_float2(O[nd][0], O[nd][1]);
        *reinterpret_cast<float2*>(pbase + (size_t) (q0 + g + 8) * 130 + d_off) = make_float2(O[nd][2], O[nd][3]);
    }
#else
    (void) q; (void) kring; (void) vring; (void) kblk; (void) vblk; (void) anchor_pos;
    (void) ring_slots; (void) window; (void) part; (void) variant; (void) tag; (void) epoch_ptr;
#endif
}

// Non-TC fallback for BF16-ring attention.
__global__ void __launch_bounds__(128) attn_part_bf16_kernel(
    const float* __restrict__ q, const uint16_t* __restrict__ kring, const uint16_t* __restrict__ vring,
    const float* __restrict__ kblk, const float* __restrict__ vblk,
    const int32_t* __restrict__ anchor_pos, int ring_slots, int window, float* __restrict__ part, int variant,
    const int64_t* __restrict__ tag, const int32_t* __restrict__ epoch_ptr) {
    constexpr int AS = HD + 4;
    __shared__ float Qs[32 * AS];
    __shared__ float Ks[32 * AS];
    __shared__ float Sc[32 * 33];
    __shared__ float m_s[32], l_s[32], corr_s[32];
    __shared__ unsigned char kvalid[32];

    const int kvh = blockIdx.x, chunk = blockIdx.y, tid = threadIdx.x;
    const int s = *anchor_pos;
    const int lo = s - (window - 1) > 0 ? s - (window - 1) : 0;
    const int nctx = s - lo;
    const int nkeys = nctx + kDf2Rows;
    const int k_begin = chunk * kDf2Chunk;
    const int64_t ep = tag != nullptr ? ((int64_t) *epoch_ptr << 32) : 0;
    float* const pbase = part + (((size_t) chunk * kDf2Kv + kvh) * 32) * 130;
    if (k_begin >= nkeys) {
        for (int i = tid; i < 32 * 130; i += 128) pbase[i] = (i % 130 == 0) ? -INFINITY : 0.0f;
        return;
    }
    const float scale = rsqrtf((float) HD);
    for (int i = tid; i < 32 * (HD / 4); i += 128) {
        const int a = i / (HD / 4), d4 = i % (HD / 4);
        const int row = a >> 2, g = a & 3;
        float4 v = *reinterpret_cast<const float4*>(q + ((size_t) row * 32 + kvh * kDf2Gqa + g) * HD + d4 * 4);
        v.x *= scale; v.y *= scale; v.z *= scale; v.w *= scale;
        *reinterpret_cast<float4*>(&Qs[a * AS + d4 * 4]) = v;
    }
    if (tid < 32) { m_s[tid] = -INFINITY; l_s[tid] = 0.0f; }
    float O[4][8];
#pragma unroll
    for (int i = 0; i < 4; ++i)
#pragma unroll
        for (int j = 0; j < 8; ++j) O[i][j] = 0.0f;
    const int qg_pv = tid >> 4, dg_pv = tid & 15;
    const int k_end = min(k_begin + kDf2Chunk, nkeys);
    auto fetch = [&](int k0, float4 (&reg)[8], const uint16_t* ring, const float* blk) {
#pragma unroll
        for (int u = 0; u < 8; ++u) {
            const int i = tid + u * 128, t = i / (HD / 4), d4 = i % (HD / 4), k = k0 + t;
            float4 v = make_float4(0.f, 0.f, 0.f, 0.f);
            if (k < nctx) {
                const uint2 b = *reinterpret_cast<const uint2*>(ring + ((size_t) kvh * ring_slots + (lo + k) % ring_slots) * HD + d4 * 4);
                v.x = __uint_as_float((b.x & 0xffffu) << 16);
                v.y = __uint_as_float(b.x & 0xffff0000u);
                v.z = __uint_as_float((b.y & 0xffffu) << 16);
                v.w = __uint_as_float(b.y & 0xffff0000u);
            } else if (k < nkeys) {
                v = *reinterpret_cast<const float4*>(blk + ((size_t) (k - nctx) * kDf2Kv + kvh) * HD + d4 * 4);
            }
            reg[u] = v;
        }
    };
    auto put = [&](const float4 (&reg)[8]) {
#pragma unroll
        for (int u = 0; u < 8; ++u) {
            const int i = tid + u * 128, t = i / (HD / 4), d4 = i % (HD / 4);
            *reinterpret_cast<float4*>(&Ks[t * AS + d4 * 4]) = reg[u];
        }
    };
    float4 kreg[8], vreg[8];
    fetch(k_begin, kreg, kring, kblk);
    for (int k0 = k_begin; k0 < k_end; k0 += 32) {
        __syncthreads();
        put(kreg);
        if (tid < 32) {
            const int k = k0 + tid;
            kvalid[tid] = (tag == nullptr || k >= nctx || k >= nkeys) ? 1 : (tag[(lo + k) % ring_slots] == (ep | (int64_t) (lo + k)) ? 1 : 0);
        }
        fetch(k0, vreg, vring, vblk);
        __syncthreads();
        if (tid < 64) {
            const int qg = tid >> 3, kg = tid & 7;
            float acc[4][4];
#pragma unroll
            for (int i = 0; i < 4; ++i)
#pragma unroll
                for (int j = 0; j < 4; ++j) acc[i][j] = 0.0f;
#pragma unroll 4
            for (int d = 0; d < ((variant & 1) ? 0 : HD); d += 4) {
                float4 qv[4], kv[4];
#pragma unroll
                for (int i = 0; i < 4; ++i) qv[i] = *reinterpret_cast<const float4*>(&Qs[(qg * 4 + i) * AS + d]);
#pragma unroll
                for (int j = 0; j < 4; ++j) kv[j] = *reinterpret_cast<const float4*>(&Ks[(kg * 4 + j) * AS + d]);
#pragma unroll
                for (int i = 0; i < 4; ++i)
#pragma unroll
                    for (int j = 0; j < 4; ++j)
                        acc[i][j] += qv[i].x * kv[j].x + qv[i].y * kv[j].y + qv[i].z * kv[j].z + qv[i].w * kv[j].w;
            }
#pragma unroll
            for (int i = 0; i < 4; ++i)
#pragma unroll
                for (int j = 0; j < 4; ++j) {
                    const int qi = qg * 4 + i, t = kg * 4 + j, k = k0 + t, row = qi >> 2;
                    bool ok = k < nkeys;
                    if (ok && k < nctx) ok = (lo + k) > (s + row - window) && kvalid[t];
                    Sc[qi * 33 + t] = ok ? acc[i][j] : -INFINITY;
                }
        }
        __syncthreads();
        if (tid < 32) {
            const int qi = tid;
            float tmax = -INFINITY;
            for (int t = 0; t < 32; ++t) tmax = fmaxf(tmax, Sc[qi * 33 + t]);
            const float m_old = m_s[qi];
            const float mn = fmaxf(m_old, tmax);
            const float corr = (m_old == -INFINITY) ? 0.0f : __expf(m_old - mn);
            float psum = 0.0f;
            for (int t = 0; t < 32; ++t) {
                const float v = Sc[qi * 33 + t];
                const float p = v == -INFINITY ? 0.0f : __expf(v - mn);
                Sc[qi * 33 + t] = p;
                psum += p;
            }
            l_s[qi] = l_s[qi] * corr + psum;
            m_s[qi] = mn;
            corr_s[qi] = corr;
        }
        __syncthreads();
        put(vreg);
        if (k0 + 32 < k_end) fetch(k0 + 32, kreg, kring, kblk);
        __syncthreads();
#pragma unroll
        for (int i = 0; i < 4; ++i) {
            const float cr = corr_s[qg_pv * 4 + i];
#pragma unroll
            for (int j = 0; j < 8; ++j) O[i][j] *= cr;
        }
        if (!(variant & 2)) {
#pragma unroll 4
            for (int t = 0; t < 32; ++t) {
                const float4 v0 = *reinterpret_cast<const float4*>(&Ks[t * AS + dg_pv * 8]);
                const float4 v1 = *reinterpret_cast<const float4*>(&Ks[t * AS + dg_pv * 8 + 4]);
#pragma unroll
                for (int i = 0; i < 4; ++i) {
                    const float p = Sc[(qg_pv * 4 + i) * 33 + t];
                    O[i][0] += p * v0.x; O[i][1] += p * v0.y; O[i][2] += p * v0.z; O[i][3] += p * v0.w;
                    O[i][4] += p * v1.x; O[i][5] += p * v1.y; O[i][6] += p * v1.z; O[i][7] += p * v1.w;
                }
            }
        }
    }
    __syncthreads();
    if (tid < 32) { pbase[tid * 130] = m_s[tid]; pbase[tid * 130 + 1] = l_s[tid]; }
#pragma unroll
    for (int i = 0; i < 4; ++i) {
        float* dst = pbase + (size_t) (qg_pv * 4 + i) * 130 + 2 + dg_pv * 8;
        *reinterpret_cast<float4*>(dst)     = make_float4(O[i][0], O[i][1], O[i][2], O[i][3]);
        *reinterpret_cast<float4*>(dst + 4) = make_float4(O[i][4], O[i][5], O[i][6], O[i][7]);
    }
}
"""

CU_HUNKS = [
    (
        "}  // namespace\n\n"
        "void df2_tap_gr(",
        BF16_KERNELS_CU + "\n}  // namespace\n\n"
        "void df2_tap_gr(",
    ),
    (
        "    attn_merge_kernel<<<kDf2Kv * 32, HD, 0, (cudaStream_t) stream>>>(part, static_cast<int8_t*>(xq), xd);\n"
        "    check(\"attn_merge\");\n"
        "}",
        "    attn_merge_kernel<<<kDf2Kv * 32, HD, 0, (cudaStream_t) stream>>>(part, static_cast<int8_t*>(xq), xd);\n"
        "    check(\"attn_merge\");\n"
        "}\n\n"
        "void df2_attention_bf16(const float* q, const uint16_t* kring, const uint16_t* vring, const float* kblk, const float* vblk, const int32_t* anchor_pos,\n"
        "                        int ring_slots, int window, float* part, void* xq, float* xd, void* stream, const int64_t* tag, const int32_t* epoch) {\n"
        "#if !defined(__HIPCC__)\n"
        "    static const bool tc_ok = [] {\n"
        "        if (const char* e = std::getenv(\"STRATA_DF2_ATTN_TC\"); e && e[0] == '0') return false;\n"
        "        int dev = 0, major = 0;\n"
        "        if (cudaGetDevice(&dev) != cudaSuccess ||\n"
        "            cudaDeviceGetAttribute(&major, cudaDevAttrComputeCapabilityMajor, dev) != cudaSuccess) {\n"
        "            (void) cudaGetLastError();\n"
        "            return false;\n"
        "        }\n"
        "        return major >= 8;\n"
        "    }();\n"
        "    if (tc_ok) {\n"
        "        attn_part_tc_bf16_kernel<<<dim3(kDf2Kv, kDf2MaxChunks), 128, 0, (cudaStream_t) stream>>>(q, kring, vring, kblk, vblk, anchor_pos, ring_slots, window, part, g_attn_variant, tag, epoch);\n"
        "        check(\"attn_part_tc_bf16\");\n"
        "    } else\n"
        "#endif\n"
        "    {\n"
        "        attn_part_bf16_kernel<<<dim3(kDf2Kv, kDf2MaxChunks), 128, 0, (cudaStream_t) stream>>>(q, kring, vring, kblk, vblk, anchor_pos, ring_slots, window, part, g_attn_variant, tag, epoch);\n"
        "        check(\"attn_part_bf16\");\n"
        "    }\n"
        "    attn_merge_kernel<<<kDf2Kv * 32, HD, 0, (cudaStream_t) stream>>>(part, static_cast<int8_t*>(xq), xd);\n"
        "    check(\"attn_merge\");\n"
        "}",
    ),
    (
        "void df2_kv_ring(const float* kin, const float* vin, const float* gk, const int32_t* pos, const float* table, float* kring, float* vring, int slots, int rows,\n"
        "                 int heads, float eps, void* stream, int64_t* tag, const int32_t* epoch) {\n"
        "    kv_ring_kernel<<<dim3(rows, heads), HD, 0, (cudaStream_t) stream>>>(kin, vin, gk, pos, table, kring, vring, slots, heads, eps, tag, epoch);\n"
        "    check(\"kv_ring\");\n"
        "}",
        "void df2_kv_ring(const float* kin, const float* vin, const float* gk, const int32_t* pos, const float* table, float* kring, float* vring, int slots, int rows,\n"
        "                 int heads, float eps, void* stream, int64_t* tag, const int32_t* epoch) {\n"
        "    kv_ring_kernel<<<dim3(rows, heads), HD, 0, (cudaStream_t) stream>>>(kin, vin, gk, pos, table, kring, vring, slots, heads, eps, tag, epoch);\n"
        "    check(\"kv_ring\");\n"
        "}\n\n"
        "void df2_kv_ring_bf16(const float* kin, const float* vin, const float* gk, const int32_t* pos, const float* table, uint16_t* kring, uint16_t* vring, int slots, int rows,\n"
        "                      int heads, float eps, void* stream, int64_t* tag, const int32_t* epoch) {\n"
        "    kv_ring_bf16_kernel<<<dim3(rows, heads), HD, 0, (cudaStream_t) stream>>>(kin, vin, gk, pos, table, kring, vring, slots, heads, eps, tag, epoch);\n"
        "    check(\"kv_ring_bf16\");\n"
        "}",
    ),
]

CORE_CPP_HUNKS = [
    (
        "    if (!blob_shared_) fr(blob_);",
        "    if (!blob_shared_) {\n"
        "        fr(blob_);\n"
        "        if (cb_pred_h_) cudaFreeHost(cb_pred_h_);\n"
        "        if (cb_succ_h_) cudaFreeHost(cb_succ_h_);\n"
        "    }",
    ),
    (
        "    if (cudaMalloc((void**) &blob_, total) != cudaSuccess) { err = \"dflash2: the pack does not fit in VRAM (\" + std::to_string(total >> 20) + \" MiB)\"; return false; }\n"
        "    vram_ += total;\n"
        "    uint64_t max_bytes = 0;\n"
        "    for (const Tensor& t : tensors_) max_bytes = std::max(max_bytes, t.bytes);\n"
        "    std::vector<uint8_t> stage(max_bytes);\n"
        "    uint8_t* tmp = nullptr;\n"
        "    if (cudaMalloc((void**) &tmp, max_bytes) != cudaSuccess) { err = \"dflash2: upload scratch\"; return false; }\n"
        "    struct TmpFree { uint8_t* p; ~TmpFree() { cudaFree(p); } } tmp_free{tmp};\n"
        "    for (const Tensor& t : tensors_) {\n"
        "#if defined(_WIN32)\n"
        "        _fseeki64(f, data_off + (long long) t.off, SEEK_SET);\n"
        "#else\n"
        "        fseeko(f, data_off + (off_t) t.off, SEEK_SET);\n"
        "#endif\n"
        "        if (std::fread(stage.data(), 1, t.bytes, f) != t.bytes) { err = \"dflash2: the pack is shorter than its index\"; return false; }\n"
        "        if (t.dtype == \"q8_0\") {   // GGUF blocks -> the tiled qs plane at the tensor's offset, then the d plane (same total bytes)\n"
        "            if (cudaMemcpy(tmp, stage.data(), t.bytes, cudaMemcpyHostToDevice) != cudaSuccess) { err = \"dflash2: weight upload failed\"; return false; }\n"
        "            kernels::df2_q8_tile(tmp, blob_ + t.off, blob_ + t.off + (uint64_t) t.rows * (uint64_t) t.cols, (int) t.cols, t.rows * t.cols / 32, nullptr);\n"
        "            if (cudaDeviceSynchronize() != cudaSuccess) { err = \"dflash2: weight conversion failed\"; return false; }\n"
        "        } else if (t.dtype == \"q4_0\" && t.name.find(\"_codebook\") != std::string::npos) {   // the selector's Q4_0 rows stay in block order (read row by row)\n"
        "            if (cudaMemcpy(blob_ + t.off, stage.data(), t.bytes, cudaMemcpyHostToDevice) != cudaSuccess) { err = \"dflash2: weight upload failed\"; return false; }\n"
        "        } else if (t.dtype == \"q4_0\") {   // GGML Q4_0 blocks -> the tiled nibble plane at the tensor's offset, then the d plane (same total bytes)\n"
        "            if (cudaMemcpy(tmp, stage.data(), t.bytes, cudaMemcpyHostToDevice) != cudaSuccess) { err = \"dflash2: weight upload failed\"; return false; }\n"
        "            kernels::df2_q4_tile(tmp, blob_ + t.off, blob_ + t.off + (uint64_t) t.rows * (uint64_t) t.cols / 2, (int) t.cols, t.rows * t.cols / 32, nullptr);\n"
        "            if (cudaDeviceSynchronize() != cudaSuccess) { err = \"dflash2: weight conversion failed\"; return false; }\n"
        "            q4_ = true;\n"
        "        } else if (cudaMemcpy(blob_ + t.off, stage.data(), t.bytes, cudaMemcpyHostToDevice) != cudaSuccess) {\n"
        "            err = \"dflash2: weight upload failed\";\n"
        "            return false;\n"
        "        }\n"
        "    }",
        "    const bool host_cb = [] { const char* e = std::getenv(\"STRATA_DF2_HOST_CB\"); return !(e && e[0] == '0' && e[1] == '\\0'); }();\n"
        "    kv_bf16_ = [] { const char* e = std::getenv(\"STRATA_DF2_KV_BF16\"); return !(e && e[0] == '0' && e[1] == '\\0'); }();\n"
        "    auto is_cb = [](const std::string& nm) {\n"
        "        return nm == \"candidate_selector.predecessor_codebook\" || nm == \"candidate_selector.successor_codebook\";\n"
        "    };\n"
        "    uint64_t vram_total = 0;\n"
        "    for (const Tensor& t : tensors_)\n"
        "        if (!(host_cb && is_cb(t.name))) vram_total = std::max(vram_total, t.off + t.bytes);\n"
        "    if (cudaMalloc((void**) &blob_, vram_total) != cudaSuccess) { err = \"dflash2: the pack does not fit in VRAM (\" + std::to_string(vram_total >> 20) + \" MiB)\"; return false; }\n"
        "    vram_ += vram_total;\n"
        "    uint64_t max_bytes = 0;\n"
        "    for (const Tensor& t : tensors_)\n"
        "        if (!(host_cb && is_cb(t.name))) max_bytes = std::max(max_bytes, t.bytes);\n"
        "    std::vector<uint8_t> stage(max_bytes);\n"
        "    uint8_t* tmp = nullptr;\n"
        "    if (cudaMalloc((void**) &tmp, max_bytes) != cudaSuccess) { err = \"dflash2: upload scratch\"; return false; }\n"
        "    struct TmpFree { uint8_t* p; ~TmpFree() { cudaFree(p); } } tmp_free{tmp};\n"
        "    for (const Tensor& t : tensors_) {\n"
        "#if defined(_WIN32)\n"
        "        _fseeki64(f, data_off + (long long) t.off, SEEK_SET);\n"
        "#else\n"
        "        fseeko(f, data_off + (off_t) t.off, SEEK_SET);\n"
        "#endif\n"
        "        if (host_cb && is_cb(t.name)) {\n"
        "            void *hp = nullptr, *dp = nullptr;\n"
        "            if (cudaHostAlloc(&hp, t.bytes, cudaHostAllocMapped | cudaHostAllocPortable) != cudaSuccess ||\n"
        "                cudaHostGetDevicePointer(&dp, hp, 0) != cudaSuccess) {\n"
        "                if (hp) cudaFreeHost(hp);\n"
        "                err = \"dflash2: host-pinned codebook allocation failed\";\n"
        "                return false;\n"
        "            }\n"
        "            if (std::fread(hp, 1, t.bytes, f) != t.bytes) { cudaFreeHost(hp); err = \"dflash2: the pack is shorter than its index\"; return false; }\n"
        "            if (t.name == \"candidate_selector.predecessor_codebook\") { cb_pred_h_ = (uint8_t*) hp; cb_pred_d_ = (uint8_t*) dp; }\n"
        "            else { cb_succ_h_ = (uint8_t*) hp; cb_succ_d_ = (uint8_t*) dp; }\n"
        "            continue;\n"
        "        }\n"
        "        if (std::fread(stage.data(), 1, t.bytes, f) != t.bytes) { err = \"dflash2: the pack is shorter than its index\"; return false; }\n"
        "        if (t.dtype == \"q8_0\") {   // GGUF blocks -> the tiled qs plane at the tensor's offset, then the d plane (same total bytes)\n"
        "            if (cudaMemcpy(tmp, stage.data(), t.bytes, cudaMemcpyHostToDevice) != cudaSuccess) { err = \"dflash2: weight upload failed\"; return false; }\n"
        "            kernels::df2_q8_tile(tmp, blob_ + t.off, blob_ + t.off + (uint64_t) t.rows * (uint64_t) t.cols, (int) t.cols, t.rows * t.cols / 32, nullptr);\n"
        "            if (cudaDeviceSynchronize() != cudaSuccess) { err = \"dflash2: weight conversion failed\"; return false; }\n"
        "        } else if (t.dtype == \"q4_0\" && t.name.find(\"_codebook\") != std::string::npos) {   // the selector's Q4_0 rows stay in block order (read row by row)\n"
        "            if (cudaMemcpy(blob_ + t.off, stage.data(), t.bytes, cudaMemcpyHostToDevice) != cudaSuccess) { err = \"dflash2: weight upload failed\"; return false; }\n"
        "        } else if (t.dtype == \"q4_0\") {   // GGML Q4_0 blocks -> the tiled nibble plane at the tensor's offset, then the d plane (same total bytes)\n"
        "            if (cudaMemcpy(tmp, stage.data(), t.bytes, cudaMemcpyHostToDevice) != cudaSuccess) { err = \"dflash2: weight upload failed\"; return false; }\n"
        "            kernels::df2_q4_tile(tmp, blob_ + t.off, blob_ + t.off + (uint64_t) t.rows * (uint64_t) t.cols / 2, (int) t.cols, t.rows * t.cols / 32, nullptr);\n"
        "            if (cudaDeviceSynchronize() != cudaSuccess) { err = \"dflash2: weight conversion failed\"; return false; }\n"
        "            q4_ = true;\n"
        "        } else if (cudaMemcpy(blob_ + t.off, stage.data(), t.bytes, cudaMemcpyHostToDevice) != cudaSuccess) {\n"
        "            err = \"dflash2: weight upload failed\";\n"
        "            return false;\n"
        "        }\n"
        "    }",
    ),
    (
        "    for (int l = 0; ok && l < L_; ++l) ok = dev(&kring_[l], (size_t) kRing * NKV_ * HD_) && dev(&vring_[l], (size_t) kRing * NKV_ * HD_);",
        "    const size_t ring_floats = kv_bf16_ ? ((size_t) kRing * NKV_ * HD_ + 1) / 2 : (size_t) kRing * NKV_ * HD_;\n"
        "    for (int l = 0; ok && l < L_; ++l) ok = dev(&kring_[l], ring_floats) && dev(&vring_[l], ring_floats);",
    ),
    (
        "    for (int l = 0; l < L_; ++l) { cudaMemset(kring_[l], 0, (size_t) kRing * NKV_ * HD_ * 4); cudaMemset(vring_[l], 0, (size_t) kRing * NKV_ * HD_ * 4); }",
        "    const size_t ring_bytes = (size_t) kRing * NKV_ * HD_ * (kv_bf16_ ? 2 : 4);\n"
        "    for (int l = 0; l < L_; ++l) { cudaMemset(kring_[l], 0, ring_bytes); cudaMemset(vring_[l], 0, ring_bytes); }",
    ),
    (
        "    if (find(\"candidate_selector.predecessor_codebook\").dtype == \"q4_0\")\n"
        "        std::fprintf(stderr, \"strata dflash2: selector codebooks: Q4_0 rows (about 174 MiB less than bf16)\\n\");",
        "    if (find(\"candidate_selector.predecessor_codebook\").dtype == \"q4_0\")\n"
        "        std::fprintf(stderr, \"strata dflash2: selector codebooks: Q4_0 rows%s, KV ring: %s\\n\",\n"
        "                     cb_pred_d_ ? \" in pinned host RAM (-55 MiB VRAM)\" : \" in VRAM\",\n"
        "                     kv_bf16_ ? \"BF16 (-40 MiB VRAM)\" : \"FP32\");",
    ),
    (
        "            df2_kv_ring(kc_, vc_, f32(p + \"self_attn.k_norm.weight\"), pos, rt_ctx_, kring_[l], vring_[l], kRing, n, NKV_, eps_, cs, tag_, d_meta_ + 18);",
        "            if (kv_bf16_)\n"
        "                df2_kv_ring_bf16(kc_, vc_, f32(p + \"self_attn.k_norm.weight\"), pos, rt_ctx_, reinterpret_cast<uint16_t*>(kring_[l]), reinterpret_cast<uint16_t*>(vring_[l]), kRing, n, NKV_, eps_, cs, tag_, d_meta_ + 18);\n"
        "            else\n"
        "                df2_kv_ring(kc_, vc_, f32(p + \"self_attn.k_norm.weight\"), pos, rt_ctx_, kring_[l], vring_[l], kRing, n, NKV_, eps_, cs, tag_, d_meta_ + 18);",
    ),
    (
        "            if (!skip_part(\"attn\")) df2_attention(qn_, kring_[l], vring_[l], kblk_, v_, d_meta_ + 17, kRing, window_, part_, xqp_, xdp_, cs, tag_, d_meta_ + 18);",
        "            if (!skip_part(\"attn\")) {\n"
        "                if (kv_bf16_)\n"
        "                    df2_attention_bf16(qn_, reinterpret_cast<const uint16_t*>(kring_[l]), reinterpret_cast<const uint16_t*>(vring_[l]), kblk_, v_, d_meta_ + 17, kRing, window_, part_, xqp_, xdp_, cs, tag_, d_meta_ + 18);\n"
        "                else\n"
        "                    df2_attention(qn_, kring_[l], vring_[l], kblk_, v_, d_meta_ + 17, kRing, window_, part_, xqp_, xdp_, cs, tag_, d_meta_ + 18);\n"
        "            }",
    ),
    (
        "        df2_select(hsel_, topval_, toptok_, reinterpret_cast<const uint16_t*>(blob_ + find(\"candidate_selector.predecessor_codebook\").off),\n"
        "                   reinterpret_cast<const uint16_t*>(blob_ + find(\"candidate_selector.successor_codebook\").off), rank_, ndraft_, d_meta_ + 16, out_tok_,\n"
        "                   out_prob_, cs, find(\"candidate_selector.predecessor_codebook\").dtype == \"q4_0\");",
        "        const uint16_t* pred_cb = reinterpret_cast<const uint16_t*>(cb_pred_d_ ? cb_pred_d_ : (blob_ + find(\"candidate_selector.predecessor_codebook\").off));\n"
        "        const uint16_t* succ_cb = reinterpret_cast<const uint16_t*>(cb_succ_d_ ? cb_succ_d_ : (blob_ + find(\"candidate_selector.successor_codebook\").off));\n"
        "        df2_select(hsel_, topval_, toptok_, pred_cb, succ_cb, rank_, ndraft_, d_meta_ + 16, out_tok_,\n"
        "                   out_prob_, cs, find(\"candidate_selector.predecessor_codebook\").dtype == \"q4_0\");",
    ),
    (
        "    blob_ = parent.blob_; blob_shared_ = true;",
        "    blob_ = parent.blob_; blob_shared_ = true;\n"
        "    cb_pred_d_ = parent.cb_pred_d_; cb_succ_d_ = parent.cb_succ_d_; kv_bf16_ = parent.kv_bf16_;",
    ),
    (
        "    const size_t ring_bytes = (size_t) kRing * NKV_ * HD_ * 4;",
        "    const size_t ring_bytes = (size_t) kRing * NKV_ * HD_ * (kv_bf16_ ? 2 : 4);",
    ),
    (
        "                        kernels::df2_kv_ring(cb->kc, cb->vc, f32(p + \"self_attn.k_norm.weight\"), cb->pos, cb->rt,\n"
        "                                             kring_[l], vring_[l], kRing, m, NKV_, eps_, cs_, tag_, d_meta_ + 18);",
        "                        if (kv_bf16_)\n"
        "                            kernels::df2_kv_ring_bf16(cb->kc, cb->vc, f32(p + \"self_attn.k_norm.weight\"), cb->pos, cb->rt,\n"
        "                                                      reinterpret_cast<uint16_t*>(kring_[l]), reinterpret_cast<uint16_t*>(vring_[l]), kRing, m, NKV_, eps_, cs_, tag_, d_meta_ + 18);\n"
        "                        else\n"
        "                            kernels::df2_kv_ring(cb->kc, cb->vc, f32(p + \"self_attn.k_norm.weight\"), cb->pos, cb->rt,\n"
        "                                                 kring_[l], vring_[l], kRing, m, NKV_, eps_, cs_, tag_, d_meta_ + 18);",
    ),
    (
        "    if (graph_taps_ != nullptr && graph_taps_ != taps) { err = \"dflash2: the taps buffer moved after capture\"; return false; }\n"
        "    if (!prof_ && !exec_[n_new]) {\n"
        "        // the staging must hold valid positions while the capture runs the (empty) kernels' parameter checks\n"
        "        for (int i = 0; i < 8; ++i) h_meta_[i] = (int32_t) (pos0 + i);\n"
        "        if (!capture(n_new, taps, err)) return false;\n"
        "        graph_taps_ = taps;\n"
        "    }",
        "    // Honor the no-CUDA-graphs policy on this branch: run eager kernels unless STRATA_DF2_GRAPHS=1.\n"
        "    static const bool df2_graphs = [] { const char* e = std::getenv(\"STRATA_DF2_GRAPHS\"); return e && e[0] == '1'; }();\n"
        "    if (df2_graphs && graph_taps_ != nullptr && graph_taps_ != taps) { err = \"dflash2: the taps buffer moved after capture\"; return false; }\n"
        "    if (df2_graphs && !prof_ && !exec_[n_new]) {\n"
        "        for (int i = 0; i < 8; ++i) h_meta_[i] = (int32_t) (pos0 + i);\n"
        "        if (!capture(n_new, taps, err)) return false;\n"
        "        graph_taps_ = taps;\n"
        "    }",
    ),
    (
        "    } else\n"
        "    if (cudaGraphLaunch(exec_[n_new], cs_) != cudaSuccess) { err = std::string(\"dflash2 draft: \") + cudaGetErrorString(cudaGetLastError()); return false; }",
        "    } else if (!df2_graphs) {\n"
        "        kernels::copy_i32_from_mapped(d_meta_, m_meta_, 32, cs_);\n"
        "        if (!record_context(taps, n_new, cs_, err) || !record_block(cs_, err)) return false;\n"
        "    } else\n"
        "    if (cudaGraphLaunch(exec_[n_new], cs_) != cudaSuccess) { err = std::string(\"dflash2 draft: \") + cudaGetErrorString(cudaGetLastError()); return false; }",
    ),
    (
        "    for (int l = 0; l < L_; ++l) {\n"
        "        if (cudaMemcpy(kv.data() + ((size_t) l * 2) * per, kring_[l], per * 4, cudaMemcpyDeviceToHost) != cudaSuccess ||\n"
        "            cudaMemcpy(kv.data() + ((size_t) l * 2 + 1) * per, vring_[l], per * 4, cudaMemcpyDeviceToHost) != cudaSuccess) { err = \"dflash2: debug ring copy\"; return false; }\n"
        "    }",
        "    if (kv_bf16_) {\n"
        "        std::vector<uint16_t> tmp(per);\n"
        "        auto unpack = [&](const float* src, float* dst) -> bool {\n"
        "            if (cudaMemcpy(tmp.data(), src, per * 2, cudaMemcpyDeviceToHost) != cudaSuccess) return false;\n"
        "            for (size_t i = 0; i < per; ++i) { uint32_t u = (uint32_t) tmp[i] << 16; std::memcpy(dst + i, &u, 4); }\n"
        "            return true;\n"
        "        };\n"
        "        for (int l = 0; l < L_; ++l)\n"
        "            if (!unpack(kring_[l], kv.data() + ((size_t) l * 2) * per) || !unpack(vring_[l], kv.data() + ((size_t) l * 2 + 1) * per)) { err = \"dflash2: debug ring copy\"; return false; }\n"
        "    } else {\n"
        "        for (int l = 0; l < L_; ++l) {\n"
        "            if (cudaMemcpy(kv.data() + ((size_t) l * 2) * per, kring_[l], per * 4, cudaMemcpyDeviceToHost) != cudaSuccess ||\n"
        "                cudaMemcpy(kv.data() + ((size_t) l * 2 + 1) * per, vring_[l], per * 4, cudaMemcpyDeviceToHost) != cudaSuccess) { err = \"dflash2: debug ring copy\"; return false; }\n"
        "        }\n"
        "    }",
    ),
]

ENGINE_CPP_HUNKS = [
    (
        "    // 256 MiB at least, whatever was asked: the launches recorded later take theirs out of the reserve (mind_vram())\n"
        "    reserve_mib_ = opt_.vram_reserve_mib >= 0 ? std::max(opt_.vram_reserve_mib, 256) :",
        "    // 256 MiB floor when CUDA graphs are on; 64 MiB floor when --no-graphs is active\n"
        "    const int min_res = opt_.graphs ? 256 : 64;\n"
        "    reserve_mib_ = opt_.vram_reserve_mib >= 0 ? std::max(opt_.vram_reserve_mib, min_res) :",
    ),
]


def main() -> None:
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(r"D:\PolyStrata-v3")
    patch_one(root / "engine" / "include" / "strata" / "kernels" / "dflash2.hpp", KERNELS_HPP_HUNKS)
    patch_one(root / "engine" / "include" / "strata" / "core" / "dflash2.hpp", CORE_HPP_HUNKS)
    patch_one(root / "engine" / "src" / "kernels" / "cuda" / "dflash2.cu", CU_HUNKS)
    patch_one(root / "engine" / "src" / "core" / "dflash2.cpp", CORE_CPP_HUNKS)
    patch_one(root / "engine" / "src" / "poly" / "engine.cpp", ENGINE_CPP_HUNKS)


if __name__ == "__main__":
    main()

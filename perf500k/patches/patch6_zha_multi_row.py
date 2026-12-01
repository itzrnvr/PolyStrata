"""patch6_zha_multi_row.py — Part 2: multi-row cached ZHA + rollback-safe decode.

Fixes three bottlenecks when verifying multiple tokens (n = 2..8, e.g. DFlash2 or --lookup)
with ZHA full-attention layers:
  1. inkling2.cpp: zwd_ sized for up to clamp(opt_.window, 4, 8) rows and `small` enabled for
     multi-row cached decode so verify steps stay inside zwd_ and do not call zha_widen()
     (which evicted GPU experts via shrink_cache).
  2. inkling2.cpp: speculative rollbacks (small pos_ < S.zpos) keep S.zcache warm (evicting
     only chunks >= pos_ / C if a chunk boundary was crossed) and skip the ~1000-row PCIe
     q4_to_q8 ring refill.
  3. inkling2_zha.cu/.hpp: enable the cached fast `dec` path (VRAM chunk pool + side-stream
     overlapped PCIe fill + fused multi-row summary scoring + joint group selection +
     L2-friendly multi-row tail/exact kernels) for rows in 2..8, leaving rows == 1 untouched.

Opt-out A/B switch: STRATA_ZHA_MULTI=0 restores the previous behaviour.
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


HPP_HUNKS = [
    (
        "/// Forget every chunk the cache holds (the sequence jumped: the leaves may hold other rows now).\n"
        "void zha_cache_clear(ZhaCache& cache, int kv_heads, int max_chunks, void* stream);",
        "/// STRATA_ZHA_MULTI (default 1): fast multi-row cached decode and rollback-safe ZHA.\n"
        "bool zha_multi_on();\n\n"
        "/// Forget every chunk the cache holds (the sequence jumped: the leaves may hold other rows now).\n"
        "void zha_cache_clear(ZhaCache& cache, int kv_heads, int max_chunks, void* stream);\n\n"
        "/// Forget only chunks >= from_chunk (speculative rollback across a chunk boundary).\n"
        "void zha_cache_evict_from(ZhaCache& cache, int kv_heads, int max_chunks, int from_chunk, void* stream);",
    ),
]

CPP_HUNKS = [
    (
        "    if (zlend_) {   // an answer's token's own: rows of 4 at most, the same maps and lists\n"
        "        const size_t hd = (size_t) 4 * zha_max_chunks_;",
        "    if (zlend_) {   // an answer's token's own: rows of 4 (or up to 8 for speculative verify), the same maps and lists\n"
        "        const int zdec = ink::zha_multi_on() ? std::clamp(opt_.window, 4, 8) : 4;\n"
        "        const size_t hd = (size_t) zdec * zha_max_chunks_;",
    ),
    (
        "    if (pos_ != S.zpos) {\n"
        "        const int64_t refill = std::max<int64_t>(0, pos_ - (zring_ - rows_));\n"
        "        if (refill < pos_) {   // 4-bit leaves to the Q8_0 ring\n"
        "            ink::q4_to_q8(S.kc, S.ksc, refill, S.rkc, S.rks, refill, zring_, hk, (int) (pos_ - refill), st_);\n"
        "            ink::q4_to_q8(S.vc, S.vsc, refill, S.rvc, S.rvs, refill, zring_, hk, (int) (pos_ - refill), st_);\n"
        "            ink::zha_debug_sync(st_, \"refill\", pos_, n, S.zbuilt, S.zcap);\n"
        "        }\n"
        "        S.zbuilt = std::min(S.zbuilt, (int) (pos_ / C));\n"
        "        ink::zha_cache_clear(S.zcache, n_kv_, zha_max_chunks_, st_);\n"
        "        // the read under way's end too: its start (prompt_begins()) gave the room for all of it\n"
        "        const int want = (int) (std::max<int64_t>(pos_ + n, read_end_) / C) + 1;\n"
        "        if (zgrow_ && !zread_full_ && S.zcap > zcap0_ && 4 * want <= S.zcap) {   // a short context again\n"
        "            int cap = zcap0_;\n"
        "            while (cap < want) cap *= 2;\n"
        "            zha_recap(S, std::min(cap, zha_max_chunks_));\n"
        "        }\n"
        "        zha_room(S, (int) (pos_ / C));\n"
        "        ink::zha_build(S.zrefs, leaves, (int64_t) opt_.max_context + 1, S.zbuilt, (int) (pos_ / C), C, zha_.R, n_kv_,\n"
        "                       zha_max_chunks_, S.zk, S.zv, S.zb, st_, zha_q8n(S.zcap));\n"
        "        ink::zha_debug_sync(st_, \"build_jump\", pos_, n, S.zbuilt, S.zcap);\n"
        "        S.zbuilt = (int) (pos_ / C);\n"
        "    }",
        "    if (pos_ != S.zpos) {\n"
        "        // A speculative rejection rewinds pos_ by at most the draft window: rows before pos_ are already\n"
        "        // in the ring and sealed chunks before pos_ / C are unchanged in S.zcache.\n"
        "        const bool spec_rb = ink::zha_multi_on() && pos_ > 0 && S.zpos > pos_ &&\n"
        "                             (S.zpos - pos_) <= std::max(opt_.window, 16) &&\n"
        "                             (S.zpos - pos_) < (zring_ - zha_.recent - 2 * C) &&\n"
        "                             S.zbuilt >= (int) (pos_ / C);\n"
        "        if (spec_rb) {\n"
        "            const int old_built = S.zbuilt;\n"
        "            S.zbuilt = std::min(S.zbuilt, (int) (pos_ / C));\n"
        "            if (old_built > S.zbuilt)\n"
        "                ink::zha_cache_evict_from(S.zcache, n_kv_, zha_max_chunks_, S.zbuilt, st_);\n"
        "        } else {\n"
        "            const int64_t refill = std::max<int64_t>(0, pos_ - (zring_ - rows_));\n"
        "            if (refill < pos_) {   // 4-bit leaves to the Q8_0 ring\n"
        "                ink::q4_to_q8(S.kc, S.ksc, refill, S.rkc, S.rks, refill, zring_, hk, (int) (pos_ - refill), st_);\n"
        "                ink::q4_to_q8(S.vc, S.vsc, refill, S.rvc, S.rvs, refill, zring_, hk, (int) (pos_ - refill), st_);\n"
        "                ink::zha_debug_sync(st_, \"refill\", pos_, n, S.zbuilt, S.zcap);\n"
        "            }\n"
        "            S.zbuilt = std::min(S.zbuilt, (int) (pos_ / C));\n"
        "            ink::zha_cache_clear(S.zcache, n_kv_, zha_max_chunks_, st_);\n"
        "            // the read under way's end too: its start (prompt_begins()) gave the room for all of it\n"
        "            const int want = (int) (std::max<int64_t>(pos_ + n, read_end_) / C) + 1;\n"
        "            if (zgrow_ && !zread_full_ && S.zcap > zcap0_ && 4 * want <= S.zcap) {   // a short context again\n"
        "                int cap = zcap0_;\n"
        "                while (cap < want) cap *= 2;\n"
        "                zha_recap(S, std::min(cap, zha_max_chunks_));\n"
        "            }\n"
        "            zha_room(S, (int) (pos_ / C));\n"
        "            ink::zha_build(S.zrefs, leaves, (int64_t) opt_.max_context + 1, S.zbuilt, (int) (pos_ / C), C, zha_.R, n_kv_,\n"
        "                           zha_max_chunks_, S.zk, S.zv, S.zb, st_, zha_q8n(S.zcap));\n"
        "            ink::zha_debug_sync(st_, \"build_jump\", pos_, n, S.zbuilt, S.zcap);\n"
        "            S.zbuilt = (int) (pos_ / C);\n"
        "        }\n"
        "    }",
    ),
    (
        "    const bool small = zlend_ && n == 1 && zha_pool_ > 0;",
        "    const int per_h = n_head_ / n_kv_;\n"
        "    const bool can_multi = ink::zha_multi_on() && per_h > 1 && per_h <= 3 &&\n"
        "                           (size_t) zha_max_chunks_ * sizeof(float) <= 64 * 1024 + 4096 &&\n"
        "                           1 + std::min(zha_.max_sel, zha_max_chunks_) <= zha_pool_;\n"
        "    const int zdec_max = can_multi ? std::clamp(opt_.window, 4, 8) : 1;\n"
        "    const bool small = zlend_ && n >= 1 && n <= zdec_max && zha_pool_ > 0;",
    ),
]

MULTI_KERNELS = r"""
// Multi-row cached decode kernels (rows in 2..8, STRATA_ZHA_MULTI=1): read summaries once across rows,
// pick a shared top-B chunk set per KV group (guaranteed <= P), and run L2-friendly multi-row tail/exact.
__global__ void __launch_bounds__(128) zha_score_dec_multi_kernel(const float* __restrict__ q,
                                                                  const int8_t* __restrict__ codes, size_t q8n,
                                                                  const float* __restrict__ bhat, int nch,
                                                                  int max_chunks, int n_head, int per, int rows,
                                                                  float* __restrict__ score, uint8_t* __restrict__ rstar,
                                                                  size_t hs) {
    __shared__ float qs[8][3][kZhaDim];
    const int g = blockIdx.y;
    const float sc = rsqrtf((float) kZhaDim);
    const int total_q = rows * per * kZhaDim;
    for (int i = threadIdx.x; i < total_q; i += blockDim.x) {
        const int d = i % kZhaDim;
        const int rem = i / kZhaDim;
        const int p = rem % per;
        const int t = rem / per;
        qs[t][p][d] = q[((size_t) t * n_head + (size_t) g * per + p) * kZhaDim + d] * sc;
    }
    __syncthreads();
    const int c = blockIdx.x * 32 + (threadIdx.x >> 2), r = threadIdx.x & 3;
    const bool live = c < nch;
    const size_t row = ((size_t) g * zq_cap(q8n, max_chunks) + (live ? c : 0)) * 4 + r;
    const uint16_t* scales = zq_scales(codes, q8n);
    const uint2 su = *reinterpret_cast<const uint2*>(scales + row * 4);
    const float ds[4] = {
        __half2float(__ushort_as_half((uint16_t) (su.x & 0xffff))),
        __half2float(__ushort_as_half((uint16_t) (su.x >> 16))),
        __half2float(__ushort_as_half((uint16_t) (su.y & 0xffff))),
        __half2float(__ushort_as_half((uint16_t) (su.y >> 16))),
    };
    const float bb = bhat[row];
    if (zq_4(q8n)) {
        const uint4* cr = reinterpret_cast<const uint4*>(codes + row * (kZhaDim / 2));
        uint4 x[4];
#pragma unroll
        for (int i = 0; i < 4; ++i) x[i] = cr[i];
        for (int t = 0; t < rows; ++t) {
            float acc[3] = {0.f, 0.f, 0.f};
#pragma unroll
            for (int b = 0; b < 4; ++b) {
                const uint32_t w4[4] = {x[b].x, x[b].y, x[b].z, x[b].w};
                float part[3] = {0.f, 0.f, 0.f};
#pragma unroll
                for (int k = 0; k < 4; ++k)
#pragma unroll
                    for (int n = 0; n < 8; ++n) {
                        const int d0 = 32 * b + 8 * k + n;
                        const float a0 = (float) ((int) ((w4[k] >> (4 * n)) & 15) - 8);
#pragma unroll
                        for (int p = 0; p < 3; ++p)
                            if (p < per) part[p] += a0 * qs[t][p][d0];
                    }
#pragma unroll
                for (int p = 0; p < 3; ++p) acc[p] += part[p] * ds[b];
            }
#pragma unroll
            for (int p = 0; p < 3; ++p) {
                if (p >= per) break;
                float v = acc[p] + bb;
                int arg = r;
#pragma unroll
                for (int o = 1; o < 4; o <<= 1) {
                    const float ov = __shfl_xor_sync(0xffffffffu, v, o);
                    const int oa = __shfl_xor_sync(0xffffffffu, arg, o);
                    if (ov > v || (ov == v && oa < arg)) v = ov, arg = oa;
                }
                if (live && r == 0) {
                    const size_t at = (size_t) (g * per + p) * hs + (size_t) t * max_chunks + c;
                    score[at] = v;
                    rstar[at] = (uint8_t) arg;
                }
            }
        }
    } else {
        const uint4* cr = reinterpret_cast<const uint4*>(codes + row * kZhaDim);
        uint4 x[8];
#pragma unroll
        for (int i = 0; i < 8; ++i) x[i] = cr[i];
        for (int t = 0; t < rows; ++t) {
            float acc[3] = {0.f, 0.f, 0.f};
#pragma unroll
            for (int b = 0; b < 4; ++b) {
                float part[3] = {0.f, 0.f, 0.f};
#pragma unroll
                for (int h2 = 0; h2 < 2; ++h2) {
                    const uint4 u = x[2 * b + h2];
                    const uint32_t w4[4] = {u.x, u.y, u.z, u.w};
#pragma unroll
                    for (int k = 0; k < 4; ++k) {
                        const int d0 = 32 * b + 16 * h2 + 4 * k;
                        const float a0 = (float) (int8_t) (w4[k] & 0xff), a1 = (float) (int8_t) ((w4[k] >> 8) & 0xff),
                                    a2 = (float) (int8_t) ((w4[k] >> 16) & 0xff), a3 = (float) (int8_t) (w4[k] >> 24);
#pragma unroll
                        for (int p = 0; p < 3; ++p)
                            if (p < per)
                                part[p] += a0 * qs[t][p][d0] + a1 * qs[t][p][d0 + 1] + a2 * qs[t][p][d0 + 2] + a3 * qs[t][p][d0 + 3];
                    }
                }
#pragma unroll
                for (int p = 0; p < 3; ++p) acc[p] += part[p] * ds[b];
            }
#pragma unroll
            for (int p = 0; p < 3; ++p) {
                if (p >= per) break;
                float v = acc[p] + bb;
                int arg = r;
#pragma unroll
                for (int o = 1; o < 4; o <<= 1) {
                    const float ov = __shfl_xor_sync(0xffffffffu, v, o);
                    const int oa = __shfl_xor_sync(0xffffffffu, arg, o);
                    if (ov > v || (ov == v && oa < arg)) v = ov, arg = oa;
                }
                if (live && r == 0) {
                    const size_t at = (size_t) (g * per + p) * hs + (size_t) t * max_chunks + c;
                    score[at] = v;
                    rstar[at] = (uint8_t) arg;
                }
            }
        }
    }
}

__global__ void __launch_bounds__(1024) zha_pick_select_dec_multi_kernel(const float* __restrict__ score, int per,
                                                                         size_t hs, int max_chunks, long long pos,
                                                                         int rows, int C, int recent, float budget,
                                                                         int min_chunks, int max_sel,
                                                                         uint8_t* __restrict__ sel,
                                                                         const int* __restrict__ pmap, float stick) {
    extern __shared__ float pk[];
    __shared__ float red[32], top[8][3];
    __shared__ int hist[1024], sums[32];
    __shared__ int found, above_s;
    const int g = blockIdx.x, tid = threadIdx.x, lane = tid & 31, w = tid >> 5, nt = blockDim.x;
    score += (size_t) g * per * hs;
    sel += (size_t) g * hs;
    long long fr;
    const int nf = zha_far(pos, C, recent, &fr);
    for (int t = 0; t < rows; ++t) {
        for (int h = 0; h < per; ++h) {
            float m = -INFINITY;
            for (int i = tid; i < nf; i += nt) m = fmaxf(m, score[(size_t) h * hs + (size_t) t * max_chunks + 1 + i]);
            const float mv = zha_block_max(m, red);
            if (tid == 0) top[t][h] = mv;
        }
    }
    __syncthreads();
    float mn = INFINITY, mx = -INFINITY;
    if (pmap) pmap += (size_t) g * max_chunks;
    for (int i = tid; i < nf; i += nt) {
        float v = -INFINITY;
        for (int t = 0; t < rows; ++t)
            for (int h = 0; h < per; ++h)
                v = fmaxf(v, score[(size_t) h * hs + (size_t) t * max_chunks + 1 + i] - top[t][h]);
        if (pmap && pmap[1 + i] >= 0) v += stick;
        pk[i] = v;
        mn = fminf(mn, v), mx = fmaxf(mx, v);
    }
    const float lo = zha_block_min(mn, red), hi = zha_block_max(mx, red);
    const int B = nf ? min(nf, max(min_chunks, min(max_sel, (int) lrintf(budget * nf)))) : 0;
    float thr = -INFINITY;
    int hsum0 = -1, k0rec = -1;
    if (B < nf && hi > lo) {
        float a = lo, width = (hi - lo) / 1024.f;
        bool top_bin = true;
        float b_end = INFINITY;
        int need = B;
        for (int level = 0; level < 2; ++level) {
            for (int k = tid; k < 1024; k += nt) hist[k] = 0;
            if (tid == 0) found = 0, above_s = 0;
            __syncthreads();
            for (int i = tid; i < nf; i += nt) {
                const float v = pk[i];
                if (v < a || v >= b_end) continue;
                const int bin = min(1023, max(0, (int) ((v - a) / width)));
                atomicAdd(&hist[bin], 1);
            }
            __syncthreads();
            int v = tid < 1024 ? hist[1023 - tid] : 0;
            for (int o = 1; o < 32; o <<= 1) {
                const int t2 = __shfl_up_sync(0xffffffffu, v, o);
                if (lane >= o) v += t2;
            }
            if (lane == 31) sums[w] = v;
            __syncthreads();
            if (w == 0) {
                int s = lane < (nt >> 5) ? sums[lane] : 0;
                for (int o = 1; o < 32; o <<= 1) {
                    const int t2 = __shfl_up_sync(0xffffffffu, s, o);
                    if (lane >= o) s += t2;
                }
                sums[lane] = s;
            }
            __syncthreads();
            const int S = v + (w ? sums[w - 1] : 0);
            const int Sabove = S - (tid < 1024 ? hist[1023 - tid] : 0);
            if (tid < 1024 && S >= need && Sabove < need) found = 1023 - tid, above_s = Sabove;
            __syncthreads();
            const int k = found;
            if (level == 0 && tid == 0) {
                int hsum = 0;
                for (int q = 0; q < 1024; ++q) hsum += hist[q];
                hsum0 = hsum; k0rec = k;
            }
            need -= above_s;
            a = a + k * width;
            b_end = (top_bin && k == 1023) ? b_end : a + width;
            top_bin = top_bin && k == 1023;
            width /= 1024.f;
            __syncthreads();
        }
        thr = a;
    }
    for (int c = tid; c < max_chunks; c += nt) sel[c] = c >= 1 && c <= nf && pk[c - 1] >= thr;
    __syncthreads();
    zha_cap_sel(sel, max_chunks, B, nt);
    __syncthreads();
    int cnt_mine = 0;
    for (int c = tid; c < max_chunks; c += nt) cnt_mine += sel[c] != 0;
    for (int o = 16; o > 0; o >>= 1) cnt_mine += __shfl_xor_sync(0xffffffffu, cnt_mine, o);
    if (lane == 0) red[w] = (float) cnt_mine;
    __syncthreads();
    if (tid == 0) {
        int cnt = 0;
        for (int k = 0; k < (nt >> 5); ++k) cnt += (int) red[k];
        zha_sel_stats[g][0] = nf; zha_sel_stats[g][1] = B; zha_sel_stats[g][2] = cnt; zha_sel_stats[g][3] = __float_as_int(thr);
        zha_sel_stats[g][4] = __float_as_int(lo); zha_sel_stats[g][5] = __float_as_int(hi);
        zha_sel_stats[g][6] = hsum0; zha_sel_stats[g][7] = k0rec;
    }
}

__global__ void __launch_bounds__(128) zha_tail_dec_multi_kernel(const float* __restrict__ score,
                                                                 const uint8_t* __restrict__ rstar,
                                                                 const uint8_t* __restrict__ sel,
                                                                 const __half* __restrict__ vhat, size_t q8n,
                                                                 int max_chunks, long long pos, int n_head, int kv,
                                                                 int R, int C, int recent, size_t hs,
                                                                 float* __restrict__ part, int seg_base, int seg_total) {
    __shared__ float red[32], wl[4], wo[4][kZhaDim];
    const int t = blockIdx.x, seg = blockIdx.y, head = blockIdx.z, segs = gridDim.y, lane = threadIdx.x & 31, w = threadIdx.x >> 5;
    const int per = n_head / kv, g = head / per;
    score += (size_t) head * hs + (size_t) t * max_chunks;
    rstar += (size_t) head * hs + (size_t) t * max_chunks;
    sel += (size_t) g * hs;
    long long fr;
    const int nf = zha_far(pos, C, recent, &fr);
    const int cps = (nf + segs - 1) / segs, c0 = 1 + seg * cps, c1 = min(nf + 1, c0 + cps);
    float mx = -INFINITY;
    for (int c = c0 + threadIdx.x; c < c1; c += blockDim.x)
        if (!sel[c]) mx = fmaxf(mx, score[c]);
    const float M = zha_block_max(mx, red);
    const int sub = lane >> 3, dg = lane & 7;
    const uint8_t* codes = reinterpret_cast<const uint8_t*>(vhat);
    const uint16_t* scl = zq_scales(vhat, q8n);
    float z = 0.f, acc16[16];
#pragma unroll
    for (int i = 0; i < 16; ++i) acc16[i] = 0.f;
    if (M != -INFINITY)
        for (int b0 = c0 + 32 * w; b0 < c1; b0 += 128) {
            const int c = b0 + lane;
            const bool live = c < c1 && !sel[c];
            const float wt = live ? expf(score[c] - M) : 0.f;
            const int r = live ? rstar[c] : 0;
            z += wt;
            uint2 cw[8];
            float sc[8], wv[8];
#pragma unroll
            for (int st = 0; st < 8; ++st) {
                const int jj = 4 * st + sub;
                wv[st] = __shfl_sync(0xffffffffu, wt, jj);
                const int rj = __shfl_sync(0xffffffffu, r, jj);
                const int cj = min(b0 + jj, c1 - 1);
                const size_t row = ((size_t) g * zq_cap(q8n, max_chunks) + cj) * R + rj;
                cw[st] = *reinterpret_cast<const uint2*>(codes + row * (kZhaDim / 2) + 8 * dg);
                sc[st] = __half2float(__ushort_as_half(scl[row * 4 + dg / 2]));
            }
#pragma unroll
            for (int st = 0; st < 8; ++st) {
                const float f = wv[st] * sc[st];
                const uint32_t ww[2] = {cw[st].x, cw[st].y};
#pragma unroll
                for (int i = 0; i < 16; ++i) acc16[i] += f * (float) ((int) ((ww[i / 8] >> (4 * (i % 8))) & 15) - 8);
            }
        }
    z = warp_sum(z);
    if (lane == 0) wl[w] = z;
#pragma unroll
    for (int i = 0; i < 16; ++i) {
        float x = acc16[i];
        x += __shfl_xor_sync(0xffffffffu, x, 8);
        x += __shfl_xor_sync(0xffffffffu, x, 16);
        if (sub == 0) wo[w][16 * dg + i] = x;
    }
    __syncthreads();
    if (w != 0) return;
    float Z = 0.f, o[4] = {0.f, 0.f, 0.f, 0.f};
    for (int k = 0; k < 4; ++k) {
        Z += wl[k];
#pragma unroll
        for (int i = 0; i < 4; ++i) o[i] += wo[k][4 * lane + i];
    }
    float* pp = part + (((size_t) t * n_head + head) * seg_total + seg_base + seg) * (kZhaDim + 2);
#pragma unroll
    for (int i = 0; i < 4; ++i) pp[4 * lane + i] = o[i];
    if (lane == 0) pp[kZhaDim] = Z > 0.f ? M : -INFINITY, pp[kZhaDim + 1] = Z;
}

__global__ void __launch_bounds__(128) zha_exact_dec_group_multi_kernel(const float* __restrict__ q, ZhaKv pool,
                                                                        const int* __restrict__ cmap,
                                                                        const int* __restrict__ glist, ZhaKv ring,
                                                                        long long n_ring, int max_chunks, long long pos,
                                                                        int n_head, int C, int recent,
                                                                        const float* __restrict__ rr,
                                                                        const float* __restrict__ table, int extent,
                                                                        int nrel, float* __restrict__ part,
                                                                        int seg_total, int P) {
    constexpr int PER = 3, KPS = 4;
    __shared__ float qs[PER][kZhaDim], rv[PER][16], wm[4][PER], wl[4][PER], wo[4][PER][kZhaDim];
    const int t = blockIdx.x, seg = blockIdx.y, g = blockIdx.z, segs = gridDim.y, lane = threadIdx.x & 31, w = threadIdx.x >> 5;
    const float sc = rsqrtf((float) kZhaDim);
    for (int i = threadIdx.x; i < PER * kZhaDim; i += blockDim.x)
        qs[i / kZhaDim][i % kZhaDim] = q[((size_t) t * n_head + (size_t) g * PER + i / kZhaDim) * kZhaDim + i % kZhaDim] * sc;
    for (int i = threadIdx.x; i < PER * nrel; i += blockDim.x)
        rv[i / nrel][i % nrel] = rr[((size_t) t * n_head + (size_t) g * PER + i / nrel) * nrel + i % nrel];
    __syncthreads();
    const long long own = pos + t;
    long long fr;
    zha_far(pos, C, recent, &fr);
    const int* gl = glist + (size_t) g * (max_chunks + 1);
    const int nl = gl[0];
    ZASSERT(nl >= 0 && nl <= max_chunks);
    const int rc0 = (int) (fr / C), last = (int) (own / C), nr = last - rc0 + 1;
    const int items = nl + nr;
    const int per_seg = (items + segs - 1) / segs, i0 = seg * per_seg, i1 = min(items, i0 + per_seg);
    cmap += (size_t) g * max_chunks;
    constexpr int LPK = 32 / KPS, DPL = kZhaDim / LPK;
    const int sub = lane / LPK, dg = lane % LPK;
    float m[PER], l[PER], acc16[PER][DPL];
#pragma unroll
    for (int p = 0; p < PER; ++p) {
        m[p] = -INFINITY, l[p] = 0.f;
#pragma unroll
        for (int i = 0; i < DPL; ++i) acc16[p][i] = 0.f;
    }
    for (int it = i0 + w; it < i1; it += 4) {
        int c;
        bool from_ring;
        if (it < nl) {
            c = gl[1 + it];
            ZASSERT(c >= 0 && c < max_chunks);
            if ((long long) c * C >= fr) continue;
            from_ring = false;
        } else {
            c = rc0 + (it - nl);
            from_ring = true;
        }
        const long long j0 = (long long) c * C, j1 = min(j0 + C, own + 1);
        const int slot = from_ring ? 0 : cmap[c] & ~kZhaMiss;
        if (!from_ring && !(cmap[c] >= 0 && slot < (g + 1) * P)) {
            if (atomicCAS(&zha_trap_flag, 0, 1) == 0) {
                zha_trap_info[0] = c; zha_trap_info[1] = slot; zha_trap_info[2] = g; zha_trap_info[3] = P;
                zha_trap_info[4] = cmap[c]; zha_trap_info[5] = (int) own; zha_trap_info[6] = nl; zha_trap_info[7] = it;
            }
            continue;
        }
        float s[2][PER];
#pragma unroll
        for (int h2 = 0; h2 < 2; ++h2) {
            const long long j = j0 + lane + 32 * h2;
            float dot[PER] = {0.f, 0.f, 0.f};
            if (j < j1) {
                if (from_ring) zha_key_ring(ring, (size_t) (j % n_ring) * ring.row + (size_t) g * kZhaDim, qs, dot);
                else zha_key_pool(pool, (size_t) slot * C + (size_t) (j - j0), qs, dot);
                const long long dd = own - j;
                if (dd < extent) {
                    const float* tt = table + (size_t) dd * nrel;
                    for (int k2 = 0; k2 < nrel; ++k2) {
                        const float tv = tt[k2];
#pragma unroll
                        for (int p = 0; p < PER; ++p) dot[p] += rv[p][k2] * tv;
                    }
                }
            }
#pragma unroll
            for (int p = 0; p < PER; ++p) s[h2][p] = j < j1 ? dot[p] : -INFINITY;
        }
        float cm[PER], p0[PER], p1[PER], cz[PER];
#pragma unroll
        for (int p = 0; p < PER; ++p) {
            float v = fmaxf(s[0][p], s[1][p]);
            for (int o = 16; o > 0; o >>= 1) v = fmaxf(v, __shfl_xor_sync(0xffffffffu, v, o));
            cm[p] = v;
            p0[p] = s[0][p] == -INFINITY ? 0.f : expf(s[0][p] - v);
            p1[p] = s[1][p] == -INFINITY ? 0.f : expf(s[1][p] - v);
            cz[p] = warp_sum(p0[p] + p1[p]);
        }
        float pe0[PER], pe1[PER];
#pragma unroll
        for (int p = 0; p < PER; ++p) {
            const float nm = fmaxf(m[p], cm[p]), f = m[p] == -INFINITY ? 0.f : expf(m[p] - nm), e = expf(cm[p] - nm);
            l[p] = l[p] * f + cz[p] * e;
#pragma unroll
            for (int i = 0; i < DPL; ++i) acc16[p][i] *= f;
            pe0[p] = p0[p] * e, pe1[p] = p1[p] * e;
            m[p] = nm;
        }
        const int nk = (int) (j1 - j0);
        constexpr int STEPS = 16 / KPS;
        for (int kb = 0; kb < nk; kb += 16) {
            uint4 cw[STEPS];
            float vsc[STEPS];
#pragma unroll
            for (int st = 0; st < STEPS; ++st) {
                const int kk = kb + KPS * st + sub;
                cw[st] = make_uint4(0u, 0u, 0u, 0u), vsc[st] = 0.f;
                if (kk < nk) {
                    if (from_ring) {
                        const size_t at = (size_t) ((j0 + kk) % n_ring) * ring.row + (size_t) g * kZhaDim + DPL * dg;
                        if constexpr (DPL == 16) cw[st] = *reinterpret_cast<const uint4*>(ring.vc + at);
                        else {
                            const uint2 u = *reinterpret_cast<const uint2*>(ring.vc + at);
                            cw[st] = make_uint4(u.x, u.y, 0u, 0u);
                        }
                        vsc[st] = __half2float(__ushort_as_half(ring.vs[at / 32]));
                    } else {
                        const size_t at = ((size_t) slot * C + kk) * kZhaDim + DPL * dg;
                        if constexpr (DPL == 16) {
                            const uint2 u = *reinterpret_cast<const uint2*>(pool.vc + at / 2);
                            cw[st] = make_uint4(u.x, u.y, 0u, 0u);
                        } else {
                            cw[st].x = *reinterpret_cast<const uint32_t*>(pool.vc + at / 2);
                        }
                        vsc[st] = __half2float(__ushort_as_half(pool.vs[at / 32]));
                    }
                }
            }
#pragma unroll
            for (int st = 0; st < STEPS; ++st) {
                const int k0 = kb + KPS * st, kk = k0 + sub;
                float wv[PER];
#pragma unroll
                for (int p = 0; p < PER; ++p) wv[p] = __shfl_sync(0xffffffffu, k0 < 32 ? pe0[p] : pe1[p], (k0 & 31) + sub);
                if (kk < nk) {
                    float v[DPL];
                    const uint32_t ww[4] = {cw[st].x, cw[st].y, cw[st].z, cw[st].w};
                    if (from_ring) {
#pragma unroll
                        for (int i = 0; i < DPL; ++i) v[i] = (float) (int8_t) ((ww[i / 4] >> (8 * (i % 4))) & 0xff) * vsc[st];
                    } else {
#pragma unroll
                        for (int i = 0; i < DPL; ++i) v[i] = (float) ((int) ((ww[i / 8] >> (4 * (i % 8))) & 15) - 8) * vsc[st];
                    }
#pragma unroll
                    for (int p = 0; p < PER; ++p)
#pragma unroll
                        for (int i = 0; i < DPL; ++i) acc16[p][i] += wv[p] * v[i];
                }
            }
        }
    }
#pragma unroll
    for (int p = 0; p < PER; ++p) {
        if (lane == 0) wm[w][p] = m[p], wl[w][p] = l[p];
#pragma unroll
        for (int i = 0; i < DPL; ++i) {
            float x = acc16[p][i];
#pragma unroll
            for (int o = LPK; o < 32; o <<= 1) x += __shfl_xor_sync(0xffffffffu, x, o);
            if (sub == 0) wo[w][p][DPL * dg + i] = x;
        }
    }
    __syncthreads();
    if (w >= PER) return;
    const int p = w;
    float M = -INFINITY;
    for (int k = 0; k < 4; ++k) M = fmaxf(M, wm[k][p]);
    float Z = 0.f, o[4] = {0.f, 0.f, 0.f, 0.f};
    for (int k = 0; k < 4; ++k) {
        if (wm[k][p] == -INFINITY) continue;
        const float f = expf(wm[k][p] - M);
        Z += wl[k][p] * f;
#pragma unroll
        for (int i = 0; i < 4; ++i) o[i] += wo[k][p][4 * lane + i] * f;
    }
    float* pp = part + (((size_t) t * n_head + (size_t) g * PER + p) * seg_total + seg) * (kZhaDim + 2);
#pragma unroll
    for (int i = 0; i < 4; ++i) pp[4 * lane + i] = o[i];
    if (lane == 0) pp[kZhaDim] = M, pp[kZhaDim + 1] = Z;
}

__global__ void __launch_bounds__(128) zha_exact_dec_multi_kernel(const float* __restrict__ q, ZhaKv pool,
                                                                  const int* __restrict__ cmap,
                                                                  const int* __restrict__ glist, ZhaKv ring,
                                                                  long long n_ring, int max_chunks, long long pos,
                                                                  int n_head, int kv, int C, int recent,
                                                                  const float* __restrict__ rr,
                                                                  const float* __restrict__ table, int extent, int nrel,
                                                                  float* __restrict__ part, int seg_total, int P) {
    __shared__ float qs[kZhaDim], rv[32], wm[4], wl[4], wo[4][kZhaDim];
    const int t = blockIdx.x, seg = blockIdx.y, head = blockIdx.z, segs = gridDim.y, lane = threadIdx.x & 31, w = threadIdx.x >> 5;
    const int g = head / (n_head / kv);
    const float sc = rsqrtf((float) kZhaDim);
    for (int i = threadIdx.x; i < kZhaDim; i += blockDim.x) qs[i] = q[((size_t) t * n_head + head) * kZhaDim + i] * sc;
    if ((int) threadIdx.x < nrel) rv[threadIdx.x] = rr[((size_t) t * n_head + head) * nrel + threadIdx.x];
    __syncthreads();
    const long long own = pos + t;
    long long fr;
    zha_far(pos, C, recent, &fr);
    const int* gl = glist + (size_t) g * (max_chunks + 1);
    const int nl = gl[0];
    ZASSERT(nl >= 0 && nl <= max_chunks);
    const int rc0 = (int) (fr / C), last = (int) (own / C), nr = last - rc0 + 1;
    const int items = nl + nr;
    const int per_seg = (items + segs - 1) / segs, i0 = seg * per_seg, i1 = min(items, i0 + per_seg);
    cmap += (size_t) g * max_chunks;
    float m = -INFINITY, l = 0.f, acc[4] = {0.f, 0.f, 0.f, 0.f};
    for (int it = i0 + w; it < i1; it += 4) {
        int c;
        bool from_ring;
        if (it < nl) {
            c = gl[1 + it];
            ZASSERT(c >= 0 && c < max_chunks);
            if ((long long) c * C >= fr) continue;
            from_ring = false;
        } else {
            c = rc0 + (it - nl);
            from_ring = true;
        }
        const long long j0 = (long long) c * C, j1 = min(j0 + C, own + 1);
        const int slot = from_ring ? 0 : cmap[c] & ~kZhaMiss;
        if (!from_ring && !(cmap[c] >= 0 && slot < (g + 1) * P)) {
            if (atomicCAS(&zha_trap_flag, 0, 1) == 0) {
                zha_trap_info[0] = c; zha_trap_info[1] = slot; zha_trap_info[2] = g; zha_trap_info[3] = P;
                zha_trap_info[4] = cmap[c]; zha_trap_info[5] = (int) own; zha_trap_info[6] = nl; zha_trap_info[7] = it;
            }
            continue;
        }
        float s2[2];
#pragma unroll
        for (int h2 = 0; h2 < 2; ++h2) {
            const long long j = j0 + lane + 32 * h2;
            float s = -INFINITY;
            if (j < j1) {
                float dot = 0.f;
                if (from_ring) {
                    const size_t at = (size_t) (j % n_ring) * ring.row + (size_t) g * kZhaDim;
                    const uint4* kr = reinterpret_cast<const uint4*>(ring.kc + at);
                    const uint2 su = *reinterpret_cast<const uint2*>(ring.ks + at / 32);
                    const uint16_t sv[4] = {(uint16_t) (su.x & 0xffff), (uint16_t) (su.x >> 16),
                                            (uint16_t) (su.y & 0xffff), (uint16_t) (su.y >> 16)};
#pragma unroll
                    for (int b = 0; b < 4; ++b) {
                        float pt = 0.f;
#pragma unroll
                        for (int h3 = 0; h3 < 2; ++h3) {
                            const uint4 u = kr[2 * b + h3];
                            const uint32_t w4[4] = {u.x, u.y, u.z, u.w};
#pragma unroll
                            for (int k = 0; k < 4; ++k) {
                                const int d0 = 32 * b + 16 * h3 + 4 * k;
                                pt += (float) (int8_t) (w4[k] & 0xff) * qs[d0] +
                                      (float) (int8_t) ((w4[k] >> 8) & 0xff) * qs[d0 + 1] +
                                      (float) (int8_t) ((w4[k] >> 16) & 0xff) * qs[d0 + 2] +
                                      (float) (int8_t) (w4[k] >> 24) * qs[d0 + 3];
                            }
                        }
                        dot += pt * __half2float(__ushort_as_half(sv[b]));
                    }
                } else {
                    const size_t kk = (size_t) slot * C + (size_t) (j - j0);
                    const uint4* kr = reinterpret_cast<const uint4*>(pool.kc + kk * (kZhaDim / 2));
                    const uint2 su = *reinterpret_cast<const uint2*>(pool.ks + kk * 4);
                    const uint16_t sv[4] = {(uint16_t) (su.x & 0xffff), (uint16_t) (su.x >> 16),
                                            (uint16_t) (su.y & 0xffff), (uint16_t) (su.y >> 16)};
#pragma unroll
                    for (int b = 0; b < 4; ++b) {
                        const uint4 u = kr[b];
                        const uint32_t w4[4] = {u.x, u.y, u.z, u.w};
                        float pt = 0.f;
#pragma unroll
                        for (int k = 0; k < 4; ++k) {
#pragma unroll
                            for (int n = 0; n < 8; ++n) {
                                const int d = 32 * b + 8 * k + n;
                                pt += (float) ((int) ((w4[k] >> (4 * n)) & 15) - 8) * qs[d];
                            }
                        }
                        dot += pt * __half2float(__ushort_as_half(sv[b]));
                    }
                }
                s = dot;
                const long long dd = own - j;
                if (dd < extent) {
                    const float* tt = table + (size_t) dd * nrel;
                    float bias = 0.f;
                    for (int k2 = 0; k2 < nrel; ++k2) bias += rv[k2] * tt[k2];
                    s += bias;
                }
            }
            s2[h2] = s;
        }
        float cm = fmaxf(s2[0], s2[1]);
        for (int o = 16; o > 0; o >>= 1) cm = fmaxf(cm, __shfl_xor_sync(0xffffffffu, cm, o));
        const float p0 = s2[0] == -INFINITY ? 0.f : expf(s2[0] - cm);
        const float p1 = s2[1] == -INFINITY ? 0.f : expf(s2[1] - cm);
        const float cz = warp_sum(p0 + p1);
        const float nm = fmaxf(m, cm), f = m == -INFINITY ? 0.f : expf(m - nm), e = expf(cm - nm);
        l = l * f + cz * e;
#pragma unroll
        for (int i = 0; i < 4; ++i) acc[i] *= f;
        const float pe0 = p0 * e, pe1 = p1 * e;
        m = nm;
        const int nk = (int) (j1 - j0);
        for (int k0 = 0; k0 < nk; ++k0) {
            const float wv = __shfl_sync(0xffffffffu, k0 < 32 ? pe0 : pe1, k0 & 31);
            float v[4];
            if (from_ring) {
                const size_t at = (size_t) ((j0 + k0) % n_ring) * ring.row + (size_t) g * kZhaDim + 4 * lane;
                const uint32_t u = *reinterpret_cast<const uint32_t*>(ring.vc + at);
                const float vsc = __half2float(__ushort_as_half(ring.vs[at / 32]));
                v[0] = (float) (int8_t) (u & 0xff) * vsc;
                v[1] = (float) (int8_t) ((u >> 8) & 0xff) * vsc;
                v[2] = (float) (int8_t) ((u >> 16) & 0xff) * vsc;
                v[3] = (float) (int8_t) (u >> 24) * vsc;
            } else {
                const size_t at = ((size_t) slot * C + k0) * kZhaDim + 4 * lane;
                const uint16_t u = *reinterpret_cast<const uint16_t*>(pool.vc + at / 2);
                const float vsc = __half2float(__ushort_as_half(pool.vs[at / 32]));
                v[0] = (float) ((int) (u & 15) - 8) * vsc;
                v[1] = (float) ((int) ((u >> 4) & 15) - 8) * vsc;
                v[2] = (float) ((int) ((u >> 8) & 15) - 8) * vsc;
                v[3] = (float) ((int) ((u >> 12) & 15) - 8) * vsc;
            }
#pragma unroll
            for (int i = 0; i < 4; ++i) acc[i] += wv * v[i];
        }
    }
    if (lane == 0) wm[w] = m, wl[w] = l;
#pragma unroll
    for (int i = 0; i < 4; ++i) wo[w][4 * lane + i] = acc[i];
    __syncthreads();
    if (w != 0) return;
    float M = -INFINITY;
    for (int k = 0; k < 4; ++k) M = fmaxf(M, wm[k]);
    float Z = 0.f, o[4] = {0.f, 0.f, 0.f, 0.f};
    for (int k = 0; k < 4; ++k) {
        if (wm[k] == -INFINITY) continue;
        const float f = expf(wm[k] - M);
        Z += wl[k] * f;
#pragma unroll
        for (int i = 0; i < 4; ++i) o[i] += wo[k][4 * lane + i] * f;
    }
    float* pp = part + (((size_t) t * n_head + head) * seg_total + seg) * (kZhaDim + 2);
#pragma unroll
    for (int i = 0; i < 4; ++i) pp[4 * lane + i] = o[i];
    if (lane == 0) pp[kZhaDim] = M, pp[kZhaDim + 1] = Z;
}

__global__ void zha_cache_evict_from_kernel(int* __restrict__ owner, int* __restrict__ stamp, int* __restrict__ pmap,
                                            int kv_heads, int P, int max_chunks, int from_chunk) {
    const int g = blockIdx.y;
    const int s = blockIdx.x * blockDim.x + threadIdx.x;
    if (g >= kv_heads || s >= P) return;
    int* own = owner + (size_t) g * P;
    const int c = own[s];
    if (c >= from_chunk) {
        own[s] = -1;
        stamp[(size_t) g * P + s] = -1;
        if (c < max_chunks) pmap[(size_t) g * max_chunks + c] = -1;
    }
}
"""

CU_HUNKS = [
    (
        "}  // namespace\n\n"
        "// STRATA_ZHA_DEBUG=1:",
        MULTI_KERNELS + "\n}  // namespace\n\n"
        "bool zha_multi_on() {\n"
        "    static int v = -1;\n"
        "    if (v < 0) {\n"
        "        const char* e = std::getenv(\"STRATA_ZHA_MULTI\");\n"
        "        v = (e && e[0] == '0' && e[1] == '\\0') ? 0 : 1;\n"
        "    }\n"
        "    return v != 0;\n"
        "}\n\n"
        "// STRATA_ZHA_DEBUG=1:",
    ),
    (
        "void zha_cache_clear(ZhaCache& cache, int kv_heads, int max_chunks, void* stream) {\n"
        "    if (cache.P <= 0) return;\n"
        "    const size_t np = (size_t) kv_heads * cache.P, nm = (size_t) kv_heads * max_chunks;\n"
        "    zha_fill_int_kernel<<<grid(np, 256), 256, 0, cs(stream)>>>(cache.owner, np, -1);\n"
        "    zha_fill_int_kernel<<<grid(np, 256), 256, 0, cs(stream)>>>(cache.stamp, np, -1);\n"
        "    zha_fill_int_kernel<<<grid(nm, 256), 256, 0, cs(stream)>>>(cache.pmap, nm, -1);\n"
        "    zha_fill_int_kernel<<<grid((size_t) kv_heads * (cache.P + 2), 256), 256, 0, cs(stream)>>>(\n"
        "        cache.aux, (size_t) kv_heads * (cache.P + 2), 0);\n"
        "}",
        "void zha_cache_clear(ZhaCache& cache, int kv_heads, int max_chunks, void* stream) {\n"
        "    if (cache.P <= 0) return;\n"
        "    const size_t np = (size_t) kv_heads * cache.P, nm = (size_t) kv_heads * max_chunks;\n"
        "    zha_fill_int_kernel<<<grid(np, 256), 256, 0, cs(stream)>>>(cache.owner, np, -1);\n"
        "    zha_fill_int_kernel<<<grid(np, 256), 256, 0, cs(stream)>>>(cache.stamp, np, -1);\n"
        "    zha_fill_int_kernel<<<grid(nm, 256), 256, 0, cs(stream)>>>(cache.pmap, nm, -1);\n"
        "    zha_fill_int_kernel<<<grid((size_t) kv_heads * (cache.P + 2), 256), 256, 0, cs(stream)>>>(\n"
        "        cache.aux, (size_t) kv_heads * (cache.P + 2), 0);\n"
        "}\n\n"
        "void zha_cache_evict_from(ZhaCache& cache, int kv_heads, int max_chunks, int from_chunk, void* stream) {\n"
        "    if (cache.P <= 0 || from_chunk >= max_chunks) return;\n"
        "    if (from_chunk <= 0) { zha_cache_clear(cache, kv_heads, max_chunks, stream); return; }\n"
        "    zha_cache_evict_from_kernel<<<dim3(grid(cache.P, 256), kv_heads), 256, 0, cs(stream)>>>(\n"
        "        cache.owner, cache.stamp, cache.pmap, kv_heads, cache.P, max_chunks, from_chunk);\n"
        "}",
    ),
    (
        "    // a token at a time with the cache: its chunks from the VRAM it keeps, only the misses over the bus (a KV group's\n"
        "    // heads choose together: one selection a group)\n"
        "    const bool cached = cache && cache->P > 0 && rows == 1 && 1 + std::min(z.max_sel, max_chunks) <= cache->P;",
        "    // 1..8 decode/verify rows with the cache: chunks from VRAM, only misses over PCIe (joint group selection)\n"
        "    const bool can_dec = per > 1 && per <= 3 && (size_t) max_chunks * sizeof(float) <= kSmem;\n"
        "    const bool multi_dec = rows > 1 && rows <= 8 && zha_multi_on() && can_dec;\n"
        "    const bool cached = cache && cache->P > 0 && 1 + std::min(z.max_sel, max_chunks) <= cache->P &&\n"
        "                        (rows == 1 || multi_dec);",
    ),
    (
        "    // an answer's token through the cache with its own kernels (groups of 2 or 3 heads, selections that fit kSmem)\n"
        "    const bool dec = cached && per > 1 && per <= 3 && (size_t) max_chunks * sizeof(float) <= kSmem;\n"
        "    const bool zt = zha_time_on() && dec && (++zt_calls % zt_period == 0);\n"
        "    if (zdbg_on() && rows <= 4)\n"
        "        std::fprintf(stderr, \"ZHA-PATH rows=%d pos=%lld cached=%d dec=%d per=%d mc=%d P=%d built=%d heads=%d keep=%d cap=%d\\n\",\n"
        "                     rows, pos, (int) cached, (int) dec, per, max_chunks, cache ? cache->P : 0, built, wk.heads, (int) keep, cap);\n"
        "    if (dec && built > 0) {\n"
        "        if (zt) cudaEventRecord(zt_ev[0], cs(stream));\n"
        "        zha_score_dec_kernel<<<dim3(grid(nch, 32), kv_heads), 128, 0, cs(stream)>>>(\n"
        "            q, (const int8_t*) khat, q8n, bhat, nch, max_chunks, n_head, per, wk.score, wk.rstar, hs);\n"
        "        ZCK(\"score_dec\");\n"
        "        if (zt) cudaEventRecord(zt_ev[1], cs(stream));",
        "    // an answer's token (or 2..8 speculative verify rows) through the cache with its own kernels\n"
        "    const bool dec = cached && can_dec;\n"
        "    const bool zt = zha_time_on() && dec && (++zt_calls % zt_period == 0);\n"
        "    if (zdbg_on() && rows <= 8)\n"
        "        std::fprintf(stderr, \"ZHA-PATH rows=%d pos=%lld cached=%d dec=%d per=%d mc=%d P=%d built=%d heads=%d keep=%d cap=%d\\n\",\n"
        "                     rows, pos, (int) cached, (int) dec, per, max_chunks, cache ? cache->P : 0, built, wk.heads, (int) keep, cap);\n"
        "    if (dec && built > 0) {\n"
        "        if (zt) cudaEventRecord(zt_ev[0], cs(stream));\n"
        "        if (rows == 1) {\n"
        "            zha_score_dec_kernel<<<dim3(grid(nch, 32), kv_heads), 128, 0, cs(stream)>>>(\n"
        "                q, (const int8_t*) khat, q8n, bhat, nch, max_chunks, n_head, per, wk.score, wk.rstar, hs);\n"
        "        } else {\n"
        "            zha_score_dec_multi_kernel<<<dim3(grid(nch, 32), kv_heads), 128, 0, cs(stream)>>>(\n"
        "                q, (const int8_t*) khat, q8n, bhat, nch, max_chunks, n_head, per, rows, wk.score, wk.rstar, hs);\n"
        "        }\n"
        "        ZCK(\"score_dec\");\n"
        "        if (zt) cudaEventRecord(zt_ev[1], cs(stream));",
    ),
    (
        "        if (dec) {\n"
        "            static bool attr = false;\n"
        "            if (!attr) {\n"
        "                cudaFuncSetAttribute(zha_pick_select_dec_kernel, cudaFuncAttributeMaxDynamicSharedMemorySize, kSmem);\n"
        "                attr = true;\n"
        "            }\n"
        "            // a chunk the cache holds gets 1 added to its pick: an answer's tokens keep reading what VRAM has\n"
        "            if (zt) cudaEventRecord(zt_ev[2], cs(stream));\n"
        "            zha_pick_select_dec_kernel<<<kv_heads, 1024, (size_t) max_chunks * sizeof(float), cs(stream)>>>(\n"
        "                wk.score, per, hs, max_chunks, pos, z.C, z.recent, z.budget, z.min_chunks, z.max_sel, wk.sel,\n"
        "                cache->pmap, 1.f);\n"
        "        ZCK(\"pick_dec\");\n"
        "            sels = 1;",
        "        if (dec) {\n"
        "            static bool attr = false;\n"
        "            if (!attr) {\n"
        "                cudaFuncSetAttribute(zha_pick_select_dec_kernel, cudaFuncAttributeMaxDynamicSharedMemorySize, kSmem);\n"
        "                cudaFuncSetAttribute(zha_pick_select_dec_multi_kernel, cudaFuncAttributeMaxDynamicSharedMemorySize, kSmem);\n"
        "                attr = true;\n"
        "            }\n"
        "            // a chunk the cache holds gets 1 added to its pick: an answer's tokens keep reading what VRAM has\n"
        "            if (zt) cudaEventRecord(zt_ev[2], cs(stream));\n"
        "            if (rows == 1) {\n"
        "                zha_pick_select_dec_kernel<<<kv_heads, 1024, (size_t) max_chunks * sizeof(float), cs(stream)>>>(\n"
        "                    wk.score, per, hs, max_chunks, pos, z.C, z.recent, z.budget, z.min_chunks, z.max_sel, wk.sel,\n"
        "                    cache->pmap, 1.f);\n"
        "            } else {\n"
        "                zha_pick_select_dec_multi_kernel<<<kv_heads, 1024, (size_t) max_chunks * sizeof(float), cs(stream)>>>(\n"
        "                    wk.score, per, hs, max_chunks, pos, rows, z.C, z.recent, z.budget, z.min_chunks, z.max_sel,\n"
        "                    wk.sel, cache->pmap, 1.f);\n"
        "            }\n"
        "        ZCK(\"pick_dec\");\n"
        "            sels = 1;",
    ),
    (
        "        zha_union_kernel<<<dim3(grid(words, 64), kv_heads), 64, 0, cs(stream)>>>(wk.sel, sels, hs, rows, max_chunks,\n"
        "                                                                                 built, wk.cmap, wk.count, 0, wk.glist);",
        "        zha_union_kernel<<<dim3(grid(words, 64), kv_heads), 64, 0, cs(stream)>>>(\n"
        "            wk.sel, sels, hs, (dec && rows > 1) ? 1 : rows, max_chunks, built, wk.cmap, wk.count, 0, wk.glist);",
    ),
    (
        "        if (zt) cudaEventRecord(zt_ev[4], cs(stream));\n"
        "        zha_tail_dec_kernel<<<dim3(n_head, kSegTail), 128, 0, cs(stream)>>>(\n"
        "            wk.score, wk.rstar, wk.sel, (const __half*) vhat, q8n, max_chunks, pos, n_head, kv_heads, z.R, z.C,\n"
        "            z.recent, hs, sels, wk.S, kSegExact, segs_all);\n"
        "        ZCK(\"tail_dec\");\n"
        "        if (zt) cudaEventRecord(zt_ev[5], cs(stream));\n"
        "        if (zt) cudaEventRecord(zt_ev[6], cs(stream));\n"
        "        cudaStreamWaitEvent(cs(stream), filled, 0);\n"
        "        if (zt) cudaEventRecord(zt_ev[7], cs(stream));\n"
        "        if (zt) cudaEventRecord(zt_ev[8], cs(stream));\n"
        "        if (per == 3 && nrel <= 16) {   // a group's three heads in one launch\n"
        "            zha_exact_dec_group_kernel<<<dim3(kv_heads, kSegExact), 128, 0, cs(stream)>>>(\n"
        "                q, cache->pool, wk.cmap, wk.glist, ring, n_ring, max_chunks, pos, n_head, z.C, z.recent, r, table,\n"
        "                extent, nrel, wk.S, segs_all, cache->P);\n"
        "            ZCK(\"exact_dec_g\");\n"
        "        } else {\n"
        "            zha_exact_dec_kernel<<<dim3(n_head, kSegExact), 128, 0, cs(stream)>>>(\n"
        "                q, cache->pool, wk.cmap, wk.glist, ring, n_ring, max_chunks, pos, n_head, kv_heads, z.C, z.recent, r,\n"
        "                table, extent, nrel, wk.S, segs_all, cache->P);\n"
        "            ZCK(\"exact_dec\");\n"
        "        }",
        "        if (zt) cudaEventRecord(zt_ev[4], cs(stream));\n"
        "        if (rows == 1) {\n"
        "            zha_tail_dec_kernel<<<dim3(n_head, kSegTail), 128, 0, cs(stream)>>>(\n"
        "                wk.score, wk.rstar, wk.sel, (const __half*) vhat, q8n, max_chunks, pos, n_head, kv_heads, z.R, z.C,\n"
        "                z.recent, hs, sels, wk.S, kSegExact, segs_all);\n"
        "        } else {\n"
        "            zha_tail_dec_multi_kernel<<<dim3(rows, kSegTail, n_head), 128, 0, cs(stream)>>>(\n"
        "                wk.score, wk.rstar, wk.sel, (const __half*) vhat, q8n, max_chunks, pos, n_head, kv_heads, z.R, z.C,\n"
        "                z.recent, hs, wk.S, kSegExact, segs_all);\n"
        "        }\n"
        "        ZCK(\"tail_dec\");\n"
        "        if (zt) cudaEventRecord(zt_ev[5], cs(stream));\n"
        "        if (zt) cudaEventRecord(zt_ev[6], cs(stream));\n"
        "        cudaStreamWaitEvent(cs(stream), filled, 0);\n"
        "        if (zt) cudaEventRecord(zt_ev[7], cs(stream));\n"
        "        if (zt) cudaEventRecord(zt_ev[8], cs(stream));\n"
        "        if (per == 3 && nrel <= 16) {   // a group's three heads in one launch\n"
        "            if (rows == 1) {\n"
        "                zha_exact_dec_group_kernel<<<dim3(kv_heads, kSegExact), 128, 0, cs(stream)>>>(\n"
        "                    q, cache->pool, wk.cmap, wk.glist, ring, n_ring, max_chunks, pos, n_head, z.C, z.recent, r, table,\n"
        "                    extent, nrel, wk.S, segs_all, cache->P);\n"
        "            } else {\n"
        "                zha_exact_dec_group_multi_kernel<<<dim3(rows, kSegExact, kv_heads), 128, 0, cs(stream)>>>(\n"
        "                    q, cache->pool, wk.cmap, wk.glist, ring, n_ring, max_chunks, pos, n_head, z.C, z.recent, r, table,\n"
        "                    extent, nrel, wk.S, segs_all, cache->P);\n"
        "            }\n"
        "            ZCK(\"exact_dec_g\");\n"
        "        } else {\n"
        "            if (rows == 1) {\n"
        "                zha_exact_dec_kernel<<<dim3(n_head, kSegExact), 128, 0, cs(stream)>>>(\n"
        "                    q, cache->pool, wk.cmap, wk.glist, ring, n_ring, max_chunks, pos, n_head, kv_heads, z.C, z.recent, r,\n"
        "                    table, extent, nrel, wk.S, segs_all, cache->P);\n"
        "            } else {\n"
        "                zha_exact_dec_multi_kernel<<<dim3(rows, kSegExact, n_head), 128, 0, cs(stream)>>>(\n"
        "                    q, cache->pool, wk.cmap, wk.glist, ring, n_ring, max_chunks, pos, n_head, kv_heads, z.C, z.recent, r,\n"
        "                    table, extent, nrel, wk.S, segs_all, cache->P);\n"
        "            }\n"
        "            ZCK(\"exact_dec\");\n"
        "        }",
    ),
]


def main() -> None:
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(r"D:\PolyStrata-v3")
    poly = root / "engine" / "src" / "poly"
    patch_one(poly / "inkling2_zha.hpp", HPP_HUNKS)
    patch_one(poly / "inkling2.cpp", CPP_HUNKS)
    patch_one(poly / "inkling2_zha.cu", CU_HUNKS)


if __name__ == "__main__":
    main()

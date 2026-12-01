#!/usr/bin/env python3
"""patch3_zha_time.py - sampled CUDA-event timing of the ZHA decode stages (STRATA_ZHA_TIME=<N>).

The plan's step 4 / row 2: to choose between a coalesced Q4 summary read, a packed pinned-memory DMA fill and a
larger pool, the 500K decode's ZHA time must be attributed to score, pick/plan, tail, the fill wait the tail does
not cover, exact and join.  This samples every Nth cached decode token, times those stages with CUDA events, and
prints the running averages.  One sync a sample.  Off by default; run with --no-graphs (a sync is illegal inside
a graph capture, and the drain guards against capture anyway).

Usage: patch3_zha_time.py <path-to-inkling2_zha.cu> [--check]
"""
import pathlib, sys

EDITS = []

# 1. the timing state + the switch, just before zha_attend
EDITS.append((
"""void zha_attend(void* blas, const Zha& z, const float* q, const ZhaKv& leaves, const ZhaKv& ring, long long n_ring,
""",
"""// STRATA_ZHA_TIME=<N>: sample every Nth cached decode token and time its ZHA stages with CUDA events.  The pairs
// are score, pick/plan, tail, the fill wait the tail does not cover, exact, join.  One sync a sample; the running
// averages print every 32 samples.  Off by default.
static cudaEvent_t zt_ev[12] = {};
static double zt_sum[6] = {};
static long long zt_n = 0, zt_calls = 0, zt_period = 0, zt_printed = 0;
static bool zt_on = false, zt_ready = false;
static bool zha_time_on() {
    if (!zt_ready) {
        zt_ready = true;
        const char* e = std::getenv("STRATA_ZHA_TIME");
        zt_period = e ? std::atoll(e) : 0;
        zt_on = zt_period > 0;
        if (zt_on)
            for (auto& v : zt_ev) cudaEventCreate(&v);
    }
    return zt_on;
}

void zha_attend(void* blas, const Zha& z, const float* q, const ZhaKv& leaves, const ZhaKv& ring, long long n_ring,
"""))

# 2. the per-call sample flag, right after `dec` is settled
EDITS.append((
"""    const bool dec = cached && per > 1 && per <= 3 && (size_t) max_chunks * sizeof(float) <= kSmem;
""",
"""    const bool dec = cached && per > 1 && per <= 3 && (size_t) max_chunks * sizeof(float) <= kSmem;
    const bool zt = zha_time_on() && dec && (++zt_calls % zt_period == 0);
"""))

# 3. score: before and after
EDITS.append((
"""    if (dec && built > 0) {
        zha_score_dec_kernel<<<dim3(grid(nch, 32), kv_heads), 128, 0, cs(stream)>>>(
            q, (const int8_t*) khat, q8n, bhat, nch, max_chunks, n_head, per, wk.score, wk.rstar, hs);
        ZCK("score_dec");
""",
"""    if (dec && built > 0) {
        if (zt) cudaEventRecord(zt_ev[0], cs(stream));
        zha_score_dec_kernel<<<dim3(grid(nch, 32), kv_heads), 128, 0, cs(stream)>>>(
            q, (const int8_t*) khat, q8n, bhat, nch, max_chunks, n_head, per, wk.score, wk.rstar, hs);
        ZCK("score_dec");
        if (zt) cudaEventRecord(zt_ev[1], cs(stream));
"""))

# 4. pick/plan: before the pick kernel
EDITS.append((
"""            // a chunk the cache holds gets 1 added to its pick: an answer's tokens keep reading what VRAM has
            zha_pick_select_dec_kernel<<<kv_heads, 1024, (size_t) max_chunks * sizeof(float), cs(stream)>>>(
""",
"""            // a chunk the cache holds gets 1 added to its pick: an answer's tokens keep reading what VRAM has
            if (zt) cudaEventRecord(zt_ev[2], cs(stream));
            zha_pick_select_dec_kernel<<<kv_heads, 1024, (size_t) max_chunks * sizeof(float), cs(stream)>>>(
"""))

# 5. pick/plan: after the assign block, before the fill lambda
EDITS.append((
"""        const auto fill = [&](cudaStream_t s) {
            zha_fill_q4_kernel<<<dim3(kFillBlocks, kv_heads), 256, 0, s>>>(leaves, wk.cmap, cache->aux, cache->P,
                                                                           cache->pool, max_chunks);
        ZCK("fill");
        };
""",
"""        if (zt) cudaEventRecord(zt_ev[3], cs(stream));
        const auto fill = [&](cudaStream_t s) {
            zha_fill_q4_kernel<<<dim3(kFillBlocks, kv_heads), 256, 0, s>>>(leaves, wk.cmap, cache->aux, cache->P,
                                                                           cache->pool, max_chunks);
        ZCK("fill");
        };
"""))

# 6. tail before/after, the fill wait before/after, exact after, join before/after, and the drain
EDITS.append((
"""        constexpr int segs_all = kSegExact + kSegTail;
        zha_tail_dec_kernel<<<dim3(n_head, kSegTail), 128, 0, cs(stream)>>>(
            wk.score, wk.rstar, wk.sel, (const __half*) vhat, q8n, max_chunks, pos, n_head, kv_heads, z.R, z.C,
            z.recent, hs, sels, wk.S, kSegExact, segs_all);
        ZCK("tail_dec");
        cudaStreamWaitEvent(cs(stream), filled, 0);
""",
"""        constexpr int segs_all = kSegExact + kSegTail;
        if (zt) cudaEventRecord(zt_ev[4], cs(stream));
        zha_tail_dec_kernel<<<dim3(n_head, kSegTail), 128, 0, cs(stream)>>>(
            wk.score, wk.rstar, wk.sel, (const __half*) vhat, q8n, max_chunks, pos, n_head, kv_heads, z.R, z.C,
            z.recent, hs, sels, wk.S, kSegExact, segs_all);
        ZCK("tail_dec");
        if (zt) cudaEventRecord(zt_ev[5], cs(stream));
        if (zt) cudaEventRecord(zt_ev[6], cs(stream));
        cudaStreamWaitEvent(cs(stream), filled, 0);
        if (zt) cudaEventRecord(zt_ev[7], cs(stream));
"""))

EDITS.append((
"""            ZCK("exact_dec");
        }
        zha_join_kernel<<<dim3(rows, n_head), 32, 0, cs(stream)>>>(wk.S, segs_all, n_head, 0, sinks, out);
        ZCK("join_dec");
        return;
""",
"""            ZCK("exact_dec");
        }
        if (zt) cudaEventRecord(zt_ev[9], cs(stream));
        if (zt) cudaEventRecord(zt_ev[10], cs(stream));
        zha_join_kernel<<<dim3(rows, n_head), 32, 0, cs(stream)>>>(wk.S, segs_all, n_head, 0, sinks, out);
        ZCK("join_dec");
        if (zt) cudaEventRecord(zt_ev[11], cs(stream));
        if (zt) {
            cudaStreamCaptureStatus zcap = cudaStreamCaptureStatusNone;
            cudaStreamIsCapturing(cs(stream), &zcap);
            if (zcap == cudaStreamCaptureStatusNone) {
                cudaEventSynchronize(zt_ev[11]);
                const auto el = [&](int a, int b) {
                    float ms = 0.f;
                    cudaEventElapsedTime(&ms, zt_ev[a], zt_ev[b]);
                    return (double) ms;
                };
                zt_sum[0] += el(0, 1);    // score
                zt_sum[1] += el(2, 3);    // pick/plan
                zt_sum[2] += el(4, 5);    // tail
                zt_sum[3] += el(6, 7);    // the fill wait the tail did not cover
                zt_sum[4] += el(8, 9);    // exact
                zt_sum[5] += el(10, 11);  // join
                ++zt_n;
                if (++zt_printed % 32 == 0)
                    std::fprintf(stderr,
                                 "ZHA-TIME n=%lld score=%.3f pick=%.3f tail=%.3f fill_wait=%.3f exact=%.3f join=%.3f ms/token\\n",
                                 zt_n, zt_sum[0] / zt_n, zt_sum[1] / zt_n, zt_sum[2] / zt_n, zt_sum[3] / zt_n,
                                 zt_sum[4] / zt_n, zt_sum[5] / zt_n);
            }
        }
        return;
"""))

# exact start event (ev[8]) right after the wait, before the exact kernels
EDITS.append((
"""        if (zt) cudaEventRecord(zt_ev[7], cs(stream));
        if (per == 3 && nrel <= 16) {   // a group's three heads in one launch
""",
"""        if (zt) cudaEventRecord(zt_ev[7], cs(stream));
        if (zt) cudaEventRecord(zt_ev[8], cs(stream));
        if (per == 3 && nrel <= 16) {   // a group's three heads in one launch
"""))


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    check = '--check' in sys.argv
    if not args:
        print('usage: patch3_zha_time.py <inkling2_zha.cu> [--check]', file=sys.stderr)
        return 2
    p = pathlib.Path(args[0])
    raw = p.read_bytes()
    crlf = b'\r\n' in raw
    text = raw.decode('utf-8').replace('\r\n', '\n')
    if 'zha_time_on' in text:
        print('already patched:', p.name)
        return 0
    for i, (old, new) in enumerate(EDITS, 1):
        n = text.count(old)
        if n != 1:
            print(f'edit {i}: expected 1 occurrence, found {n}', file=sys.stderr)
            return 1
        text = text.replace(old, new)
    if check:
        print('would patch cleanly:', p.name)
        return 0
    out = text.replace('\n', '\r\n') if crlf else text
    p.write_bytes(out.encode('utf-8'))
    print(f'patched {p.name} (crlf={crlf})')
    return 0


if __name__ == '__main__':
    sys.exit(main())

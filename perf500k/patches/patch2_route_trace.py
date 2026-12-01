#!/usr/bin/env python3
"""patch2_route_trace.py - the one-row path's route trace (STRATA_ROUTE_TRACE=<file>).

The plan's step 4 / implementation-order row 1: to rank the resident experts by DECODE-ONLY routes (and by the
CPU time they cost) instead of by prompt-time use counts, the decode's eight picks a layer must be visible with
where each expert ran and whether it counted.  bell_job() only sees the CPU side; this sees all eight.

Off by default.  When on: the picks are copied out of the card with a stream-ordered async copy into pinned
memory (no device-to-host sync per layer), the resident set is captured as it was when the layer routed, and a
ring of 32 tokens is drained at a token boundary with one sync for the lot.

Usage: patch2_route_trace.py <dir-with-engine.hpp,engine.cpp,inkling2.hpp,inkling2.cpp> [--check]
"""
import pathlib
import sys

EDITS = {}

EDITS['engine.hpp'] = [
(
"""#include <cstddef>
#include <cstdint>
""",
"""#include <cstddef>
#include <cstdint>
#include <cstdio>
"""),
(
"""    virtual void begin_pass() {}
""",
"""    virtual void begin_pass() {}
    /// The pass and visit of a layer, for the route trace: the architectures that loop a core say which.
    virtual void trace_pass_visit(int il, int* pass, int* visit) const { *pass = 0; *visit = il; }
"""),
(
"""    std::vector<void*> h_slots_;                  ///< what d_slots_ holds
""",
"""    std::vector<void*> h_slots_;                  ///< what d_slots_ holds
    // The route trace (STRATA_ROUTE_TRACE=<file>): the one-row path's picks, where each expert ran and whether it
    // counted.  Off by default: the hot path tests one flag.  The picks leave the card by an async copy, and the
    // ring is drained at a token boundary, so no layer waits on a device-to-host sync of its own.
    bool trace_checked_ = false;
    bool trace_routes_ = false;
    int32_t* h_trace_ids_ = nullptr;              ///< pinned: [token][layer][rank]
    std::vector<uint64_t> trace_res_;             ///< [token][layer][2]: the experts resident when it routed
    std::vector<int64_t> trace_pos_;              ///< the position each ring slot holds
    std::vector<int> trace_pass_, trace_visit_, trace_skip_;   ///< [token][layer]
    std::vector<uint8_t> trace_wrote_;            ///< [token][layer]: this layer routed
    int trace_n_ = 0;                             ///< the tokens in the ring since the last drain
    int64_t trace_last_ = -1;                     ///< the position the last call routed
    FILE* trace_file_ = nullptr;
    void trace_route(int il);
    void trace_drain();
"""),
]

EDITS['engine.cpp'] = [
(
"""// moe()'s launches for a few tokens whose experts are all in VRAM, with the card's picks for the host's: routed on
// the card, an expert's slot read from d_slots_ by its pick.  False, with nothing launched: this layer is routed
// on the host, or its formats have no kernel for picks on the card.
bool Engine::moe_card(Layer& L, int il, int n) {
""",
"""// The one-row path's picks, out of the card without a sync per layer: an async copy into pinned memory, and the
// resident set as it was when the layer routed.  A ring of 32 tokens is drained at a token boundary, one sync for
// the lot.  STRATA_ROUTE_TRACE=<file> turns it on; nothing is allocated or written when it is off.
void Engine::trace_route(int il) {
#if !defined(STRATA_GPU_METAL)
    constexpr int kTraceTokens = 32;
    if (!trace_checked_) {
        trace_checked_ = true;
        const char* path = nullptr;
#if defined(_WIN32)
        char* env = nullptr;
        size_t n = 0;
        if (_dupenv_s(&env, &n, "STRATA_ROUTE_TRACE") == 0 && env) { path = env; }
#else
        path = std::getenv("STRATA_ROUTE_TRACE");
#endif
        if (path && path[0] && n_layer_ > 0 && n_used_ > 0) {
            const size_t nl = (size_t) n_layer_, nu = (size_t) n_used_;
            h_trace_ids_ = (int32_t*) hmalloc((size_t) kTraceTokens * nl * nu * sizeof(int32_t), "route trace");
            trace_res_.assign((size_t) kTraceTokens * nl * 2, 0);
            trace_pos_.assign((size_t) kTraceTokens, -1);
            trace_pass_.assign((size_t) kTraceTokens * nl, 0);
            trace_visit_.assign((size_t) kTraceTokens * nl, 0);
            trace_skip_.assign((size_t) kTraceTokens * nl, 0);
            trace_wrote_.assign((size_t) kTraceTokens * nl, 0);
            trace_file_ = std::fopen(path, "w");
            if (trace_file_) {
                std::fprintf(trace_file_, "pos,layer,pass,visit,rank,expert,device,contributes,skip_budget\\n");
                trace_routes_ = true;
            }
        }
#if defined(_WIN32)
        if (env) std::free(env);
#endif
    }
    if (!trace_routes_) return;
    if (pos_ != trace_last_) {                  // a new token: the ring advances, and a full ring is drained first
        trace_last_ = pos_;
        if (trace_n_ >= kTraceTokens) { trace_drain(); trace_n_ = 0; }
        ++trace_n_;
    }
    const int slot = trace_n_ - 1;
    const size_t at = (size_t) slot * (size_t) n_layer_ + (size_t) il;
    trace_pos_[(size_t) slot] = pos_;
    trace_wrote_[at] = 1;
    int pass = 0, visit = il;
    trace_pass_visit(il, &pass, &visit);
    trace_pass_[at] = pass;
    trace_visit_[at] = visit;
    trace_skip_[at] = opt_.tail_skip > 0 ? opt_.tail_skip : n_used_;
    uint64_t b0 = 0, b1 = 0;
    const size_t base = (size_t) il * (size_t) n_expert_;
    for (int e = 0; e < n_expert_ && e < 128; ++e)
        if (base + (size_t) e < h_slots_.size() && h_slots_[base + (size_t) e]) {
            if (e < 64) b0 |= 1ull << e;
            else b1 |= 1ull << (e - 64);
        }
    trace_res_[at * 2] = b0;
    trace_res_[at * 2 + 1] = b1;
    ck(cudaMemcpyAsync(h_trace_ids_ + at * (size_t) n_used_, d_ids_, (size_t) n_used_ * sizeof(int32_t),
                       cudaMemcpyDeviceToHost, cs(st_)), "route trace");
#else
    (void) il;
#endif
}

// The ring, written out: one sync for all of it, then the picks with the placement and the tail-skip budget they
// routed under.  The file is flushed here so a run that ends early still leaves what it traced.
void Engine::trace_drain() {
#if !defined(STRATA_GPU_METAL)
    if (!trace_file_ || trace_n_ <= 0) return;
    ck(cudaStreamSynchronize(cs(st_)), "route trace drain");
    for (int s = 0; s < trace_n_; ++s) {
        for (int il = 0; il < n_layer_; ++il) {
            const size_t at = (size_t) s * (size_t) n_layer_ + (size_t) il;
            if (!trace_wrote_[at]) continue;
            const int skip = trace_skip_[at];
            for (int k = 0; k < n_used_; ++k) {
                const int32_t e = h_trace_ids_[at * (size_t) n_used_ + (size_t) k];
                const uint64_t word = e >= 0 && e < 64 ? trace_res_[at * 2] : trace_res_[at * 2 + 1];
                const int bit = e >= 0 && e < 64 ? e : e - 64;
                const bool res = e >= 0 && e < 128 && ((word >> bit) & 1ull) != 0;
                std::fprintf(trace_file_, "%lld,%d,%d,%d,%d,%d,%s,%d,%d\\n",
                             (long long) trace_pos_[(size_t) s], il, trace_pass_[at], trace_visit_[at], k, (int) e,
                             res ? "gpu" : "cpu", k < skip ? 1 : 0, skip);
            }
        }
    }
    std::fflush(trace_file_);
    std::fill(trace_wrote_.begin(), trace_wrote_.end(), (uint8_t) 0);
#endif
}

// moe()'s launches for a few tokens whose experts are all in VRAM, with the card's picks for the host's: routed on
// the card, an expert's slot read from d_slots_ by its pick.  False, with nothing launched: this layer is routed
// on the host, or its formats have no kernel for picks on the card.
bool Engine::moe_card(Layer& L, int il, int n) {
"""),
(
"""        table = d_zslots_ + (size_t) il * n_expert_;
    } else if (!all_cached()) {   // card_far_: the experts it lacks, from the mirror into the staging buffer first
""",
"""        table = d_zslots_ + (size_t) il * n_expert_;
        trace_route(il);   // the one-row path's picks, for the decode-only ranking (STRATA_ROUTE_TRACE)
    } else if (!all_cached()) {   // card_far_: the experts it lacks, from the mirror into the staging buffer first
"""),
(
"""    for (void* p : host_allocs_) cudaFreeHost(p);
""",
"""    trace_drain();
    if (trace_file_) { std::fclose(trace_file_); trace_file_ = nullptr; }
    for (void* p : host_allocs_) cudaFreeHost(p);
"""),
]

EDITS['inkling2.hpp'] = [
(
"""    bool route_card(int il, int n, int32_t* ids, float* w) override;
""",
"""    bool route_card(int il, int n, int32_t* ids, float* w) override;
    void trace_pass_visit(int il, int* pass, int* visit) const override;
"""),
]

EDITS['inkling2.cpp'] = [
(
"""    route_rows(rl_, n_expert_, n_used_, n, 1, 1.f, bias, nullptr, true, w_scale_, ids, w, st_);
    return true;
}
""",
"""    route_rows(rl_, n_expert_, n_used_, n, 1, 1.f, bias, nullptr, true, w_scale_, ids, w, st_);
    return true;
}

// The looped core's pass and visit of a layer, for the route trace.
void Inkling2::trace_pass_visit(int il, int* pass, int* visit) const {
    *pass = pass_of(il);
    *visit = visit_of(il, *pass);
}
"""),
]


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    check = '--check' in sys.argv
    if not args:
        print('usage: patch2_route_trace.py <src-dir> [--check]', file=sys.stderr)
        return 2
    root = pathlib.Path(args[0])
    for name, edits in EDITS.items():
        p = root / name
        raw = p.read_bytes()
        crlf = b'\r\n' in raw
        text = raw.decode('utf-8').replace('\r\n', '\n')
        if 'trace_route' in text or 'trace_pass_visit' in text:
            print('already patched:', name)
            continue
        for i, (old, new) in enumerate(edits, 1):
            n = text.count(old)
            if n != 1:
                print(f'{name} edit {i}: expected 1 occurrence, found {n}', file=sys.stderr)
                return 1
            text = text.replace(old, new)
        if check:
            print('would patch cleanly:', name)
            continue
        out = text.replace('\n', '\r\n') if crlf else text
        p.write_bytes(out.encode('utf-8'))
        print(f'patched {name} (crlf={crlf})')
    return 0


if __name__ == '__main__':
    sys.exit(main())

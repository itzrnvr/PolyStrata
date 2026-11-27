// src/poly/cpu_bench.cpp - times ONE routed expert's single-row product (IQ2_S gate+up, IQ4_NL down) through the
// same cpu_experts() the doorbell calls, and reports GFLOPS.  The weights are synthetic bytes of the real block
// sizes with finite scales: the kernel reads and dequantizes every block, so the timing is the kernel's, not the
// values'.  Shapes: n_embd 2304, n_ff 1152 -> gate 1152x2304, up 1152x2304, down 2304x1152 = 15.9 MFLOP/expert.
#include "cpu_experts.hpp"

#include "strata/quant/types.hpp"

#include <chrono>
#include <cstdio>
#include <cstring>
#include <functional>
#include <random>
#include <vector>

namespace Q = strata::quant;

static void fill_scales(Q::Type t, std::vector<uint8_t>& w, std::mt19937& rng) {
    const Q::TypeInfo* ti = Q::type_info((int) t);
    const size_t nblk = w.size() / ti->bytes;
    for (size_t i = 0; i < nblk; ++i) {
        uint8_t* b = w.data() + i * ti->bytes;
        // a finite fp16 in [2^-7, 2): the block's scale at offset 0 for IQ2_S and IQ4_NL
        const uint16_t h = (uint16_t) (0x3800u | (rng() & 0x3ffu));
        std::memcpy(b, &h, 2);
        for (size_t k = 2; k < ti->bytes; ++k) b[k] = (uint8_t) rng();
    }
}

int main() {
    const int E = 2304, F = 1152;   // n_embd, n_ff
    const Q::Type gu = Q::Type::IQ2_S, dn = Q::Type::IQ4_NL;
    const Q::TypeInfo* tg = Q::type_info((int) gu);
    const Q::TypeInfo* td = Q::type_info((int) dn);
    // gate/up rows are F x E values (E along the row); down rows are E x F
    const size_t gu_bytes = (size_t) (F * E / tg->blck) * tg->bytes;   // one matrix (gate or up)
    const size_t d_bytes = (size_t) (E * F / td->blck) * td->bytes;
    std::mt19937 rng(0x1234u);
    std::vector<uint8_t> gate(gu_bytes), up(gu_bytes), down(d_bytes);
    fill_scales(gu, gate, rng);
    fill_scales(gu, up, rng);
    fill_scales(dn, down, rng);
    std::printf("cpu_bench: gu_bytes/matrix=%zu d_bytes=%zu gu=%s dn=%s\n", gu_bytes, d_bytes, tg->name, td->name);

    std::vector<float> x((size_t) E), out((size_t) E);
    std::normal_distribution<float> nd(0.f, 1.f);
    for (auto& v : x) v = nd(rng);

    strata::poly::Workers workers(11);
    const double flop = 2.0 * 3.0 * (double) F * (double) E;   // gate+up+down, 2 flop/MAC
    auto bench = [&](int n_exp, int iters) {
        std::vector<strata::poly::CpuExpert> ex((size_t) n_exp);
        for (int j = 0; j < n_exp; ++j)
            ex[(size_t) j] = {gate.data(), up.data(), down.data(), 1.f, 0, 1.f, 1.f};
        // warmup
        strata::poly::cpu_experts(workers, ex.data(), n_exp, 1, (int) gu, (int) gu, (int) dn, E, F, x.data(), 0.f,
                                  false, out.data());
        const auto t0 = std::chrono::steady_clock::now();
        for (int i = 0; i < iters; ++i)
            strata::poly::cpu_experts(workers, ex.data(), n_exp, 1, (int) gu, (int) gu, (int) dn, E, F, x.data(), 0.f,
                                      false, out.data());
        const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        const double per = ms / iters;                       // ms per call (n_exp experts)
        const double per_exp = per / n_exp;                  // ms per expert
        const double gflops = (flop * n_exp * iters) / (ms / 1000.0) / 1e9;
        std::printf("cpu_bench: n_exp=%d iters=%d  %.4f ms/call  %.4f ms/expert  %.1f GFLOPS  (%.1f GB/s at %.2f MB/expert)\n",
                    n_exp, iters, per, per_exp, gflops,
                    (3.19 * 1000.0) / per_exp / 1000.0, 3.19);
    };
    bench(1, 200);   // one expert, one row: the single-miss cost
    bench(8, 50);    // a layer's misses together: what the doorbell actually runs
    bench(16, 30);
    return 0;
}
// src/poly/loopcd.cu - LoopCD's one kernel: the hidden-state extrapolation of a looped transformer's last pass
// (arXiv 2610.02185, "hidden" mode).
//
// Inkling 2's core runs n_pass_ times a token from the same prelude output, so the last pass's residual state s and
// the state s_b of an earlier pass differ by what the extra visits add.  LoopCD extrapolates away from the earlier
// pass, once, before the coda reads the state:
//
//     s' = s + w * (s - s_b),   elementwise, w = STRATA_LOOPCD_W (default 0.5)
//
// which is fma(w, s - s_b, s): one launch, one rounding of the product-and-add, no extra memory but the buffer that
// holds s_b.  It is applied to the final pass's state only - the prelude's output and the pass bank every pass
// restarts from are shared by all passes and are not touched (LOOPCD_HOOK.md has the exact hook).
//
// Off is the default and must leave every state bit-identical: with STRATA_LOOPCD unset (or off) nothing calls this,
// and even when it is called loopcd_hidden() returns before launching for w == 0, a null pointer or no floats, so a
// run with the feature off computes exactly what it computed before.  The kernel itself would also be exact for
// w == 0 (fma(0, s - s_b, s) == s for finite s - s_b), but 0 * inf is a NaN: the early return is the guarantee, not
// the arithmetic.
#include "loopcd.hpp"

#include <cuda_runtime.h>

#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <stdexcept>
#include <string>

namespace strata::poly {
namespace {

constexpr int kThreads = 256;   // a block of the extrapolation: elementwise, so any width does

// s[i] += w * (s[i] - b[i]), a grid-stride pass over the whole state (a token's rows, or a prompt batch's).
__global__ void loopcd_hidden_kernel(float* s, const float* b, int n, float w) {
    for (int i = blockIdx.x * blockDim.x + threadIdx.x; i < n; i += gridDim.x * blockDim.x)
        s[i] = fmaf(w, s[i] - b[i], s[i]);
}

// The environment's value against a word, ignoring case: "HIDDEN" and "hidden" are the same setting.
bool same(const char* a, const char* b) {
    if (a == nullptr || b == nullptr) return false;
    for (; *a != '\0' && *b != '\0'; ++a, ++b)
        if (std::tolower((unsigned char) *a) != std::tolower((unsigned char) *b)) return false;
    return *a == *b;
}

// A number's text ends here: at the end, or at blanks only.
bool ends_number(const char* end) {
    if (end == nullptr) return false;
    for (; *end != '\0'; ++end)
        if (!std::isspace((unsigned char) *end)) return false;
    return true;
}

LoopCdOpts::Mode mode_of(const char* v, bool& known) {
    known = true;
    if (v == nullptr || *v == '\0') return LoopCdOpts::Off;
    if (same(v, "off") || same(v, "0")) return LoopCdOpts::Off;
    if (same(v, "hidden") || same(v, "1")) return LoopCdOpts::Hidden;
    if (same(v, "adaptive") || same(v, "2")) return LoopCdOpts::Adaptive;
    known = false;
    return LoopCdOpts::Off;   // a typo must not turn a contrast on
}

}  // namespace

LoopCdOpts loopcd_from_env() {
    LoopCdOpts o;
    const char* m = std::getenv("STRATA_LOOPCD");
    bool known = true;
    o.mode = mode_of(m, known);
    if (m != nullptr && *m != '\0' && !known)
        std::fprintf(stderr, "strata-poly: STRATA_LOOPCD=%s is not off|hidden|adaptive: off\n", m);

    if (const char* v = std::getenv("STRATA_LOOPCD_W"); v != nullptr && *v != '\0') {
        char* end = nullptr;
        const float w = std::strtof(v, &end);
        if (end != v && ends_number(end) && std::isfinite(w) && w >= 0.f && w <= 4.f) {
            o.omega = w;
        } else {
            std::fprintf(stderr, "strata-poly: STRATA_LOOPCD_W=%s is not a finite 0 <= w <= 4: %.3f\n", v,
                         (double) o.omega);
        }
    }

    if (const char* v = std::getenv("STRATA_LOOPCD_PASS"); v != nullptr && *v != '\0') {
        char* end = nullptr;
        const long p = std::strtol(v, &end, 10);
        if (end != v && ends_number(end) && p >= 1 && p <= 8) {   // load_geometry() bounds n_pass_ by 8
            o.ref_pass = (int) p;
        } else {
            std::fprintf(stderr, "strata-poly: STRATA_LOOPCD_PASS=%s is not a pass 1..8: %d\n", v, o.ref_pass);
        }
    }

    o.adaptive = o.mode == LoopCdOpts::Adaptive;
    return o;
}

const char* loopcd_mode_name(LoopCdOpts::Mode mode) {
    return mode == LoopCdOpts::Hidden     ? "hidden"
           : mode == LoopCdOpts::Adaptive ? "adaptive"
                                          : "off";
}

void loopcd_hidden(float* final_state, const float* pass1_state, int n_floats, float w, void* stream) {
    if (final_state == nullptr || pass1_state == nullptr || n_floats <= 0 || w == 0.f || !std::isfinite(w)) return;
    const int blocks = (n_floats + kThreads - 1) / kThreads;
    loopcd_hidden_kernel<<<blocks, kThreads, 0, (cudaStream_t) stream>>>(final_state, pass1_state, n_floats, w);
    if (const cudaError_t e = cudaGetLastError(); e != cudaSuccess)
        throw std::runtime_error(std::string("loopcd_hidden: ") + cudaGetErrorString(e));
}

}  // namespace strata::poly

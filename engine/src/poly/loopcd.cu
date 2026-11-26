// src/poly/loopcd.cu - LoopCD's kernels: the hidden-state extrapolation of a looped transformer's last pass, its
// logits twin, and the adaptive form's per-row weight (arXiv 2610.02185).
//
// Inkling 2's core runs n_pass_ times a token from the same prelude output, so the last pass's residual state s and
// the state s_b of an earlier pass differ by what the extra visits add.  LoopCD extrapolates away from the earlier
// pass:
//
//     s' = s + w * (s - s_b)                       hidden, before the coda reads the state
//     z' = z + w * (z - z_b)                       logits, after the LM head
//     z' = z + w_t * (z - z_b),  w_t = 0.5 * (1 - (p1 - p2))   adaptive, from z's top two probabilities
//
// which is fma(w, s - s_b, s): one launch, one rounding of the product-and-add, no extra memory but the buffer that
// holds s_b (hidden) or z_b (logits; z_b is one extra coda on the saved first-pass state, see LOOPCD.md).
//
// Off is the default and must leave every state bit-identical: with --loopcd off (or STRATA_LOOPCD unset) nothing
// calls this, and even when it is called every entry point here returns before launching for w == 0, a null pointer
// or no floats, so a run with the feature off computes exactly what it computed before.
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
    for (int i = blockIdx.x * blockDim.x + threadIdx.x; i < n; i += gridDim.x * blockDim.x) {
        const float d = s[i] - b[i];
        if (isfinite(d)) s[i] = fmaf(w, d, s[i]);
    }
}

// z[i] += w * (z[i] - z1[i]), one w: the logits form of the same sum.
__global__ void loopcd_blend_kernel(float* z, const float* z1, int n, float w) {
    for (int i = blockIdx.x * blockDim.x + threadIdx.x; i < n; i += gridDim.x * blockDim.x) {
        const float d = z[i] - z1[i];
        if (isfinite(d)) z[i] = fmaf(w, d, z[i]);
    }
}

// The same with a row's own weight: one block a row of n_vocab scores, w_rows[row] its w_t.
__global__ void loopcd_blend_rows_kernel(float* z, const float* z1, int nv, const float* w_rows, int rows) {
    const int row = blockIdx.x;
    if (row >= rows) return;
    const float w = w_rows[row];
    if (w == 0.f || !isfinite(w)) return;
    float* const zr = z + (size_t) row * nv;
    const float* const br = z1 + (size_t) row * nv;
    for (int i = threadIdx.x; i < nv; i += blockDim.x) {
        const float d = zr[i] - br[i];
        if (isfinite(d)) zr[i] = fmaf(w, d, zr[i]);
    }
}

// The adaptive form's w_t for every row: w = w_max * (1 - (p1 - p2)) from the row's two largest softmax
// probabilities.  One block a row: the largest and the second largest by a block reduction, then the sum of
// exp(z - max) for p1 = 1/sum and p2 = exp(z2 - max)/sum.  The row is read twice; nothing is written but w.
__global__ void loopcd_top2_kernel(const float* z, int nv, float w_max, float* w_rows) {
    const int row = blockIdx.x;
    const float* const zr = z + (size_t) row * nv;
    __shared__ float red[kThreads];
    const int lane = threadIdx.x;
    float m1 = -INFINITY, m2 = -INFINITY;
    for (int i = lane; i < nv; i += blockDim.x) {
        const float v = zr[i];
        if (v > m1) {
            m2 = m1;
            m1 = v;
        } else if (v > m2) {
            m2 = v;
        }
    }
    red[lane] = m1;
    __syncthreads();
    for (int step = blockDim.x / 2; step > 0; step /= 2) {
        if (lane < step && red[lane + step] > red[lane]) red[lane] = red[lane + step];
        __syncthreads();
    }
    const float top = red[0];
    // the second largest: the block's largest that is not the top, and the per-thread second
    red[lane] = m1 < top ? m1 : m2;
    __syncthreads();
    for (int step = blockDim.x / 2; step > 0; step /= 2) {
        if (lane < step && red[lane + step] > red[lane]) red[lane] = red[lane + step];
        __syncthreads();
    }
    const float second = red[0];
    float sum = 0.f;
    if (isfinite(top)) {
        for (int i = lane; i < nv; i += blockDim.x) sum += expf(zr[i] - top);
    }
    red[lane] = sum;
    __syncthreads();
    for (int step = blockDim.x / 2; step > 0; step /= 2) {
        if (lane < step) red[lane] += red[lane + step];
        __syncthreads();
    }
    if (lane == 0) {
        if (!(sum > 0.f) || !isfinite(top) || !isfinite(second)) {
            w_rows[row] = 0.f;   // a row with no score to contrast (all masked): leave it as it is
        } else {
            const float p1 = 1.f / red[0];
            const float p2 = expf(second - top) / red[0];
            const float w = w_max * (1.f - (p1 - p2));
            w_rows[row] = w > 0.f ? w : 0.f;
        }
    }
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
    if (same(v, "off") || same(v, "0") || same(v, "none")) return LoopCdOpts::Off;
    if (same(v, "hidden") || same(v, "1")) return LoopCdOpts::Hidden;
    if (same(v, "adaptive") || same(v, "2")) return LoopCdOpts::Adaptive;
    if (same(v, "logits") || same(v, "3")) return LoopCdOpts::Logits;
    known = false;
    return LoopCdOpts::Off;   // a typo must not turn a contrast on
}

// A weight's text: finite, 0 <= w <= 4.
bool weight_of(const char* v, float& w) {
    if (v == nullptr) return false;
    char* end = nullptr;
    const float f = std::strtof(v, &end);
    if (end == v || !ends_number(end) || !std::isfinite(f) || f < 0.f || f > 4.f) return false;
    w = f;
    return true;
}

// A reference pass's text: 1..8 (load_geometry() bounds n_pass_ by 8).
bool pass_of(const char* v, int& p) {
    if (v == nullptr) return false;
    char* end = nullptr;
    const long l = std::strtol(v, &end, 10);
    if (end == v || !ends_number(end) || l < 1 || l > 8) return false;
    p = (int) l;
    return true;
}

}  // namespace

LoopCdOpts loopcd_from_env() {
    LoopCdOpts o;
    const char* m = std::getenv("STRATA_LOOPCD");
    bool known = true;
    o.mode = mode_of(m, known);
    if (m != nullptr && *m != '\0' && !known)
        std::fprintf(stderr, "strata-poly: STRATA_LOOPCD=%s is not %s: off\n", m, loopcd_mode_list());

    if (const char* v = std::getenv("STRATA_LOOPCD_W"); v != nullptr && *v != '\0') {
        if (!weight_of(v, o.omega))
            std::fprintf(stderr, "strata-poly: STRATA_LOOPCD_W=%s is not a finite 0 <= w <= 4: %.3f\n", v,
                         (double) o.omega);
    }

    if (const char* v = std::getenv("STRATA_LOOPCD_PASS"); v != nullptr && *v != '\0') {
        if (!pass_of(v, o.ref_pass))
            std::fprintf(stderr, "strata-poly: STRATA_LOOPCD_PASS=%s is not a pass 1..8: %d\n", v, o.ref_pass);
    }

    o.adaptive = o.mode == LoopCdOpts::Adaptive;
    if (const char* v = std::getenv("STRATA_LOOPCD_DEBUG"); v != nullptr && *v != '\0' && std::atoi(v) != 0) {
        o.debug = true;
        std::fprintf(stderr, "strata-poly: STRATA_LOOPCD_DEBUG: the LoopCD self-checks are on (use --no-graphs)\n");
    }
    return o;
}

bool loopcd_cli(const char* name, const char* value, LoopCdOpts& o) {
    if (name == nullptr || value == nullptr) return false;
    const std::string n(name);
    if (n == "--loopcd") {
        bool known = true;
        const LoopCdOpts::Mode m = mode_of(value, known);
        if (!known) throw std::runtime_error(std::string("--loopcd takes ") + loopcd_mode_list() + ", not " + value);
        o.mode = m;
        o.adaptive = m == LoopCdOpts::Adaptive;
        return true;
    }
    if (n == "--loopcd-w") {
        float w = o.omega;
        if (!weight_of(value, w)) throw std::runtime_error(std::string("--loopcd-w takes a finite 0 <= w <= 4, not ") + value);
        o.omega = w;
        return true;
    }
    if (n == "--loopcd-pass") {
        int p = o.ref_pass;
        if (!pass_of(value, p)) throw std::runtime_error(std::string("--loopcd-pass takes a pass 1..8, not ") + value);
        o.ref_pass = p;
        return true;
    }
    return false;
}

const char* loopcd_mode_name(LoopCdOpts::Mode mode) {
    return mode == LoopCdOpts::Hidden     ? "hidden"
           : mode == LoopCdOpts::Adaptive ? "adaptive"
           : mode == LoopCdOpts::Logits   ? "logits"
                                          : "off";
}

const char* loopcd_mode_list() { return "off|hidden|logits|adaptive"; }

void loopcd_hidden(float* final_state, const float* pass1_state, int n_floats, float w, void* stream) {
    if (final_state == nullptr || pass1_state == nullptr || n_floats <= 0 || w == 0.f || !std::isfinite(w)) return;
    const int blocks = (n_floats + kThreads - 1) / kThreads;
    loopcd_hidden_kernel<<<blocks, kThreads, 0, (cudaStream_t) stream>>>(final_state, pass1_state, n_floats, w);
    if (const cudaError_t e = cudaGetLastError(); e != cudaSuccess)
        throw std::runtime_error(std::string("loopcd_hidden: ") + cudaGetErrorString(e));
}

void loopcd_blend(float* z, const float* z1, int n_floats, float w, void* stream) {
    if (z == nullptr || z1 == nullptr || n_floats <= 0 || w == 0.f || !std::isfinite(w)) return;
    const int blocks = (n_floats + kThreads - 1) / kThreads;
    loopcd_blend_kernel<<<blocks, kThreads, 0, (cudaStream_t) stream>>>(z, z1, n_floats, w);
    if (const cudaError_t e = cudaGetLastError(); e != cudaSuccess)
        throw std::runtime_error(std::string("loopcd_blend: ") + cudaGetErrorString(e));
}

void loopcd_blend_rows(float* z, const float* z1, int n_vocab, const float* w_rows, int rows, void* stream) {
    if (z == nullptr || z1 == nullptr || w_rows == nullptr || n_vocab <= 0 || rows <= 0) return;
    loopcd_blend_rows_kernel<<<rows, kThreads, 0, (cudaStream_t) stream>>>(z, z1, n_vocab, w_rows, rows);
    if (const cudaError_t e = cudaGetLastError(); e != cudaSuccess)
        throw std::runtime_error(std::string("loopcd_blend_rows: ") + cudaGetErrorString(e));
}

void loopcd_top2_w(const float* z, int n_vocab, float w_max, float* w_rows, int rows, void* stream) {
    if (z == nullptr || w_rows == nullptr || n_vocab <= 0 || rows <= 0) return;
    loopcd_top2_kernel<<<rows, kThreads, 0, (cudaStream_t) stream>>>(z, n_vocab, w_max, w_rows);
    if (const cudaError_t e = cudaGetLastError(); e != cudaSuccess)
        throw std::runtime_error(std::string("loopcd_top2_w: ") + cudaGetErrorString(e));
}

}  // namespace strata::poly

// src/poly/loopcd.hpp - LoopCD for Inkling 2's looped core: contrastive decoding of a looped transformer
// (arXiv 2610.02185), in the near-free "hidden" form and the decode-costly "adaptive" form.
//
// The core of 12 layers runs n_pass_ times a token and every pass starts again from the stream the prelude left
// (inkling2.cpp:1632-1639; the pass loop itself is Inkling2::next_layer() at 2310-2319).  So the same token leaves
// the core with a different residual state on every pass.  LoopCD takes the last pass as the answer and an earlier
// pass as the prior, and extrapolates away from the prior:
//
//     s' = s + w * (s - s_b)
//
// with s the final pass's hidden state, s_b the state of pass STRATA_LOOPCD_PASS (1-based, default 1), and w
// STRATA_LOOPCD_W (default 0.5).  Only the final pass's state is moved: the prelude's output and the pass bank that
// every pass restarts from are shared by all passes and stay as they are.
//
// The "adaptive" form contrasts vocabulary distributions instead of hidden states:
//
//     z' = z + w * (z - z_b),   w = 0.5 * (1 - (p1 - p2))
//
// z_b from a reference coda and a second head, p1/p2 the final distribution's top two probabilities.  That costs
// decode (extra visits), so it is not part of this file: see LOOPCD_HOOK.md.
//
// Off - the default, and what an unset STRATA_LOOPCD gives - must leave every state bit-identical: with mode Off
// nothing here is called at all, and loopcd_hidden() returns before it launches.  See loopcd.cu.
#pragma once

namespace strata::poly {

// STRATA_LOOPCD's value: which contrast, if any.  Off is the default so that the default path is unchanged.
struct LoopCdOpts {
    enum Mode { Off = 0, Hidden = 1, Adaptive = 2 };

    Mode mode = Off;      ///< STRATA_LOOPCD: off | hidden | adaptive
    float omega = 0.5f;   ///< STRATA_LOOPCD_W: w of s + w * (s - s_b) (and of z + w * (z - z_b))
    int ref_pass = 1;     ///< STRATA_LOOPCD_PASS: the pass contrasted against, 1-based (pass_ is 0-based)
    bool adaptive = false;  ///< mode == Adaptive; ADAPTIVE derives w per token from the top two probabilities
};

// The options STRATA_LOOPCD, STRATA_LOOPCD_W and STRATA_LOOPCD_PASS name, or the defaults above.  It reads the
// environment on every call: call it once (the constructor of whatever holds it), not once a token.
//
//   STRATA_LOOPCD       off (default) | hidden | adaptive       (also 0 | 1 | 2)
//   STRATA_LOOPCD_W     w, finite, 0 <= w <= 4                  (default 0.5; 0 makes Hidden a no-op)
//   STRATA_LOOPCD_PASS  the reference pass, 1 <= pass <= 8      (default 1)
//
// An unparsable value keeps the default and says so on stderr, and an unparsable STRATA_LOOPCD is Off: a typo must
// not turn a contrast on.
LoopCdOpts loopcd_from_env();

// s[i] += w * (s[i] - b[i]) for n_floats floats, on `stream` (a cudaStream_t as void*, as the engine holds it).
// The kernel loopcd.cu declares; a no-op for a null pointer, n_floats <= 0, or a w that is 0 or not finite, so that
// an Off or w == 0 call leaves the state bit-identical.
void loopcd_hidden(float* final_state, const float* pass1_state, int n_floats, float w, void* stream);

// "off" | "hidden" | "adaptive", for a start-up line that says what the run does.
const char* loopcd_mode_name(LoopCdOpts::Mode mode);

}  // namespace strata::poly

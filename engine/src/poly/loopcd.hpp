// src/poly/loopcd.hpp - LoopCD for Inkling 2's looped core: contrastive decoding of a looped transformer
// (arXiv 2610.02185), in the near-free "hidden" form, and in the "logits" and "adaptive" forms that run the coda
// once more on the reference pass's state.
//
// The core of 12 layers runs n_pass_ times a token and every pass starts again from the stream the prelude left
// (inkling2.cpp, the pass restart in head_part(); the pass loop itself is Inkling2::next_layer()).  So the same token
// leaves the core with a different residual state on every pass.  LoopCD takes the last pass as the answer and an
// earlier pass as the prior, and extrapolates away from the prior:
//
//     hidden      s' = s_R + w * (s_R - s_1)                       s: the core's residual state
//     logits      z' = z_R + w * (z_R - z_1)                       z: the vocabulary scores
//     adaptive    z' = z_R + w_t * (z_R - z_1),  w_t = w_max * (1 - (p1 - p2))
//
// with s_R / z_R the last pass's, s_1 the state of pass STRATA_LOOPCD_PASS (1-based, default 1), z_1 that state run
// through the coda and the LM head, and p1 / p2 the top two probabilities of z_R.  Only the last pass is moved: the
// prelude's output and the pass bank every pass restarts from are shared by all passes and stay as they are.
//
// Off - the default, and what an unset --loopcd / STRATA_LOOPCD gives - must leave every state bit-identical: with
// mode Off nothing here is called at all, and every kernel returns before it launches for w == 0.  See loopcd.cu.
#pragma once

namespace strata::poly {

// STRATA_LOOPCD's value, or --loopcd's: which contrast, if any.  Off is the default so that the default path is
// unchanged.
struct LoopCdOpts {
    enum Mode { Off = 0, Hidden = 1, Adaptive = 2, Logits = 3 };

    Mode mode = Off;      ///< off | hidden | logits | adaptive (STRATA_LOOPCD / --loopcd)
    float omega = 0.5f;   ///< STRATA_LOOPCD_W / --loopcd-w: w, or the adaptive form's w_max
    int ref_pass = 1;     ///< STRATA_LOOPCD_PASS / --loopcd-pass: the pass contrasted against, 1-based (pass_ is 0-based)
    bool adaptive = false;  ///< mode == Adaptive; ADAPTIVE derives w per token from the top two probabilities
    bool debug = false;     ///< STRATA_LOOPCD_DEBUG=1: the self-checks (they need --no-graphs: they read the card)
};

// The options STRATA_LOOPCD, STRATA_LOOPCD_W, STRATA_LOOPCD_PASS and STRATA_LOOPCD_DEBUG name, or the defaults above.
// It reads the environment on every call: call it once (the constructor of whatever holds it), not once a token.
//
//   STRATA_LOOPCD       off (default) | hidden | logits | adaptive       (also 0 | 1 | 2 | 3)
//   STRATA_LOOPCD_W     w, finite, 0 <= w <= 4                          (default 0.5; 0 makes the contrast a no-op)
//   STRATA_LOOPCD_PASS  the reference pass, 1 <= pass <= 8              (default 1)
//   STRATA_LOOPCD_DEBUG 1: self-checks on the host, with the card's values read back (use --no-graphs)
//
// An unparsable value keeps the default and says so on stderr, and an unparsable STRATA_LOOPCD is Off: a typo must
// not turn a contrast on.
LoopCdOpts loopcd_from_env();

// `name` is --loopcd, --loopcd-w or --loopcd-pass: the value goes into `o`, true is returned.  Anything else is left
// alone and false is returned.  A bad value throws std::runtime_error (a command line is not a typo to be guessed at),
// so main.cpp's parse reports it before a model is loaded.
bool loopcd_cli(const char* name, const char* value, LoopCdOpts& o);

// "off" | "hidden" | "logits" | "adaptive", for a start-up line that says what the run does.
const char* loopcd_mode_name(LoopCdOpts::Mode mode);

// The modes a --loopcd / STRATA_LOOPCD value may hold, for a usage line.
const char* loopcd_mode_list();

// s[i] += w * (s[i] - b[i]) for n_floats floats, on `stream` (a cudaStream_t as void*, as the engine holds it).
// A no-op for a null pointer, n_floats <= 0, or a w that is 0 or not finite, so that an Off or w == 0 call leaves the
// state bit-identical.  Elements whose difference is not finite are left alone (a masked-out score must not become
// a NaN).
void loopcd_hidden(float* final_state, const float* pass1_state, int n_floats, float w, void* stream);

// z[i] += w * (z[i] - z1[i]) for n_floats floats: the logits form with one w for the whole batch.
void loopcd_blend(float* z, const float* z1, int n_floats, float w, void* stream);

// The same, per row: n_vocab floats a row, w_rows[rows] the weight of each row (the adaptive form's w_t).
void loopcd_blend_rows(float* z, const float* z1, int n_vocab, const float* w_rows, int rows, void* stream);

// The adaptive form's weight of every row of z (n_vocab scores a row, after their soft cap and mask):
//
//     w_t = w_max * (1 - (p1 - p2)),   p1, p2 the two largest softmax probabilities of the row
//
// so a confident row (p1 close to 1) is contrasted little and an undecided one nearly w_max.  A row with no finite
// score gets 0.  One launch, one block a row.
void loopcd_top2_w(const float* z, int n_vocab, float w_max, float* w_rows, int rows, void* stream);

}  // namespace strata::poly

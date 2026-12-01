#!/usr/bin/env python3
"""patch4_oracle_tap.py - dump the hidden states a routing oracle reads (STRATA_ORACLE_TAP=<file>).

The I2O2 routing oracle (Betelgeuse v0.8) reads two hidden states of the token it predicts for: the
state entering layer 6 of pass 0 and the state entering layer 6 of pass 1 (visits 6 and 18 in this
engine's visit numbering).  This patch writes those two vectors, one row a token, so the predictor
can be evaluated against the engine's own routing trace.

Off unless the variable names a file.  Nothing else changes.

Usage: patch4_oracle_tap.py <dir-with-engine.hpp,engine.cpp,inkling2.hpp,inkling2.cpp,main.cpp> [--check]
"""
import pathlib, sys

EDITS = {}

EDITS['engine.hpp'] = [
(
"""    virtual void begin_pass() {}
""",
"""    virtual void begin_pass() {}
    /// The routing oracle's taps (STRATA_ORACLE_TAP): the hidden states a predictor reads, written once
    /// a token.  The architectures with the taps answer; the others do nothing.
    virtual void oracle_tap_dump() {}
"""),
]

EDITS['engine.hpp'] = [
(
"""    const Stats& stats() const;
""",
"""    const Stats& stats() const;
    /// The routing oracle's taps (STRATA_ORACLE_TAP): the hidden states a predictor reads, written once
    /// a token.  The architectures with the taps answer; the others do nothing.
    virtual void oracle_tap_dump() {}
"""),
]

EDITS['inkling2.hpp'] = [
(
"""#include "loopcd.hpp"
""",
"""#include "loopcd.hpp"
#include <cstdio>
"""),
(
"""    void slots_moved() override;
""",
"""    void slots_moved() override;
    void oracle_tap_dump() override;
"""),
(
"""    static constexpr int kDsTaps = 4;  ///< ds_tap_'s blocks of rows_ rows: three layer runs' inputs, the final state
""",
"""    static constexpr int kDsTaps = 4;  ///< ds_tap_'s blocks of rows_ rows: three layer runs' inputs, the final state
    // The routing oracle's taps (STRATA_ORACLE_TAP=<file>): the hidden states the predictor reads, the
    // state entering layer 6 of pass 0 and of pass 1 (visits 6 and 18).  Off unless the variable names
    // a file; the copy is the card's own, so a recorded graph carries it, and the file is written
    // outside any capture.
    float* oracle_tap_ = nullptr;
    FILE* oracle_tap_file_ = nullptr;
    bool oracle_tap_checked_ = false;
    void oracle_tap_setup();
"""),
]

EDITS['inkling2.cpp'] = [
(
"""        if (!recording_) ink::zha_debug_sync(st_, "df2_tapcap", pos_, n, 0, 0);
    }
""",
"""        if (!recording_) ink::zha_debug_sync(st_, "df2_tapcap", pos_, n, 0, 0);
    }
    // The routing oracle's taps: the hidden states a predictor reads.  The copy is the card's own, so a
    // recorded graph carries it; the file is written by oracle_tap_dump(), outside any capture.
    if (oracle_tap_ && n == 1 && part == 1 && !loopcd_ref_running_) {
        const int visit = visit_of(il, pass_of(il));
        if (visit == 6) copy_rows(r_, oracle_tap_, n);
        else if (visit == 18) copy_rows(r_, oracle_tap_ + n_embd_, n);
    }
"""),
(
"""// route_card()'s bias for a few tokens, every layer's, from the experts card_moe() has just put on the card
void Inkling2::slots_moved() {
""",
"""// The routing oracle's taps: the two hidden states the I2O2 predictor reads, the state entering layer 6
// of pass 0 and of pass 1.  One row a token: the position, then the two vectors.
void Inkling2::oracle_tap_setup() {
    oracle_tap_checked_ = true;
    const char* path = std::getenv("STRATA_ORACLE_TAP");
    if (!path || !path[0]) return;
    oracle_tap_ = fbuf(2 * n_embd_);
    if (!oracle_tap_) return;
    oracle_tap_file_ = std::fopen(path, "wb");
    if (!oracle_tap_file_) { oracle_tap_ = nullptr; return; }
    const int32_t head[4] = {0x314C524F, (int32_t) n_embd_, 2, 0};   // "ORL1", the width, the taps, the pad
    std::fwrite(head, sizeof head, 1, oracle_tap_file_);
}

void Inkling2::oracle_tap_dump() {
    if (!oracle_tap_file_ || !oracle_tap_) return;
    std::vector<float> h((size_t) 2 * n_embd_);
    ck(cudaMemcpy(h.data(), oracle_tap_, h.size() * sizeof(float), cudaMemcpyDeviceToHost), "oracle tap");
    const int64_t p = pos_;
    std::fwrite(&p, sizeof p, 1, oracle_tap_file_);
    std::fwrite(h.data(), sizeof(float), h.size(), oracle_tap_file_);
}

// route_card()'s bias for a few tokens, every layer's, from the experts card_moe() has just put on the card
void Inkling2::slots_moved() {
"""),
(
"""    one_sequence(!zha_on_, "with the ZHA index (STRATA_INK_ZHA)");
}
""",
"""    one_sequence(!zha_on_, "with the ZHA index (STRATA_INK_ZHA)");
    oracle_tap_setup();   // the routing oracle's taps, before the first graph is recorded
}
"""),
]

EDITS['main.cpp'] = [
(
"""                if (use.t == 1) {
                    if (card_picks) engine.eval_picks();
                    engine.eval(&t, 1, true);
                    kept.read(&t, 1);
""",
"""                if (use.t == 1) {
                    if (card_picks) engine.eval_picks();
                    engine.eval(&t, 1, true);
                    engine.oracle_tap_dump();   // the routing oracle's taps (STRATA_ORACLE_TAP)
                    kept.read(&t, 1);
"""),
]


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    check = '--check' in sys.argv
    if not args:
        print('usage: patch4_oracle_tap.py <src-dir> [--check]', file=sys.stderr)
        return 2
    root = pathlib.Path(args[0])
    for name, edits in EDITS.items():
        p = root / name
        raw = p.read_bytes()
        crlf = b'\r\n' in raw
        text = raw.decode('utf-8').replace('\r\n', '\n')
        if 'oracle_tap_dump' in text:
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

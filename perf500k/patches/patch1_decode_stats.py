#!/usr/bin/env python3
"""patch1_decode_stats.py - opt-in decode-only diagnostics for Session::generate() (engine/src/poly/main.cpp).

The plan's step 3: snapshot Engine::stats() after the prompt and at the end of the decode, and in a
diagnostics mode print what the DECODE alone cost: GPU and CPU expert counts, CPU expert time, router
wait, swaps, and 512-token timing windows.  Default behaviour and default output are unchanged.

Usage:  patch1_decode_stats.py <path-to-main.cpp> [--check]
The file's line endings are preserved (CRLF stays CRLF).  --check only verifies the edit applies.
"""
import sys

EDITS = []

# ---------------------------------------------------------------- edit 1: the snapshot after the prompt
EDITS.append((
"""        r.prompt_ms = ms_since(t0);
        if (std::strcmp(r.finish, "cancel") == 0) return r;
""",
"""        r.prompt_ms = ms_since(t0);
        // Decode-only diagnostics, off unless STRATA_DECODE_STATS says so.  The stats the prompt left behind,
        // so that what the decode adds is told from what the prompt cost: a 500K request's prompt would
        // otherwise mask the decode in every summary.  Nothing is printed when this is off.
        const bool decode_stats = [] {
#if defined(_WIN32)
            char* e = nullptr;
            size_t n = 0;
            if (_dupenv_s(&e, &n, "STRATA_DECODE_STATS") != 0 || !e) return false;
            const bool on = e[0] && e[0] != '0';
            std::free(e);
            return on;
#else
            const char* e = std::getenv("STRATA_DECODE_STATS");
            return e && e[0] && e[0] != '0';
#endif
        }();
        const strata::poly::Stats stats_prompt = engine.stats();
        if (decode_stats) {
            std::fprintf(stderr,
                         "prompt-stats tokens=%lld gpu=%lld cpu=%lld cpu_ms=%.1f route_wait_ms=%.1f swapped=%lld "
                         "tail=%lld ahead_sent=%lld ahead_used=%lld batch_cached=%lld batch_staged=%lld prompt_ms=%.1f\\n",
                         (long long)stats_prompt.tokens, (long long)stats_prompt.gpu_experts,
                         (long long)stats_prompt.cpu_experts, stats_prompt.cpu_ms, stats_prompt.route_wait_ms,
                         (long long)stats_prompt.swapped_experts, (long long)stats_prompt.tail_experts,
                         (long long)stats_prompt.ahead_sent, (long long)stats_prompt.ahead_used,
                         (long long)stats_prompt.batch_cached, (long long)stats_prompt.batch_staged, r.prompt_ms);
        }
        if (std::strcmp(r.finish, "cancel") == 0) return r;
"""))

# ---------------------------------------------------------------- edit 2: the window counter and printer
EDITS.append((
"""        // Shows a token.  False when the answer ends with it.
        const auto show = [&](int32_t t) {
            on_token(t);
            ++r.produced;
""",
"""        // The window the diagnostics count in: 512 tokens of decode, and what the engine did in each of them.
        constexpr int64_t kStatsWindow = 512;
        int64_t stats_windows = 0;
        int64_t stats_window_tokens = 0;
        double stats_window_ms = 0.0;                 // decode ms at the last window edge
        strata::poly::Stats stats_window_stats = stats_prompt;
        const auto stats_window = [&](int64_t upto) {
            const strata::poly::Stats now = engine.stats();
            const double now_ms = ms_since(t0);
            const double wms = now_ms - stats_window_ms;
            const int64_t wt = upto - stats_window_tokens;
            stats_window_ms = now_ms;
            stats_window_tokens = upto;
            std::fprintf(stderr,
                         "decode-window %lld tokens=%lld window_tokens=%lld span_ms=%.1f tok_s=%.2f gpu=%lld cpu=%lld "
                         "cpu_ms=%.1f route_wait_ms=%.1f swapped=%lld tail=%lld\\n",
                         (long long)(++stats_windows), (long long)upto, (long long)wt, wms,
                         wms > 0 ? 1000.0 * (double)wt / wms : 0.0,
                         (long long)(now.gpu_experts - stats_window_stats.gpu_experts),
                         (long long)(now.cpu_experts - stats_window_stats.cpu_experts),
                         now.cpu_ms - stats_window_stats.cpu_ms,
                         now.route_wait_ms - stats_window_stats.route_wait_ms,
                         (long long)(now.swapped_experts - stats_window_stats.swapped_experts),
                         (long long)(now.tail_experts - stats_window_stats.tail_experts));
            stats_window_stats = now;
        };
        // Shows a token.  False when the answer ends with it.
        const auto show = [&](int32_t t) {
            on_token(t);
            ++r.produced;
            if (decode_stats && r.produced % kStatsWindow == 0) stats_window(r.produced);
"""))

# ---------------------------------------------------------------- edit 3: the summary at the end of the decode
EDITS.append((
"""        r.decode_ms = ms_since(t0);
        return r;
""",
"""        r.decode_ms = ms_since(t0);
        if (decode_stats) {
            if (r.produced % kStatsWindow != 0) stats_window(r.produced);   // the window that did not fill
            const strata::poly::Stats now = engine.stats();
            const int64_t d_tokens = now.tokens - stats_prompt.tokens;
            const int64_t d_gpu = now.gpu_experts - stats_prompt.gpu_experts;
            const int64_t d_cpu = now.cpu_experts - stats_prompt.cpu_experts;
            const double d_cpu_ms = now.cpu_ms - stats_prompt.cpu_ms;
            const double d_wait_ms = now.route_wait_ms - stats_prompt.route_wait_ms;
            const int64_t d_swap = now.swapped_experts - stats_prompt.swapped_experts;
            const int64_t d_tail = now.tail_experts - stats_prompt.tail_experts;
            const int64_t d_ahead_sent = now.ahead_sent - stats_prompt.ahead_sent;
            const int64_t d_ahead_used = now.ahead_used - stats_prompt.ahead_used;
            const int64_t d_bcached = now.batch_cached - stats_prompt.batch_cached;
            const int64_t d_bstaged = now.batch_staged - stats_prompt.batch_staged;
            const double per = (double)std::max<int64_t>(d_tokens, 1);
            const int64_t scored = std::max<int64_t>(r.produced - 1, 0);   // the first token came with the prompt
            std::fprintf(stderr,
                         "decode-stats produced=%lld decode_ms=%.1f tok_s=%.2f engine_tokens=%lld gpu=%lld cpu=%lld "
                         "cpu_ms=%.1f cpu_ms_per_token=%.3f route_wait_ms=%.1f route_wait_ms_per_token=%.3f "
                         "swapped=%lld tail=%lld ahead_sent=%lld ahead_used=%lld batch_cached=%lld batch_staged=%lld "
                         "windows=%lld\\n",
                         (long long)r.produced, r.decode_ms, r.decode_ms > 0 ? 1000.0 * (double)scored / r.decode_ms : 0.0,
                         (long long)d_tokens, (long long)d_gpu, (long long)d_cpu, d_cpu_ms, d_cpu_ms / per,
                         d_wait_ms, d_wait_ms / per, (long long)d_swap, (long long)d_tail,
                         (long long)d_ahead_sent, (long long)d_ahead_used, (long long)d_bcached, (long long)d_bstaged,
                         (long long)stats_windows);
        }
        return r;
"""))


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check = "--check" in sys.argv
    if not args:
        print("usage: patch1_decode_stats.py <main.cpp> [--check]", file=sys.stderr)
        return 2
    path = args[0]
    with open(path, "rb") as f:
        raw = f.read()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if "STRATA_DECODE_STATS" in text:
        print("already patched:", path)
        return 0
    for i, (old, new) in enumerate(EDITS, 1):
        n = text.count(old)
        if n != 1:
            print(f"edit {i}: expected 1 occurrence, found {n} in {path}", file=sys.stderr)
            return 1
        text = text.replace(old, new)
    if check:
        print("would patch cleanly:", path)
        return 0
    out = text.replace("\n", "\r\n") if crlf else text
    with open(path, "wb") as f:
        f.write(out.encode("utf-8"))
    print(f"patched {path} (crlf={crlf})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

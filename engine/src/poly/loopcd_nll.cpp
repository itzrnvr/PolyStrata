// src/poly/loopcd_nll.cpp - teacher-forced NLL and perplexity of a held-out token stream, for LoopCD's four modes
// (LOOPCD.md).  Run by hand, like poly_logits_dump: one process a mode, because the mode is settled at load.
//
// Every position is fed on its own with eval(1, want_logits): the scores after token i, and the negative log
// probability they give token i + 1, summed.  That is the plainest teacher forcing the engine offers (a prompt read
// computes no scores, and window()'s rows are the guesses' own), so a comparison of two modes is a comparison of two
// runs of the same code with one flag changed.
//
// The tokens come as ids, as strata-poly's --tokens does (main.cpp): a list apart by commas, white space or
// brackets, or @FILE.  The held-out text is tokenized once, outside this tool, and every mode reads the same ids.
#include "engine.hpp"

#include <algorithm>
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

const char* const kUsage =
    "usage: poly_loopcd_nll MODEL.gguf --ids ID,ID,...|@FILE [options]\n"
    "  --ids FILE|LIST        the held-out token ids, in order (the text tokenized once, every mode reads these)\n"
    "  --loopcd MODE          off (default) | hidden | logits | adaptive, as strata-poly's --loopcd\n"
    "  --loopcd-w W           the contrast's weight, or adaptive's w_max (default 0.5)\n"
    "  --loopcd-pass N        the reference pass, 1-based (default 1)\n"
    "  --skip N               the first N ids are the prompt: fed, not scored (default 0)\n"
    "  --max-tokens N         score at most N ids after the skip (default: all of them)\n"
    "  --report-every N       print the running mean NLL every N scored tokens (default 256; 0: never)\n"
    "  --max-context N        the engine's context (default 4096)\n"
    "  --kv fp16|fp8|q8_0     the attention caches' format, as strata-poly's\n"
    "  --threads N            the CPU experts' threads\n"
    "  --no-graphs            no recorded launches (STRATA_LOOPCD_DEBUG's self-checks need this)\n"
    "  --no-gpu-experts       every routed expert on the CPU\n"
    "  --vram-reserve-mib N   VRAM left free after the expert cache is filled, as strata-poly's\n"
    "  --expert-profile FILE  the expert cache's order, as strata-poly's (read only)\n"
    "  --json                 one line of JSON on stdout instead of the report\n"
    "Prints: the scored tokens, their mean NLL (nats), the perplexity exp(mean NLL), and the worst rows.\n";

std::vector<int32_t> ids_of(const std::string& s) {
    std::vector<int32_t> out;
    for (const char* p = s.c_str(); *p;) {
        char* end = nullptr;
        errno = 0;
        const long id = std::strtol(p, &end, 10);
        if (end == p) {
            if (*end == ',' || *end == ' ' || *end == '\n' || *end == '\t' || *end == '\r' || *end == '[' ||
                *end == ']') {
                p = end + 1;
                continue;
            }
            throw std::runtime_error("not a list of token ids: " + s.substr(0, 80));
        }
        if (errno == ERANGE || id < 0 || id > INT32_MAX || (*end && *end != ',' && *end != ' ' && *end != '\n' &&
                                                           *end != '\t' && *end != '\r' && *end != ']'))
            throw std::runtime_error("not a list of token ids: " + s.substr(0, 80));
        out.push_back((int32_t) id);
        p = (*end == ',' || *end == ']') ? end + 1 : end;
    }
    return out;
}

std::vector<int32_t> ids_arg(const std::string& s) {
    if (!s.empty() && s[0] == '@') {
        std::ifstream in(s.substr(1));
        if (!in) throw std::runtime_error("cannot read " + s.substr(1));
        std::stringstream ss;
        ss << in.rdbuf();
        return ids_of(ss.str());
    }
    return ids_of(s);
}

int number(const std::string& opt, const char* v, long lo) {
    char* end = nullptr;
    errno = 0;
    const long n = std::strtol(v, &end, 10);
    if (end == v || *end || errno == ERANGE || n < lo || n > INT32_MAX)
        throw std::runtime_error(opt + " needs a whole number of at least " + std::to_string(lo) + ", not \"" + v + "\"");
    return (int) n;
}

// -log softmax(z)[id], the row's log-sum-exp taken in double
double nll_of(const float* z, int n, int32_t id) {
    float top = -INFINITY;
    for (int i = 0; i < n; ++i) top = std::max(top, z[i]);
    if (!std::isfinite(top)) return std::numeric_limits<double>::quiet_NaN();
    double sum = 0;
    for (int i = 0; i < n; ++i) sum += std::exp((double) z[i] - (double) top);
    const double lse = (double) top + std::log(sum);
    return lse - (double) z[(size_t) id];
}

}  // namespace

int main(int argc, char** argv) {
#if !defined(STRATA_GPU_METAL) && !defined(STRATA_USE_HIP)
    if (!std::getenv("STRATA_SLOTS_WARP")) {   // strata-poly's default: the cached experts' warp kernel, same bits
#ifdef _WIN32
        _putenv_s("STRATA_SLOTS_WARP", "1");
#else
        setenv("STRATA_SLOTS_WARP", "1", 0);
#endif
    }
#endif
    try {
        if (argc < 2) throw std::runtime_error(kUsage);
        strata::poly::Options o;
        o.model = argv[1];
        o.max_context = 4096;
        std::vector<int32_t> ids;
        int skip = 0, max_tokens = 0, every = 256;
        bool json = false;
        for (int i = 2; i < argc; ++i) {
            const std::string a = argv[i];
            auto val = [&]() -> const char* {
                if (i + 1 >= argc) throw std::runtime_error(a + " needs a value");
                return argv[++i];
            };
            if (a == "--ids" || a == "--tokens") ids = ids_arg(val());
            else if (a == "--loopcd") o.loopcd = val();
            else if (a == "--loopcd-w") o.loopcd_w = (float) std::atof(val());
            else if (a == "--loopcd-pass") o.loopcd_pass = number(a, val(), 1);
            else if (a == "--skip") skip = number(a, val(), 0);
            else if (a == "--max-tokens") max_tokens = number(a, val(), 1);
            else if (a == "--report-every") every = number(a, val(), 0);
            else if (a == "--max-context") o.max_context = number(a, val(), 1);
            else if (a == "--kv") {
                const std::string f = val();
                if (f == "fp16") o.kv_format = strata::poly::KvFmt::kFp16;
                else if (f == "fp8") o.kv_format = strata::poly::KvFmt::kFp8;
                else if (f == "q8_0") o.kv_format = strata::poly::KvFmt::kQ8_0;
                else throw std::runtime_error("--kv is fp16, fp8 or q8_0");
            } else if (a == "--threads") o.threads = number(a, val(), 0);
            else if (a == "--no-graphs") o.graphs = false;
            else if (a == "--no-gpu-experts") o.gpu_experts = false;
            else if (a == "--vram-reserve-mib") o.vram_reserve_mib = number(a, val(), 0);
            else if (a == "--expert-profile") o.profile = val();
            else if (a == "--json") json = true;
            else throw std::runtime_error("unknown option " + a + "\n" + kUsage);
        }
        if (ids.empty()) throw std::runtime_error(std::string("no --ids\n") + kUsage);
        if (skip >= (int) ids.size()) throw std::runtime_error("--skip leaves nothing to score");
        const int64_t want = (int64_t) ids.size() - skip;
        const int64_t scored_want = std::min<int64_t>(want - 1, max_tokens > 0 ? max_tokens : want - 1);
        if ((int64_t) ids.size() > o.max_context) throw std::runtime_error("the ids exceed --max-context");

        auto e = strata::poly::Engine::open(o);
        const int nv = e->n_vocab();
        double sum = 0, worst = 0;
        int64_t n = 0, worst_at = -1;
        const int64_t total = want - 1;
        for (int64_t p = 0; p <= total; ++p) {
            const int32_t t = ids[(size_t) (skip + p)];
            e->eval(&t, 1, p < total);   // the last id is fed without scores: it predicts nothing we have
            if (p == 0 || p >= total) continue;
            if (max_tokens > 0 && n >= scored_want) break;
            const double v = nll_of(e->logits(), nv, ids[(size_t) (skip + p + 1)]);
            if (!std::isfinite(v)) throw std::runtime_error("a row has no finite scores at token " + std::to_string(skip + p));
            sum += v;
            ++n;
            if (v > worst) {
                worst = v;
                worst_at = skip + p;
            }
            if (every > 0 && n % every == 0)
                std::fprintf(stderr, "  %lld scored: mean NLL %.6f, ppl %.4f\n", (long long) n, sum / (double) n,
                             std::exp(sum / (double) n));
        }
        if (n == 0) throw std::runtime_error("nothing was scored (the ids are too few)");
        const double mean = sum / (double) n, ppl = std::exp(mean);
        if (json)
            std::printf("{\"loopcd\": \"%s\", \"w\": %.6g, \"pass\": %d, \"scored\": %lld, \"nll\": %.9f, "
                        "\"ppl\": %.6f, \"worst\": %.6f, \"worst_at\": %lld}\n",
                        o.loopcd.empty() ? "env" : o.loopcd.c_str(), o.loopcd_w < 0 ? 0.5 : (double) o.loopcd_w,
                        o.loopcd_pass, (long long) n, mean, ppl, worst, (long long) worst_at);
        else
            std::printf("LoopCD %s, w %.3f, ref pass %d: %lld tokens scored, mean NLL %.6f nats, ppl %.4f "
                        "(worst %.4f at %lld)\n",
                        o.loopcd.empty() ? "env" : o.loopcd.c_str(), o.loopcd_w < 0 ? 0.5 : (double) o.loopcd_w,
                        o.loopcd_pass, (long long) n, mean, ppl, worst, (long long) worst_at);
        return 0;
    } catch (const std::exception& x) {
        std::fprintf(stderr, "poly_loopcd_nll: %s\n", x.what());
        return 1;
    }
}

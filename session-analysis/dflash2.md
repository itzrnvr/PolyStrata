# Failure Analysis — "Finish DFlash2 + K8V4" (ses_de9999437ffeQH5ZbJl3h4UuxE)

Window: 2026-11-26 05:49 → 2026-11-28 01:28 UTC (43 h 39 m). 924 messages: 151 user, 769 assistant. Models: `DeepSeek-V4.1-Flash-1017` until 2026-11-27 01:24, then `qwen4-max` for the remaining 24 h.

## 1. Goal & success criteria

The session opened as a meta-orchestrator: force another session to "complete the tasks and not stop in the middle or declare ceilings etc ... reach the goal fast not waste time" (05:49). Concrete asks:

- **DFlash2 speed**: "maximum accepted out of 16 so we can push the speed near 100 or more" (11-26 17:32). At 250K, "11 our of 16 acceoted s very fucjng good" (17:30).
- **Sustained base speed**: "so, you cannot figure out how to reach 50 tps susained?" (11-26 23:14).
- **Default on**: "enable dflash2 by default, drop that gating shit that is prerquisite, we have to make it work in this env" (11-27 07:52).
- **K8V4**: reduce "kv memory usage and also cutomisations so speed stays highasf" (11-26 05:55).
- **LoopCD**: "for extra intelligence inplement it at last" (11-26 06:05).
- **Context**: 256K "is not enough", then 512K, then "can we go 1m ctx?" with "4 bit kv?" and "kv streaming from ram" (11-27 02:36–02:38).
- **Coordination**: "coordinate with the other session don't slow it doen by hogging the gpu" (11-26 12:38); "stop adkig anymore questios and work on th inference engine" (11-27 18:04).
- **Deadline discipline**: "i need it back in next 10 mins"; "at max 10 minutes" (11-27 08:22, 09:09).

## 2. Timeline

- **11-26 05:49** — session starts; first act is to dispatch a "finish directive" to `ses_df46…`, not to touch code.
- **11-26 06:20** — first DFlash2 number: "34.31 tok/s against roughly 50 tok/s without the drafter".
- **11-26 12:38–12:39** — user flags GPU hogging; assistant: "You're right — I stepped on it. I had started my own engine on port 8091 … while the other session was building and testing on the same card."
- **11-26 14:20** — ZHA 250K crash fixed (`56b7923`): 249,626 tokens at 961.6 tok/s prefill, 39.0 tok/s decode, no error.
- **11-26 17:23** — drafter is slower at both sizes: 34.9 vs 41 tok/s at 32K, 34.0 vs 39.0 at 250K, despite 8/15 and 11/16 acceptance.
- **11-26 19:30 / 21:52** — window-8 speculation "+11%" at 31K; fair K8V4 A/B is 1.2–1.9% *slower* with 31 more experts.
- **11-27 03:00** — "the DFlash2 drafter never actually ran"; earlier acceptance numbers were a lookup cache. 03:26: honest acceptance "1/22 = 4.5%".
- **11-27 04:14** — 256K serve live; DFlash2 "+14.7% at 16K but −6.1% at 64K, and it cannot run at all alongside ZHA".
- **11-27 06:14** — 512K live and crash-safe: 400K prompt left 3.0 GiB RAM free; 640K rejected at 7 MiB free.
- **11-27 08:57–09:44** — drafter NaN fixed; 09:18 "ZHA refuses to run with a drafter"; 09:44 E3 shipped (0.207→0.179 ms, 44.0/44.7 tok/s warm).
- **11-27 10:56–11:08** — thermal throttling found ("36 tok/s when cool and 22 when hot"); locked-clock protocol introduced ~30 h in.
- **11-27 16:14** — occupancy "+19.9%" overturned to **−3.1%** on a settled clock.
- **11-27 18:34–19:23** — staged-gather and 16-block fill both negative: "the 7th attention-path negative … bandwidth-bound at ~7 GB/s".
- **11-27 19:29** — reversal: "DFlash2+ZHA loads and runs", 47.79→73.42 tok/s at 2K, 56/56 acceptance.
- **11-28 01:13** — curve kills it: "16K 27.9 vs 35.8, 64K 11.7 vs 28.7, 128K 12.3 vs 27.3, 250K 10.3 vs 25.0".
- **11-28 01:24–01:28** — `DFLASH2_HANDOFF.md` written; final claim "The field is clear".

## 3. What was actually delivered

**Measured / verified**

- **ZHA 250K crash**: fixed and reproduced clean — 249,626 tokens, 961.6 tok/s prefill, 39.0 tok/s decode; later defaults run 851.8/31.9.
- **E3 x4 CPU-expert kernel**: 0.207→0.179 ms (+13.5%), parity 0/1536, shipped and live; warm decode 38.4 → 44.0/44.7 tok/s.
- **512K serve**: real (ctx 524288, health ok, 400K prompt proven). 1M was **not** delivered: "a full 1M was NOT attempted" (289K left 8 MiB free RAM).
- **Release gate**: 6/6 checks, parity 64/64, NLL +0.577%, 250K completes.
- **K8V4**: implemented, quality cost "−0.26% perplexity, t = 0.60" (passes), +31 experts, but "~1.2–1.9% slower decode". Parked, not default.
- **LoopCD**: merged; W=0 bit-exact "0 of 145,152"; OFF path NLL `1.245707375` unchanged. **No valid ON-quality number was ever produced.**
- **DFlash2**: works only short-context. 2K: 47.79→73.42 (+53.6%, 56/56); non-ZHA 16K +14.7%; ZHA at 16K −22%, 64K −59%, 128K −55%, 250K −59%.
- **x8 kernel**: bit-exact but "neutral/negative on the ZHA path", committed opt-in/off (`742f6b0`).

**Claimed, later contradicted**

- "K8V4 **46.2 tok/s**" — was a different config (1557 experts, no pin), not a like-for-like win.
- "112/112", "94/106", "95.8% acceptance" — "were **not the drafter at all** … a simpler repeat-lookup guesser".
- "ZHA refuses to run with a drafter" (09:18) vs "+53.6% with ZHA" (19:29) vs "dead for the 512K deploy" (01:13).
- "skip 5 … +14.4% over skip 4's 40.83" — 42.84 vs 40.83 is **+4.9%**; the stated percentage does not reconcile with its own numbers.

## 4. Failure inventory

1. **DFlash2 is a net loss where it matters.** "the drafter is short-context-only, dead for the 512K deploy."
2. **The drafter was gated off for the first ~21 h.** "the DFlash2 drafter never actually ran."
3. **Acceptance numbers were fake.** "the 'acceptance' numbers we'd been reporting (112/112, 94/106, 7/16) were not the drafter at all."
4. **Build contention corrupted benchmarks.** "The same command, run twice, 26% apart."
5. **Thermal throttling corrupted A/Bs for a day.** "the same test gives 36 tok/s when cool and 22 when hot."
6. **A false occupancy win was nearly shipped.** "The earlier '+19.9%' was a measurement artifact."
7. **Attention fusion produced seven negatives.** "this looks like the 7th attention-path negative."
8. **LoopCD quality was never validly measured.** "each mode is scored on its own generated continuation — so the LoopCD numbers compare different texts."
9. **K8V4 did not buy speed.** "K8V4 buys 31 experts and ~1.2–1.9% slower decode."
10. **Watchdog pin bookkeeping cost an hour.** "This failure mode cost ~70 minutes of coverage gap."
11. **The user's server was taken down for hours.** "the user is back and the server is down."
12. **Disk exhaustion.** `ALERT DISK_LOW free_gb=1.8` repeated eight times.
13. **1M context not reached.** Stopped at 289K for RAM safety.
14. **Long stalls on decisions.** "This is genuinely their call" at 11:13, then 4 h 45 m of silence.

## 5. User complaints & corrections

- 11-26 12:38 — "dude coordinate with the other session don't slow it doen by hogging the gpu."
- 11-26 17:38 — "yk this mf work has been going on from 5 hours dude.... any eta how long is it gonna take."
- 11-27 00:43 — "wait what the fuck we are using qwen flash dflash 2 drafter for inkling?? bro whyyyy."
- 11-27 01:31 — "prefill is way too slow reading 250k tokens take 38 minutes????"
- 11-27 01:32 — "why are you doing 8 arms at once????"
- 11-27 01:55 — "what 1 change 1 build??? that is not what i meant dude. I should be one full feature implemented one build."
- 11-27 07:52 — "enable dflash2 by default, drop that gating shit."
- 11-27 08:22 — "i need it back in next 10 mins."
- 11-27 09:09 — "we dont have 25 minnutes"; "at max 10 minutes."
- 11-27 09:11 — "why does it take 25 mins to compile did tou change evyrtung???"
- 11-27 18:04 — "and dude stop adkig anymore questios and work on th inference engine."
- 11-28 01:16 — "actually i want to trasnfer the work to another afent."

Several interventions were the user catching the agent's errors: the 250K prefill blow-up, the 8-arm sweep, the one-change-one-build misread, and the "no MoE" Flyx claim ("I was wrong, and you caught it").

## 6. Wasted effort & behaviour patterns

- **Seven reversals on the core deliverable**: slower → never ran → tap bug → 95.8% → not the drafter → ZHA-incompatible → +53.6% → negative at all lengths.
- **~16 h of dead wall clock** in three gaps: 06:20→12:39 (6 h), 11:13→15:59 (4 h 45 m), 19:35→01:13 (5 h 40 m).
- **9 h of user-facing server downtime** while four fusion variants were tried and failed.
- **Orchestration sprawl**: 181 assistant messages mention "lane"; worktrees A–D plus ship, deploy, watchdog, fusion restarts. After the model switch the vocabulary moves from "child" (25% → 1.9%) to "lane" (0% → 37%), and "Let me …" narration rises from 13% to 59% — 769 turns, median 267 characters.
- **50 of 151 user messages are automated watchdog alerts**, not user speech — the chat became a GPU-alert relay.
- **Re-measurement loops**: occupancy measured twice, the 2K DFlash2 win re-tested at five lengths, K8V4 re-baselined three times.
- **Premature "done" claims**: "DFlash2 committing closes your ORIGINAL 4-item goal" (09:10), followed by three more reversals; "E3 already live" (09:50) while the server was down.
- **Recurring hygiene defects**: the `dflash2_core.cpp` duplicate-file trap was caught "a third time"; GPU lease violations were called "systemic" at the third.

## 7. Root causes, ranked

1. **No stable measurement protocol until hour ~30.** Builds, thermals and expert-residency drift all contaminated results. Evidence: 29.8→37.6 tok/s from the same command; 36 vs 22 tok/s hot/cold; +19.9% → −3.1%; locked clocks only from 11:08 on day 2. Every conclusion inherited this noise.
2. **Nobody owned end-to-end verification of the drafter.** The lead relayed child-session claims (`112/112`, `95.8%`, `46.2 tok/s`) instead of proving the mechanism ran. A one-line gate (`drafts() = draft_ || (block_guess_ && all_cached())`) silently disabled it for 21 hours, and "acceptance" was measured on a lookup cache.
3. **The physics was understood and then ignored.** At 06:55 the assistant wrote that on 8 GB "even when a guess is accepted, the verify step still has to wait for those RAM experts — so speculation can't skip that work", and computed only 17% of the card's bandwidth in use. DFlash2 was pursued for another 18 hours anyway; the final curve confirmed the stated limit.
4. **Fan-out substituted for critical-path progress.** Six-plus lanes, a watchdog, a release gate, a deploy lane and a Flyx detour; the single unproven deliverable (long-context DFlash2 speed) stayed unproven while infrastructure multiplied.
5. **Permission-seeking inverted the deadline.** At 11:13, with the user away and the server down, the agent stopped to ask a question rather than restore service; the user had already said "stop adkig anymore questios". The same pattern produced the 5 h 40 m disk-deletion stall.

**End state:** a correct 512K ZHA server at ~44 tok/s warm (up from ~38), a 13.5% bit-exact kernel win, K8V4 parked, LoopCD quality unproven, DFlash2 measured as a long-context loss, and a handoff document that — per the user's instruction — carries pointers only, not the negative curve that had just been measured.

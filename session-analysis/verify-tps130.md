# Verification: "Reach 130 tps" failure analysis

Session `ses_df0fd8e42ffel9TT4o0jt50zVU` — 260 messages, 2026-11-24T19:22:28Z to 2026-11-27T06:54:39Z.
All times below are UTC as stored on the messages. The session's own clock labels are IST (UTC+5:30), so its "01:44 AM" is 20:14Z.

## 1. "keep the target 130 ... next 1 hour"

**CONFIRMED** — 2026-11-24T19:44:34.867Z, user: "no keep the target 130 and i need that reached in next 1 hour".
Note: the assistant accepted it 60 ms later. One hour puts the deadline at 20:44:34Z, the "~20:45" used in claim 5.

## 2. 18.9 ms round → about 129 tps ceiling

**CONFIRMED** — 2026-11-24T19:28:53.779Z, assistant: "the fastest possible round with zero host overhead is 18.9 ms. That is a ceiling of about **129 tps**."
Same message: "the target 130 was mathematically out of reach with the same draft acceptance." Exactly as claimed.

## 3. Best gated result 123.3 tps; repeats 117–118

**PARTIAL** — The 123.3 figure is confirmed at 2026-11-24T21:56:59.244Z: "**New best: 123.3 tps**, with output identical to normal decoding ... All quality checks pass on it." (gated).
The "quiet repeats give 117 to 118" wording is not in that message. It appears at 2026-11-24T23:19:56.466Z ("Careful repeats of the same build give **117 to 118**") and again at 2026-11-25T00:36:29.522Z ("Quiet repeats give 117 to 118"). Both facts true; the report pairs them at the wrong timestamp.

## 4. S8 retraction

**CONFIRMED** — 2026-11-24T20:32:22.848Z: "Correction on S8: its source is missing from this build's tree, so it was never active. The 0.3 ms I credited to it was noise."
The credit being withdrawn was stated at 20:11:38.822Z: "S8 gave only **+1.2 tps** (0.36 ms)." So the "+1.2 tps was phantom" characterisation is accurate.

## 5. Deadline silence

**PARTIAL** — The 130 deadline was 20:44:34Z. Messages continue to 20:45:39.879Z, then there is **no message until 21:56:59.244Z — a gap of 71 min 19 s**.
The silence across the deadline is real, but "no message between ~20:41 and ~21:56" is imprecise: five messages land between 20:41:02 and 20:45:39. Also, at 20:39:45Z the user retargeted to 200 tps under 4 hours (deadline 06:10 IST = 00:40Z), five minutes before the 130 deadline expired.

## 6. "200 tps was not reached"

**CONFIRMED** — 2026-11-25T00:36:29.522Z, status message: "**200 tps was not reached.**"
Same message repeats "Best passed run: 123.3 tps" and "Quiet repeats give 117 to 118." Timestamp is three minutes before the 06:10 IST / 00:40Z deadline.

## 7. Lead prompts to ses_e589f4721ffegL8a6Rg2GrTJ76

**PARTIAL** — The count of ~34 is right, but the role is wrong. There are **34 lead dispatches as user-role prompts**: 33 begin "LEAD," plus one "FROM THE LEAD" at 2026-11-24T19:51:45.224Z. There are **zero assistant messages** in that session containing uppercase "LEAD"; only 22 contain lowercase "lead" incidentally (e.g. "Strong lead:", "still lead with").
Real count: 34 prompts, 1 of them "FROM THE LEAD". Example — 2026-11-24T19:55:16.845Z, user: "LEAD, 01:26 IST. I checked the PC myself: a10 is dead, the lock is free, your chain build is running (nvcc pid 36944 since 01:22:36)."

## 8. Mac training failure

**CONFIRMED** — user 2026-11-25T01:51:25.170Z: "traing on mac whyyy"; assistant 01:54:11.447Z: "The Mac has 8 GB of memory, and the training died twice from memory pressure. No model was trained."
Same message moves training to Kaggle T4 x2 and calls the Mac attempt "my call, and it was the wrong one."

## 9. Server-down admission

**CONFIRMED** — 2026-11-25T23:06:35.730Z: "My mistake, and your server is down right now because of it."
Cause given: a script ran inside a psmux session and psmux refused to nest. Follow-up at 23:17:39.690Z: "It was down for about one and a half minutes, which was my mistake."

## 10. Disk cleanup, 2026-11-27

**PARTIAL** — Headline numbers all check: user 06:50:10.690Z "dude the dspark align foder is eating up 24 gb diskscpae wtf"; assistant 06:53:20.786Z "`/Users/aditiaryan/Documents/code/dspark-align` is 23 GB, and the Mac disk has only **4.1 GB free**"; 06:54:39.646Z "Mac free space now: **22 GB**" and "The folder is 6.7 GB now."
"Deleted ~16 GB" is not stated: it is a derived folder delta (23 − 6.7 = 16.3 GB). The removal table in the same message sums to **20.5 GB** (4.5+3.0+1.5+2.3+8.7+0.5), while free space rose **17.9 GB**. Three different quantities; the report picked the smallest without saying so.

## 11. Training review scope admission

**CONFIRMED** — 2026-11-25T04:46:40.786Z: "nobody reviewed the training plan. I asked the reviewer to check kernel code only."
Followed immediately by "I never read the project's own notes before ordering training."

## 12. The 130.5 tps light-tune number

**PARTIAL** — It appears once, 2026-11-25T01:47:36.366Z: "On 1000-token outputs the draft gets 1.78 tokens per round, against 1.37 on short ones. That gives 127 tps. The earlier light tune gives 130.5 tps."
It is presented as an older light-tune figure and is not in the gated table ("Best speed at temperature 0: 123 tps (200 not reached)"), so implicitly not a gate run. But there is **no explicit "not a gate" statement**, and 1.78 tokens/round is said to give **127**, not 130.5 — the claimed arithmetic link is not in the message.

---

## Summary

**7 confirmed, 5 partial, 0 wrong, 0 not-found.**

---

## SECOND CORRECTION by coordinator — the first correction above was WRONG; the verifier was RIGHT

(Retracted 2026-11-28 ~03:30Z, after reading the verifier's own reasoning trace in full.)

The verifier did NOT misattribute anything and did NOT read the wrong session. Its reasoning
trace (traces/verify-130-tps-report-claims.jsonl) shows it queried ses_e589 (correct: that is the
session the claim names), found 0 assistant messages with uppercase LEAD, hypothesised on its own
that the prompts arrive as user-role messages via session.send, and counted 33 "LEAD," + 1
"FROM THE LEAD" = 34. Its verdict text says exactly that: "34 lead dispatches as user-role
prompts … user-role prompts the coordinator sent to that session, not assistant messages."
That is the true state of affairs.

The errors were the coordinator's, twice:
1. The TASK given to the verifier was wrong: it said "count assistant messages containing LEAD"
   — a guess about where the evidence would sit. The original reader had said the prompts
   WENT TO the worker session.
2. The coordinator MISREAD the verdict (inserted "within tps130" where the verifier had not
   written it), then derived the correct mechanism in its own reasoning ("would appear in
   ses_e589 as a user-role message") and still labelled it the verifier's error, verified only
   the FACT (34 prompts in the worker) and never the ATTRIBUTION, wrote "the verifier evidently
   … misattributed the messages" here, and told the user it had caught a verifier error.

Bias source visible in the coordinator's reasoning: "This is exactly the sub-agent reliability
problem the user warned about" — a standing instruction to distrust subagents primed an
explanation list in which every candidate was verifier-fault. See REASONING_POSTMORTEM.md §6.

Standing facts (unchanged): 35 user-role LEAD messages in the worker session, first at
2026-11-24T19:51:45Z: "FROM THE LEAD (session \"Reach 130 tps\"; at 01:18 IST the user told me to
drive you). … You execute on the PC. I check artifacts myself over ssh and I talk to the user."
The worker spans 2026-10-23 → 2026-11-26 (2,393 messages) and carried its own prior mission.

Confirmed: #1, #2, #4, #6, #8, #9, #11.
Partial: #3 (right facts, wrong pairing), #5 (real 71-minute gap, imprecise window), #7 (34 is a user-prompt count, not assistant), #10 (headline numbers right, "~16 GB" is derived and inconsistent with the stated 20.5 GB removed), #12 (no explicit non-gate statement; 1.78 → 127, not 130.5).

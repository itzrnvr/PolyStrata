"""oc_ec_timing.py - do Windows' EC timeouts come right after a fan-controller command? Read-only."""
import re, json, bisect, statistics, datetime
ev = [datetime.datetime.strptime(l.strip()[:19], '%Y-%m-%d %H:%M:%S').timestamp()
      for l in open(r'D:\perf500k\oc\ec_event_times.txt') if l.strip()]
rx = re.compile(r'^(\d+\.\d+) \d\d-\d\d \d\d:\d\d:\d\d pid=\d+ (\{.*\})')
ts_all, ts_lvl, kinds = [], [], {}
with open(r'D:\FanControl\telemetry\commands.log', errors='replace') as fh:
    for l in fh:
        m = rx.match(l)
        if not m: continue
        t = float(m.group(1)); ts_all.append(t)
        try: c = json.loads(m.group(2)).get('cmd')
        except Exception: c = '?'
        kinds[c] = kinds.get(c, 0) + 1
        if c == 'levels': ts_lvl.append(t)
span = ts_all[-1] - ts_all[0]
print('commands:', len(ts_all), 'of which levels:', len(ts_lvl), '| log span %.1f days' % (span / 86400))
print('command kinds:', sorted(kinds.items(), key=lambda kv: -kv[1])[:7])
print('average rate: all %.3f per s, levels %.3f per s (one every %.1f s)' % (len(ts_all) / span, len(ts_lvl) / span, span / len(ts_lvl)))
def cnt(ts, a, b):
    return bisect.bisect_left(ts, b) - bisect.bisect_left(ts, a)
res = {}
for name, ts in (('levels', ts_lvl), ('all commands', ts_all)):
    use = [t for t in ev if ts[0] + 10 < t < ts[-1] - 10]
    n2 = [cnt(ts, t - 2, t) for t in use]; n5 = [cnt(ts, t - 5, t) for t in use]
    a2 = [cnt(ts, t, t + 2) for t in use]; gap = []
    for t in use:
        k = bisect.bisect_right(ts, t) - 1
        gap.append(t - ts[k] if k >= 0 else 1e9)
    g = sorted(gap)
    print('%s: %d EC events inside the log | before the event: mean %.2f in 2 s, %.2f in 5 s | after: mean %.2f in 2 s | average would be %.2f in 2 s, %.2f in 5 s'
          % (name, len(use), statistics.mean(n2), statistics.mean(n5), statistics.mean(a2), len(ts) / span * 2, len(ts) / span * 5))
    print('   time since the last %s before the EC event: median %.1f s | within 1 s: %.0f%% | within 2 s: %.0f%% | within 5 s: %.0f%% | more than 30 s: %.0f%%'
          % (name, g[len(g) // 2], 100 * sum(1 for x in gap if x <= 1) / len(gap), 100 * sum(1 for x in gap if x <= 2) / len(gap),
             100 * sum(1 for x in gap if x <= 5) / len(gap), 100 * sum(1 for x in gap if x > 30) / len(gap)))

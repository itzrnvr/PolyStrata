"""v3s_run.py - engine measurements in a safe GPU window on the PC.

Steps: check that nobody else uses the GPU, stop the live server, take the GPU lock as lane-v3speed, run the engine
once per mode, watch the machine the whole time, release the lock, start the server again, and check its health.

Modes (comma separated with --modes):
  plain   the engine alone
  nsys    the engine under Nsight Systems (a trace of every CUDA call and kernel), then exported to SQLite

Watchdog (written to <tag>.mon.csv twice a second):
  * charger: the PC runs on battery. Policy "abort" stops the run at once. Policy "abort-after:N" stops it when the
    charger has stayed away for N seconds.
  * temperature: CPU or GPU at or above the limit for 10 seconds in a row stops the run.
  * memory: less than the minimum of free RAM for 20 seconds in a row stops the run.

Meant to be started detached; it writes <tag>.progress.txt and <tag>.result.json.

Usage:
  python v3s_run.py --tag NAME --model FILE --tokens FILE --max-new N [options]
Options:
  --exe PATH            engine executable (default D:\\PolyStrata-v3\\engine\\build-v3\\strata-poly.exe)
  --out-dir DIR         default D:\\perf500k-v3\\runs
  --modes LIST          default plain
  --timeout-min M       default 20 for all modes together (the lock lease is this plus 2 minutes, at most 24)
  --ac-policy P         abort (default) or abort-after:N
  --cpu-max T           default 93   --gpu-max T   default 83   --ram-min-mib M   default 1536
  --threads N           worker threads of the engine (default 11, the number the earlier benchmarks used)
  --no-zha              run without the ZHA index (the ordinary attention path)
  --profile FILE        pass --expert-profile FILE
  --extra "A B C"       more engine arguments (repeatable)
  --env K=V             environment variable for the engine (repeatable)
  --keep-server         do not stop the live server (only for runs that fit beside it)
  --dry-run             do the checks and print the command, then stop
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time

LOCK = r'D:\PolyStrata\gpu\gpu-lock.ps1'
OWNER = 'lane-v3speed'
DEPLOY = r'D:\PolyStrata-deploy'
ZHA_REFS = r'D:\PolyStrata-deploy\zha\inkling-2-mini-refs-c64-r4.bin'
STATUS = r'D:\FanControl\status.json'
NSYS = r'C:\Program Files\NVIDIA Corporation\Nsight Systems 2025.3.2\target-windows-x64\nsys.exe'


def say(msg):
    print(time.strftime('%H:%M:%S ') + msg, flush=True)


class Gpu:
    """NVML through ctypes: no nvidia-smi call per sample"""

    def __init__(self):
        self.ok = False
        try:
            self.n = ctypes.WinDLL('nvml.dll')
            if self.n.nvmlInit() != 0:
                return
            self.h = ctypes.c_void_p()
            if self.n.nvmlDeviceGetHandleByIndex(ctypes.c_uint(0), ctypes.byref(self.h)) != 0:
                return
            self.ok = True
        except Exception as e:  # pragma: no cover
            say(f'NVML not available ({e}); GPU values will be empty')

    def read(self):
        if not self.ok:
            return {}
        u = ctypes.c_uint()
        out = {}
        try:
            if self.n.nvmlDeviceGetTemperature(self.h, ctypes.c_int(0), ctypes.byref(u)) == 0:
                out['gpu_c'] = u.value
            if self.n.nvmlDeviceGetPowerUsage(self.h, ctypes.byref(u)) == 0:
                out['gpu_w'] = round(u.value / 1000.0, 2)
            if self.n.nvmlDeviceGetEnforcedPowerLimit(self.h, ctypes.byref(u)) == 0:
                out['limit_w'] = round(u.value / 1000.0, 2)
            for key, kind in (('sm_mhz', 1), ('mem_mhz', 4)):
                if self.n.nvmlDeviceGetClockInfo(self.h, ctypes.c_int(kind), ctypes.byref(u)) == 0:
                    out[key] = u.value
            if self.n.nvmlDeviceGetUtilizationRates(self.h, ctypes.byref(u)) == 0:   # the struct starts with the gpu field
                out['util'] = u.value
        except Exception:
            pass
        return out


class Power:
    class SPS(ctypes.Structure):
        _fields_ = [('ACLineStatus', ctypes.c_byte), ('BatteryFlag', ctypes.c_byte), ('BatteryLifePercent', ctypes.c_byte),
                    ('Reserved', ctypes.c_byte), ('BatteryLifeTime', wt.DWORD), ('BatteryFullLifeTime', wt.DWORD)]

    def __init__(self):
        self.s = self.SPS()

    def on_ac(self):
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(self.s)):
            return True
        return self.s.ACLineStatus != 0            # 1 = on the charger, 0 = on battery, anything else = unknown


def free_ram_mib():
    class MS(ctypes.Structure):
        _fields_ = [('dwLength', wt.DWORD), ('dwMemoryLoad', wt.DWORD), ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                    ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong), ('ullTotalVirtual', ctypes.c_ulonglong),
                    ('ullAvailVirtual', ctypes.c_ulonglong), ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
    m = MS()
    m.dwLength = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys // (1 << 20)


def fan_status():
    try:
        s = json.loads(open(STATUS, encoding='utf-8', errors='replace').read())
        return int(s.get('temp', -1)), int(s.get('rpm1', -1)), int(s.get('rpm2', -1))
    except Exception:
        return -1, -1, -1


def ps(script, *args, timeout=120):
    r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', script] + list(args),
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def engines():
    r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command',
                        "Get-CimInstance Win32_Process -Filter \"Name='strata-poly.exe'\" | ForEach-Object { \"$($_.ProcessId)|$($_.ExecutablePath)\" }"],
                       capture_output=True, text=True)
    return [l.strip() for l in r.stdout.splitlines() if l.strip()]


def server_health():
    for i in range(40):
        try:
            r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command',
                                "(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/health -TimeoutSec 4).Content"],
                               capture_output=True, text=True, timeout=20)
            if '"loaded": true' in r.stdout.replace("'", '"'):
                return r.stdout.strip()[:200]
        except Exception:
            pass
        time.sleep(4)
    return ''


def kill_tree(pid, exe):
    """The tracer starts the engine as its child, and a killed tracer leaves that child alive on the GPU (it did, once:
    the live server then could not start).  So the whole tree goes, then any engine of this executable that is left."""
    subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], capture_output=True)
    for _ in range(40):
        left = [e for e in engines() if e.endswith(exe)]
        if not left:
            return True
        for e in left:
            subprocess.run(['taskkill', '/F', '/PID', e.split('|')[0]], capture_output=True)
        time.sleep(0.5)
    return False


class Runner:
    def __init__(self, a):
        self.a = a
        self.out = pathlib.Path(a.out_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.res = {'tag': a.tag, 'model': a.model, 'tokens': a.tokens, 'max_new': a.max_new, 'exe': a.exe, 'modes': a.modes,
                    'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'runs': {}, 'abort': ''}
        self.progress = self.out / f'{a.tag}.progress.txt'
        self.gpu = Gpu()
        self.proc = None
        self.power = Power()
        self.abort = threading.Event()
        self.t0 = 0.0

    def step(self, msg):
        with open(self.progress, 'a') as fh:
            fh.write(time.strftime('%H:%M:%S ') + msg + '\n')
        say(msg)

    def stop_run(self, reason):
        if not self.abort.is_set():
            self.res['abort'] = reason
            self.abort.set()
            self.step('ABORT: ' + reason)
            if self.proc and self.proc.poll() is None:
                kill_tree(self.proc.pid, self.a.exe)

    def command(self, mode, tag):
        a = self.a
        args = [a.exe, '--model', a.model, '--tokens', '@' + a.tokens, '--max-new', str(a.max_new), '--max-context', '524288',
                '--kv', 'q8_0', '--attn-requant', 'q5_0', '--loop-bf16', '--tail-skip', '5', '--ram-experts-mib', '-1',
                '--threads', str(a.threads), '--lookup', '0', '--no-graphs']
        if a.profile:
            args += ['--expert-profile', a.profile]
        for ex in a.extra:
            args += ex.split()
        env = dict(os.environ)
        for k in ('STRATA_ROUTE_TRACE', 'STRATA_ZHA_TIME', 'STRATA_INK_FAST_CTRL', 'STRATA_INK_ZHA', 'STRATA_CPU_STAGES'):
            env.pop(k, None)
        if not a.no_zha:
            env['STRATA_INK_ZHA'] = ZHA_REFS
        env['STRATA_DECODE_STATS'] = '1'
        for kv in a.env:
            k, _, v = kv.partition('=')
            env[k] = v
        if mode == 'nsys':
            rep = self.out / tag
            args = [NSYS, 'profile', '-t', 'cuda', '--sample=none', '--cpuctxsw=none', '-o', str(rep), '--force-overwrite', 'true'] + args
        return args, env

    def one(self, mode, deadline):
        a = self.a
        tag = a.tag + ('' if mode == 'plain' and len(a.modes) == 1 else '-' + mode)
        r = {'mode': mode}
        self.res['runs'][mode] = r
        args, env = self.command(mode, tag)
        self.step(f'[{mode}] command: ' + ' '.join(args[1:])[:900])
        r['args'] = args[1:]
        r['env_extra'] = {k: v for k, v in env.items() if k.startswith('STRATA_')}
        fo = open(self.out / f'{tag}.out', 'wb')
        fe = open(self.out / f'{tag}.log', 'wb')
        self.t0 = time.time()
        self.proc = subprocess.Popen(args, stdout=fo, stderr=fe, env=env, cwd=str(self.out))
        r['pid'] = self.proc.pid
        self.step(f'[{mode}] engine started, pid {self.proc.pid}')
        power = self.power
        state = {'lost_since': None, 'hot_since': None, 'low_since': None, 'flaps': 0, 'ac_prev': True}
        rows = []
        mon = open(self.out / f'{tag}.mon.csv', 'w')
        mon.write('t_s,ac,cpu_c,rpm1,rpm2,gpu_c,gpu_w,limit_w,sm_mhz,mem_mhz,util,ram_free_mib\n')

        def tick():
            now = time.time()
            ac = power.on_ac()
            if ac != state['ac_prev']:
                state['flaps'] += 1
                self.step(f'[{mode}] charger change: now {"on the charger" if ac else "ON BATTERY"} at {now - self.t0:.1f} s')
                state['ac_prev'] = ac
            state['lost_since'] = (state['lost_since'] or now) if not ac else None
            cpu, rpm1, rpm2 = fan_status()
            g = self.gpu.read()
            ram = free_ram_mib()
            rows.append((round(now - self.t0, 1), int(ac), cpu, rpm1, rpm2, g.get('gpu_c', ''), g.get('gpu_w', ''), g.get('limit_w', ''),
                         g.get('sm_mhz', ''), g.get('mem_mhz', ''), g.get('util', ''), ram))
            mon.write(','.join(str(x) for x in rows[-1]) + '\n')
            mon.flush()
            if not ac:
                if a.ac_policy == 'abort':
                    self.stop_run('charger power dropped')
                elif now - state['lost_since'] >= float(a.ac_policy.split(':')[1] if ':' in a.ac_policy else 3):
                    self.stop_run('charger away too long')
            hot = (cpu >= a.cpu_max) or (isinstance(g.get('gpu_c'), int) and g['gpu_c'] >= a.gpu_max)
            state['hot_since'] = (state['hot_since'] or now) if hot else None
            if state['hot_since'] and now - state['hot_since'] >= 10:
                self.stop_run(f'temperature limit for 10 s: CPU {cpu} C, GPU {g.get("gpu_c")} C')
            if cpu >= a.cpu_max + 4 or (isinstance(g.get('gpu_c'), int) and g['gpu_c'] >= a.gpu_max + 5):
                self.stop_run(f'temperature far over the limit: CPU {cpu} C, GPU {g.get("gpu_c")} C')
            state['low_since'] = (state['low_since'] or now) if ram < a.ram_min_mib else None
            if state['low_since'] and now - state['low_since'] >= 20:
                self.stop_run(f'free RAM under {a.ram_min_mib} MiB for 20 s ({ram} MiB)')
            if now - self.t0 >= deadline:
                self.stop_run(f'timeout')

        last = 0.0
        while self.proc.poll() is None:
            tick()
            if self.abort.is_set():
                break
            time.sleep(0.5)
        for _ in range(60):                      # the watchdog keeps sampling while the process ends
            if self.proc.poll() is not None:
                break
            time.sleep(0.5)
        if self.proc.poll() is None:
            kill_tree(self.proc.pid, self.a.exe)
            self.proc.wait(30)
        kill_tree(self.proc.pid, self.a.exe)   # the tracer's child, if the engine outlived its parent
        mon.close()
        fo.close()
        fe.close()
        r['exit'] = self.proc.returncode
        r['wall_s'] = round(time.time() - self.t0, 1)
        r['charger_changes'] = state['flaps']
        self.step(f'[{mode}] engine ended with exit code {self.proc.returncode} after {r["wall_s"]} s')
        if rows:
            nums = lambda k: [x[k] for x in rows if isinstance(x[k], (int, float))]
            r['max_cpu_c'] = max(nums(2) or [0])
            r['max_gpu_c'] = max(nums(5) or [0])
            r['max_gpu_w'] = max(nums(6) or [0])
            r['min_ram_free_mib'] = min(nums(11) or [0])
            sm = nums(8)
            r['sm_mhz_min'] = min(sm) if sm else None
            r['sm_mhz_median'] = sorted(sm)[len(sm) // 2] if sm else None
            lw = nums(7)
            r['limit_w_range'] = [min(lw), max(lw)] if lw else None
        log = self.out / f'{tag}.log'
        if log.exists():
            txt = log.read_bytes().decode('utf-8', 'replace')
            m = re.findall(r'^decode-stats .*$', txt, re.M)
            r['decode_stats'] = m[-1][:400] if m else ''
            m2 = re.findall(r'^prompt .*$', txt, re.M)
            r['engine_summary'] = m2[-1][:300] if m2 else ''
            m3 = re.findall(r'^decode-window .*$', txt, re.M)
            r['last_decode_windows'] = [x[:200] for x in m3[-3:]]
            r['last_log_lines'] = [l[:200] for l in txt.splitlines()[-4:]]
        if mode == 'nsys' and not self.abort.is_set():
            rep = self.out / f'{tag}.nsys-rep'
            if rep.exists():
                self.step(f'[nsys] trace size {rep.stat().st_size / 1e6:.0f} MB; exporting to SQLite')
                e = subprocess.run([NSYS, 'export', '--type', 'sqlite', '--force-overwrite', 'true', '-o', str(self.out / f'{tag}.sqlite'), str(rep)],
                                   capture_output=True, text=True, timeout=900)
                r['nsys_export_exit'] = e.returncode
            else:
                self.step('[nsys] no trace file was written')
                r['nsys_export_exit'] = -1

    def run(self):
        a = self.a
        for p in (pathlib.Path(a.model), pathlib.Path(a.tokens), pathlib.Path(a.exe)):
            if not p.exists():
                raise SystemExit(f'missing: {p}')
        code, st = ps(LOCK, '-Action', 'status')
        self.step('lock: ' + st.replace('\n', ' | '))
        eng = engines()
        if len(eng) > 1 or (eng and not a.keep_server and 'PolyStrata-deploy' not in eng[0]):
            self.step(f'stop: another engine is running: {eng}')
            return 3
        if not a.keep_server and not eng and 'LOCK free' not in st and 'owner=main' not in st:
            self.step('stop: the GPU lock belongs to someone else')
            return 3
        args, env = self.command(a.modes[0], a.tag)
        self.step('engine arguments: ' + ' '.join(args[1:])[:700])
        self.step(f'nvml: {"ok" if self.gpu.ok else "not available"}; charger policy {a.ac_policy}; limits: CPU {a.cpu_max} C, GPU {a.gpu_max} C, '
                  f'free RAM {a.ram_min_mib} MiB; modes: {a.modes}')
        if a.dry_run:
            self.step('dry run: nothing started')
            return 0
        server_stopped = False
        start_all = time.time()
        try:
            if not a.keep_server:
                code, o = ps(DEPLOY + r'\stop.ps1')
                server_stopped = True
                self.step('server stopped: ' + ' | '.join(l for l in o.splitlines() if l.strip())[-260:])
                for _ in range(30):
                    if not engines():
                        break
                    time.sleep(1)
            minutes = int(min(24, a.timeout_min + 2))
            code, o = ps(LOCK, '-Action', 'acquire', '-Owner', OWNER, '-Purpose', 'v3speed ' + a.tag, '-Minutes', str(minutes), '-Port', '8092')
            self.step(f'lock acquire: {o}')
            if code != 0:
                raise RuntimeError('GPU lock not granted: ' + o)
            for i, mode in enumerate(a.modes):
                if self.abort.is_set():
                    break
                left = a.timeout_min * 60 - (time.time() - start_all)
                if i and left < 60:
                    self.step('no time left in the lease for the next mode')
                    break
                self.one(mode, (time.time() - start_all) + max(60, left))
                if mode == 'plain' and (self.res['runs'][mode].get('exit') not in (0, None)):
                    self.step('the plain run did not end well; the other modes are skipped')
                    break
        except Exception as e:
            self.res['error'] = repr(e)
            self.step('error: ' + repr(e))
            if self.proc and self.proc.poll() is None:
                kill_tree(self.proc.pid, self.a.exe)
        finally:
            try:
                kill_tree(-1, self.a.exe)   # no engine of this executable may hold the GPU when the lock goes
                left = engines()
                force = ['-Force'] if left else []
                if left:
                    self.step('engines still alive before the release: ' + str(left))
                code, o = ps(LOCK, '-Action', 'release', '-Owner', OWNER, *force)
                self.step('lock release: ' + o)
            except Exception as e:
                self.step('lock release failed: ' + repr(e))
            if server_stopped:
                try:
                    code, o = ps(DEPLOY + r'\start.ps1', timeout=240)
                    self.step('server start: ' + ' | '.join(l for l in o.splitlines() if l.strip())[-300:])
                    h = server_health()
                    if not h and 'GPU_LOCK_BUSY' in o:   # an engine of another folder held the card: say so, try once more
                        self.step('the server could not take the GPU: ' + str(engines()))
                        time.sleep(5)
                        code, o = ps(DEPLOY + r'\start.ps1', timeout=240)
                        h = server_health()
                    self.step('server health: ' + (h if h else 'NOT LOADED'))
                    self.res['server_restored'] = bool(h)
                except Exception as e:
                    self.step('server restart failed: ' + repr(e))
                    self.res['server_restored'] = False
            self.res['ended'] = time.strftime('%Y-%m-%d %H:%M:%S')
            (self.out / f'{a.tag}.result.json').write_text(json.dumps(self.res, indent=1))
            brief = {m: {k: r.get(k) for k in ('exit', 'wall_s', 'decode_stats', 'last_decode_windows', 'charger_changes', 'max_cpu_c', 'max_gpu_c',
                                                 'max_gpu_w', 'limit_w_range', 'sm_mhz_min', 'sm_mhz_median', 'min_ram_free_mib', 'nsys_export_exit')}
                     for m, r in self.res['runs'].items()}
            self.step('RESULT ' + json.dumps({'abort': self.res['abort'], 'error': self.res.get('error'), 'server_restored': self.res.get('server_restored'), 'runs': brief}))
        return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag', required=True)
    ap.add_argument('--model', required=True)
    ap.add_argument('--tokens', required=True)
    ap.add_argument('--max-new', type=int, required=True)
    ap.add_argument('--exe', default=r'D:\PolyStrata-v3\engine\build-v3\strata-poly.exe')
    ap.add_argument('--out-dir', default=r'D:\perf500k-v3\runs')
    ap.add_argument('--modes', default='plain')
    ap.add_argument('--timeout-min', type=float, default=20)
    ap.add_argument('--ac-policy', default='abort')
    ap.add_argument('--cpu-max', type=int, default=88)   # the owner's fan guard calls 88 C critical
    ap.add_argument('--gpu-max', type=int, default=83)
    ap.add_argument('--ram-min-mib', type=int, default=1536)
    ap.add_argument('--threads', type=int, default=11)
    ap.add_argument('--no-zha', action='store_true')
    ap.add_argument('--profile', default='')
    ap.add_argument('--extra', action='append', default=[])
    ap.add_argument('--env', action='append', default=[])
    ap.add_argument('--keep-server', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    a.modes = [m.strip() for m in a.modes.split(',') if m.strip()]
    sys.exit(Runner(a).run())


if __name__ == '__main__':
    main()

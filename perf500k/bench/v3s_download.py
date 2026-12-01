"""v3s_download.py - download one large file from Hugging Face in parallel, resumable parts, checked by SHA-256.

Each part is fetched with curl.exe range requests into its own file and moved into its place in the destination as
soon as it is complete (so the disk never holds two copies).  A broken transfer is resumed from the last whole
megabyte.  At the end the destination's size and SHA-256 are compared with the publisher's values; only then is it
renamed to its final name.

Usage: python v3s_download.py <url> <dest.gguf> <sha256> <size_bytes> <work dir> [parts]
Progress: one line every 15 s in <work dir>\\progress.txt; DONE or FAILED in <work dir>\\status.txt.
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

CHUNK = 64 << 20
MB = 1 << 20


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb', buffering=0) as fh:
        while True:
            b = fh.read(CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


class Downloader:
    def __init__(self, url, dest, want_sha, size, work, parts):
        self.url, self.dest, self.want, self.size = url, pathlib.Path(dest), want_sha.lower(), size
        self.work = pathlib.Path(work)
        self.parts = parts
        self.lock = threading.Lock()
        self.done = {}                  # part index -> bytes moved into place
        self.t0 = time.time()

    def fetch(self, i, a, b):
        part = self.work / f'part{i}'
        want = b - a
        for attempt in range(1, 200):
            have = part.stat().st_size if part.exists() else 0
            if have >= want:
                self.place(i, a, part, b)
                return True
            if have:
                with open(part, 'r+b') as fh:      # the last partial megabyte is fetched again
                    fh.truncate(max(0, have - MB))
                have = max(0, have - MB)
            tmp = self.work / f'part{i}.tmp'
            if tmp.exists():
                tmp.unlink()
            r = subprocess.run(['curl.exe', '-sL', '--retry', '3', '--retry-delay', '3', '--retry-all-errors', '--connect-timeout', '30',
                                '--speed-limit', '20000', '--speed-time', '60', '-r', f'{a + have}-{b - 1}', '-o', str(tmp), self.url],
                               capture_output=True)
            got = tmp.stat().st_size if tmp.exists() else 0
            if got:
                with open(part, 'ab') as out, open(tmp, 'rb') as inp:
                    shutil.copyfileobj(inp, out, 1 << 20)
                tmp.unlink()
            with self.lock:
                self.done[i] = min(want, have + got)
            if r.returncode != 0 or not got:
                with open(self.work / 'events.txt', 'a') as fh:
                    fh.write(f'{time.strftime("%H:%M:%S")} part{i} attempt {attempt}: curl exit {r.returncode}, got {got} bytes\n')
                time.sleep(3)
        return False

    def place(self, i, a, part, b):
        with self.lock, open(self.dest, 'r+b') as out, open(part, 'rb') as inp:
            out.seek(a)
            shutil.copyfileobj(inp, out, CHUNK)
            out.flush()
            os.fsync(out.fileno())
            self.done[i] = b - a
        part.unlink()

    def progress(self):
        last = 0.0
        prev = (time.time(), 0)
        while not self.stop.is_set():
            time.sleep(1)
            now = time.time()
            if now - last < 15:
                continue
            last = now
            got = sum(self.done.values())
            rate = (got - prev[1]) / (now - prev[0]) / 1e6 if now > prev[0] else 0
            prev = (now, got)
            left = (self.size - got) / (rate * 1e6) if rate > 0 else float('inf')
            with open(self.work / 'progress.txt', 'a') as fh:
                fh.write(f'{time.strftime("%H:%M:%S")} {got / 1e9:.2f} of {self.size / 1e9:.2f} GB, {rate:.2f} MB/s, '
                         f'about {left / 60:.0f} min left\n')

    def run(self):
        self.work.mkdir(parents=True, exist_ok=True)
        self.stop = threading.Event()
        if not self.dest.exists() or self.dest.stat().st_size != self.size:
            with open(self.dest, 'wb') as fh:       # the whole file, in place from the start
                fh.truncate(self.size)
        free = shutil.disk_usage(self.work.anchor).free
        with open(self.work / 'progress.txt', 'a') as fh:
            fh.write(f'{time.strftime("%H:%M:%S")} start: {self.parts} parts, {self.size / 1e9:.2f} GB, {free / 1e9:.1f} GB free\n')
        th = threading.Thread(target=self.progress, daemon=True)
        th.start()
        step = (self.size + self.parts - 1) // self.parts
        ranges = []
        a = 0
        i = 0
        while a < self.size:
            b = min(self.size, a + step)
            ranges.append((i, a, b))
            a = b
            i += 1
        with ThreadPoolExecutor(self.parts) as ex:
            ok = list(ex.map(lambda r: self.fetch(*r), ranges))
        self.stop.set()
        got = sum(self.done.values())
        if not all(ok) or got != self.size:
            self.fail(f'parts incomplete: {got} of {self.size} bytes')
            return 1
        with open(self.work / 'progress.txt', 'a') as fh:
            fh.write(f'{time.strftime("%H:%M:%S")} all parts in place after {(time.time() - self.t0) / 60:.1f} min; hashing\n')
        h = sha256(self.dest)
        if h != self.want:
            self.fail(f'sha256 {h} is not the publisher\'s {self.want}')
            return 1
        self.dest.rename(self.final)
        (self.work / 'status.txt').write_text('DONE\n')
        with open(self.work / 'progress.txt', 'a') as fh:
            fh.write(f'{time.strftime("%H:%M:%S")} DONE: {self.final} sha256 {h}\n')
        return 0

    def fail(self, why):
        (self.work / 'status.txt').write_text('FAILED: ' + why + '\n')
        with open(self.work / 'progress.txt', 'a') as fh:
            fh.write(f'{time.strftime("%H:%M:%S")} FAILED: {why}\n')


def main():
    url, dest, sha, size, work = sys.argv[1:6]
    parts = int(sys.argv[6]) if len(sys.argv) > 6 else 4
    d = Downloader(url, dest + '.part', sha, int(size), work, parts)
    d.final = dest
    sys.exit(d.run())


if __name__ == '__main__':
    main()

"""v3s_fixture.py - a test copy of the owner's v3 file with its junk pages set to zero. Read-only for the original.

The test copy is used only to run the engine while the real file waits for its repair: the junk pages are the
pages v3s_pages.py marked, so the copy has no NaN in its float tensors and the engine runs. Its text is nonsense
in the damaged layers; it is good for kernel traces and for "same tokens before and after a patch" tests.

Usage: python v3s_fixture.py <original.gguf> <pages.json> <test copy.gguf>
"""
import json
import pathlib
import sys
import time

PAGE = 4096
CHUNK = 64 << 20


def main():
    src, pages_json, dst = sys.argv[1:4]
    junk = sorted(json.load(open(pages_json))['junk_list'])
    junkset = set(junk)
    size = pathlib.Path(src).stat().st_size
    free = shutil_free(dst)
    if free < size + (1 << 30):
        raise SystemExit(f'not enough free space: {free / 1e9:.1f} GB free, {size / 1e9:.2f} GB needed')
    t0 = time.time()
    zero = bytes(PAGE)
    n_zero = 0
    with open(src, 'rb', buffering=0) as inp, open(dst, 'wb') as out:
        pos = 0
        while True:
            data = inp.read(CHUNK)
            if not data:
                break
            if any((p * PAGE) // CHUNK == pos // CHUNK for p in junk if pos <= p * PAGE < pos + len(data)):
                b = bytearray(data)
                for p in junk:
                    off = p * PAGE - pos
                    if 0 <= off <= len(b) - PAGE:
                        b[off:off + PAGE] = zero
                        n_zero += 1
                data = bytes(b)
            out.write(data)
            pos += len(data)
        out.flush()
        import os
        os.fsync(out.fileno())
    print(f'test copy written: {dst}, {size} bytes in {time.time() - t0:.0f} s; junk pages set to zero: {n_zero} of {len(junk)}')


def shutil_free(path):
    import shutil
    return shutil.disk_usage(pathlib.Path(path).anchor).free


if __name__ == '__main__':
    main()

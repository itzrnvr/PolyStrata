#!/usr/bin/env python3
"""patch4c_tap_alloc.py - allocate the oracle's tap buffer from the device allocator.

fbuf() hands out the architecture's scratch arena, which does not exist yet when load_geometry() runs, so
the buffer was never allocated and no file was written.  dmalloc() is a plain device allocation, freed with
the rest at teardown.
"""
import pathlib, sys

OLD = """    oracle_tap_ = fbuf(2 * n_embd_);
    if (!oracle_tap_) return;
    oracle_tap_file_ = std::fopen(path, "wb");
    if (!oracle_tap_file_) { oracle_tap_ = nullptr; return; }
"""
NEW = """    oracle_tap_ = (float*) dmalloc((size_t) 2 * n_embd_ * sizeof(float), "the oracle taps");
    oracle_tap_file_ = std::fopen(path, "wb");
    if (!oracle_tap_file_) { oracle_tap_ = nullptr; return; }
    std::fprintf(stderr, "strata-poly: the oracle's taps: %s (%d floats a tap)\\n", path, n_embd_);
"""

def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    check = '--check' in sys.argv
    if not args:
        print('usage: patch4c_tap_alloc.py <inkling2.cpp> [--check]', file=sys.stderr)
        return 2
    p = pathlib.Path(args[0])
    raw = p.read_bytes()
    crlf = b'\r\n' in raw
    text = raw.decode('utf-8').replace('\r\n', '\n')
    if text.count(OLD) != 1:
        print('anchor not found', file=sys.stderr)
        return 1
    text = text.replace(OLD, NEW)
    if check:
        print('would patch cleanly:', p.name)
        return 0
    out = text.replace('\n', '\r\n') if crlf else text
    p.write_bytes(out.encode('utf-8'))
    print(f'patched {p.name} (crlf={crlf})')
    return 0

if __name__ == '__main__':
    sys.exit(main())

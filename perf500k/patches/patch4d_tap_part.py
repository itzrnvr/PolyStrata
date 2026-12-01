#!/usr/bin/env python3
"""patch4d_tap_part.py - capture the taps on the executed path.

head_part() is called with part 1 only to RECORD it into a graph (part 3 is the one that executes), so the
capture never fired and the dumped taps were all zeros.  The drafter's own tap capture uses (part & 1): parts
1 and 3 write the same rows, so capturing on both is safe.
"""
import pathlib, sys

OLD = """    if (oracle_tap_ && n == 1 && part == 1 && !loopcd_ref_running_) {"""
NEW = """    if (oracle_tap_ && n == 1 && (part & 1) && !loopcd_ref_running_) {"""

def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    check = '--check' in sys.argv
    if not args:
        print('usage: patch4d_tap_part.py <inkling2.cpp> [--check]', file=sys.stderr)
        return 2
    p = pathlib.Path(args[0])
    raw = p.read_bytes(); crlf = b'\r\n' in raw
    text = raw.decode('utf-8').replace('\r\n', '\n')
    if text.count(OLD) != 1:
        print('anchor not found', file=sys.stderr); return 1
    text = text.replace(OLD, NEW)
    if check:
        print('would patch cleanly:', p.name); return 0
    out = text.replace('\n', '\r\n') if crlf else text
    p.write_bytes(out.encode('utf-8'))
    print(f'patched {p.name} (crlf={crlf})')
    return 0

if __name__ == '__main__':
    sys.exit(main())

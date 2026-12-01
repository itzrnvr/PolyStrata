#!/usr/bin/env python3
"""patch4b_public_tap.py - move Engine::oracle_tap_dump() into the public section.

The first cut of patch 4 put the virtual next to begin_pass(), which is protected, so main.cpp could
not call it.  This moves the declaration to the public section, next to stats().
"""
import pathlib, sys

OLD = """    virtual void begin_pass() {}
    /// The routing oracle's taps (STRATA_ORACLE_TAP): the hidden states a predictor reads, written once
    /// a token.  The architectures with the taps answer; the others do nothing.
    virtual void oracle_tap_dump() {}
"""
NEW = """    virtual void begin_pass() {}
"""
ADD_OLD = """    const Stats& stats() const;
"""
ADD_NEW = """    const Stats& stats() const;
    /// The routing oracle's taps (STRATA_ORACLE_TAP): the hidden states a predictor reads, written once
    /// a token.  The architectures with the taps answer; the others do nothing.
    virtual void oracle_tap_dump() {}
"""

def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    check = '--check' in sys.argv
    if not args:
        print('usage: patch4b_public_tap.py <engine.hpp> [--check]', file=sys.stderr)
        return 2
    p = pathlib.Path(args[0])
    raw = p.read_bytes()
    crlf = b'\r\n' in raw
    text = raw.decode('utf-8').replace('\r\n', '\n')
    if text.count(OLD) != 1 or text.count(ADD_OLD) != 1:
        print('anchors not found', file=sys.stderr)
        return 1
    text = text.replace(OLD, NEW).replace(ADD_OLD, ADD_NEW)
    if check:
        print('would patch cleanly:', p.name)
        return 0
    out = text.replace('\n', '\r\n') if crlf else text
    p.write_bytes(out.encode('utf-8'))
    print(f'patched {p.name} (crlf={crlf})')
    return 0

if __name__ == '__main__':
    sys.exit(main())

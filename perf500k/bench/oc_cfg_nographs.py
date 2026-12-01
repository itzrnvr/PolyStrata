#!/usr/bin/env python3
"""oc_cfg_nographs.py - add --no-graphs to the live server's engine arguments (30 Nov 2026).

CUDA graphs are banned on this PC. The server builds the engine command line from config\release.json.
A backup copy is written next to the file before anything changes. Idempotent.
Usage: python oc_cfg_nographs.py <path to release.json>
"""
import datetime
import json
import pathlib
import shutil
import sys


def main(path):
    p = pathlib.Path(path)
    raw = p.read_bytes()
    text = raw.decode('utf-8-sig')
    eol = '\r\n' if '\r\n' in text else '\n'
    cfg = json.loads(text)
    for key in ('args', 'args_written'):
        lst = cfg.get(key)
        if not isinstance(lst, list):
            raise SystemExit(f'{key}: not a list; nothing written')
        if '--no-graphs' not in lst:
            lst.append('--no-graphs')
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    bak = p.with_name(p.name + '.bak-' + stamp + '-before-nographs')
    shutil.copy2(p, bak)
    out = json.dumps(cfg, indent=2, ensure_ascii=False)
    p.write_bytes((out + eol).replace('\n', eol).encode('utf-8'))
    chk = json.loads(p.read_bytes().decode('utf-8'))
    print('backup:', bak.name)
    print('args end:', chk['args'][-3:])
    print('args_written end:', chk['args_written'][-3:])
    print('json ok, keys:', len(chk))
    return 0


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sys.exit(main(sys.argv[1]))

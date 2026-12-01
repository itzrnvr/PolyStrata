#!/usr/bin/env python3
"""patch5_no_cuda_graphs.py - CUDA graphs off by default (30 Nov 2026).

The owner's rule for this PC: CUDA graphs are banned. On this machine they destabilise the system into a hard
crash or reboot, so they must not be used or turned on as an optimisation.

The engine's default was to record a layer's launches once as a CUDA graph and replay it. This patch changes:
  engine.hpp : Options::graphs defaults to false (with the reason in a comment)
  main.cpp   : the help text names --graphs as an opt-in that is banned here; --no-graphs stays and is the default
               --graphs is parsed as the opt-in

Line based, idempotent, keeps each file's line endings and encoding.
Usage: python patch5_no_cuda_graphs.py <poly source folder with engine.hpp and main.cpp>
"""
import pathlib
import sys

MARK_HPP_NEW = 'bool graphs = false;'
MARK_HPP_OLD = 'bool graphs = true;'
MARK_HLP = '--graphs               BANNED'
MARK_ARG = 'else if (a == "--graphs") o.graphs = true;'

HPP_NEW = [
    '    // CUDA graphs are banned on this machine (default changed 30 Nov 2026): here they destabilise the system into a',
    '    // hard crash or reboot.  Do not turn them on as an optimisation; see AGENTS.md, section "CUDA graphs".',
    '    bool graphs = false;          ///< off by default; --graphs opts in: a token\'s fixed launches are recorded once, a CUDA graph a layer, and replayed',
]
HLP_NEW = [
    '                 "  --graphs               BANNED on this machine: record a layer\'s launches once as a CUDA graph and replay\\n"',
    '                 "                         them. Off by default since 30 Nov 2026: the graphs destabilise this PC into a hard\\n"',
    '                 "                         crash or reboot (AGENTS.md, section CUDA graphs). --no-graphs is accepted and is\\n"',
    '                 "                         the default.\\n"',
]
ARG_NEW = [
    '        else if (a == "--no-graphs") o.graphs = false;',
    '        else if (a == "--graphs") o.graphs = true;   // opt-in; banned on this machine, see the help text',
]


def load(path):
    raw = pathlib.Path(path).read_bytes()
    text = raw.decode('utf-8')
    eol = '\r\n' if '\r\n' in text else '\n'
    return text, eol


def save(path, text, eol):
    pathlib.Path(path).write_bytes(text.replace('\r\n', '\n').replace('\n', eol).encode('utf-8'))


def replace_lines(text, find, count, new_lines, label):
    """Replace `count` consecutive lines, starting at the single line that contains `find`."""
    lines = text.replace('\r\n', '\n').split('\n')
    hits = [i for i, l in enumerate(lines) if find in l]
    if len(hits) != 1:
        raise SystemExit(f'{label}: expected exactly one line containing {find!r}, found {len(hits)}; nothing written')
    i = hits[0]
    lines[i:i + count] = new_lines
    return '\n'.join(lines)


def main(folder):
    folder = pathlib.Path(folder)
    done = []

    hpp = folder / 'engine.hpp'
    text, eol = load(hpp)
    if MARK_HPP_NEW in text and MARK_HPP_OLD not in text:
        print('engine.hpp: already patched')
    else:
        save(hpp, replace_lines(text, MARK_HPP_OLD, 1, HPP_NEW, 'engine.hpp'), eol)
        print('engine.hpp: patched (graphs default false)')
    done.append(hpp.name)

    cpp = folder / 'main.cpp'
    text, eol = load(cpp)
    if MARK_HLP in text and MARK_ARG in text:
        print('main.cpp: already patched')
    else:
        if MARK_HLP not in text:
            text = replace_lines(text, '"  --no-graphs ', 2, HLP_NEW, 'main.cpp help')
        if MARK_ARG not in text:
            text = replace_lines(text, 'else if (a == "--no-graphs") o.graphs = false;', 1, ARG_NEW, 'main.cpp argument')
        save(cpp, text, eol)
        print('main.cpp: patched (help text and --graphs)')
    done.append(cpp.name)
    return 0


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sys.exit(main(sys.argv[1]))

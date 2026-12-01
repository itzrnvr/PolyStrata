"""v3s_check_model.py - compare two GGUF models of the same architecture. Read-only, CPU only.

Reports: whether the metadata and the tensor list agree, and which groups of tensors hold the same bytes (SHA-256 of
each group) and which differ.  The groups say what a new revision changed; for a sparse-attention index built from
one file, the group of the attention weights says whether it still fits the other.

Usage: python v3s_check_model.py <new.gguf> <reference.gguf> [out.json]
"""
import collections
import datetime
import hashlib
import json
import pathlib
import sys

sys.path.insert(0, r'D:\perf500k\tools')
from gguf_reader import GGUFFile  # noqa: E402

CHUNK = 64 << 20


def group_of(name):
    if name.startswith('blk.'):
        tail = name.split('.', 2)[2] if name.count('.') >= 2 else ''
        if tail.startswith('ffn_gate_up_exps') or tail.startswith('ffn_down_exps'):
            return 'experts (gate, up, down)'
        if tail.startswith('ffn_gate_inp') or tail.startswith('exp_probs'):
            return 'routers'
        if tail.startswith('loop_'):
            return 'loop controllers'
        if tail.startswith('ffn_'):
            return 'ffn mix and convolution'
        if tail.startswith('attn_'):
            return 'attention weights'
        return 'other block tensors'
    if name.startswith('token_embd'):
        return 'token embedding'
    if name.startswith('output'):
        return 'output head'
    return 'other'


def digest(fh, start, nbytes):
    h = hashlib.sha256()
    fh.seek(start)
    left = nbytes
    while left > 0:
        b = fh.read(min(CHUNK, left))
        if not b:
            break
        h.update(b)
        left -= len(b)
    return h.hexdigest()


def main():
    new_path, ref_path = sys.argv[1], sys.argv[2]
    out_path = sys.argv[3] if len(sys.argv) > 3 else None
    new = GGUFFile(pathlib.Path(new_path))
    ref = GGUFFile(pathlib.Path(ref_path))
    print(f'new: {pathlib.Path(new_path).name}  {new._size} bytes')
    print(f'reference: {ref_path}')
    mn, mr = new.metadata, ref.metadata
    keys = sorted(set(mn) | set(mr))
    diff_keys = [k for k in keys if mn.get(k) != mr.get(k) and 'tokenizer.ggml.tokens' not in k and 'merges' not in k and 'token_type' not in k]
    print(f'metadata keys: {len(mn)} and {len(mr)}; keys whose value differs (token lists left out): {diff_keys}')
    tn = {t.name: (t.type_name, list(t.shape)) for t in new.tensors}
    tr = {t.name: (t.type_name, list(t.shape)) for t in ref.tensors}
    same_list = tn == tr
    print(f'tensors: {len(tn)} and {len(tr)}; same names, types and shapes: {same_list}')
    if not same_list:
        only_new = sorted(set(tn) - set(tr))[:8]
        only_ref = sorted(set(tr) - set(tn))[:8]
        changed = sorted(n for n in set(tn) & set(tr) if tn[n] != tr[n])[:8]
        print(f'  only in new: {only_new}; only in reference: {only_ref}; changed type or shape: {changed}')
    # the bytes, group by group, per tensor; hashed per group over the tensors' hashes in name order
    groups_new = collections.defaultdict(dict)
    groups_ref = collections.defaultdict(dict)
    with open(new_path, 'rb', buffering=0) as fn, open(ref_path, 'rb', buffering=0) as fr:
        for t in new.tensors:
            groups_new[group_of(t.name)][t.name] = digest(fn, new.data_start + t.offset, t.expected_bytes())
        for t in ref.tensors:
            groups_ref[group_of(t.name)][t.name] = digest(fr, ref.data_start + t.offset, t.expected_bytes())
    res = {'new': new_path, 'reference': ref_path, 'time': datetime.datetime.now().isoformat(timespec='seconds'), 'groups': {}}
    print('group                              tensors   same bytes   differ   bytes')
    for g in sorted(set(groups_new) | set(groups_ref)):
        a, b = groups_new.get(g, {}), groups_ref.get(g, {})
        same = sum(1 for n in a if b.get(n) == a[n])
        nb = sum(new.data_start and t.expected_bytes() for t in new.tensors if group_of(t.name) == g)
        res['groups'][g] = {'tensors': len(a), 'same': same, 'differ': len(a) - same, 'bytes': nb}
        print(f'{g:34s} {len(a):5d}   {same:9d}   {len(a) - same:6d}   {nb / 1e9:6.2f} GB')
        if g == 'attention weights' and len(a) - same:
            names = sorted(n for n in a if b.get(n) != a[n])
            res['attention_differ'] = names
            print(f'   attention tensors that differ: {len(names)} of {len(a)}; first: {names[:6]}')
    # which layers' experts changed
    lay_same, lay_diff = [], []
    for il in range(24):
        names = [n for n in groups_new.get('experts (gate, up, down)', {}) if n.startswith(f'blk.{il}.')]
        if names:
            (lay_same if all(groups_ref['experts (gate, up, down)'].get(n) == groups_new['experts (gate, up, down)'][n] for n in names) else lay_diff).append(il)
    res['expert_layers_same'] = lay_same
    res['expert_layers_differ'] = lay_diff
    print(f'experts: layers whose experts are identical: {lay_same}; layers whose experts differ: {lay_diff}')
    if out_path:
        pathlib.Path(out_path).write_text(json.dumps(res, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())

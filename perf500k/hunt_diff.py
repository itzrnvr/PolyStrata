import base64, subprocess, sys, hashlib
URL = "https://huggingface.co/nokeepai/Inkling-2-Mini-Unbound-GGUF/resolve/main/Inkling-2-Mini-Unbound-v3-IQ3_M.gguf"
LOCAL = r"D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf"
SIZE = 13258938528
BLK = 65536
def local_blk(off, n=BLK):
    ps = f"$f=[IO.File]::OpenRead('{LOCAL}'); $f.Seek({off},'Begin')|Out-Null; $b=New-Object byte[] {n}; $r=$f.Read($b,0,{n}); $f.Close(); [Console]::Out.Write([Convert]::ToBase64String($b,0,$r))"
    enc = base64.b64encode(ps.encode('utf-16le')).decode()
    out = subprocess.run(['ssh','-T','-o','BatchMode=yes','winpc','powershell','-NoProfile','-NonInteractive','-EncodedCommand',enc],
                         capture_output=True)
    return base64.b64decode(out.stdout.strip())
def pub_blk(off, n=BLK):
    out = subprocess.run(['curl','-sL','--max-time','120','-r',f'{off}-{off+n-1}',URL], capture_output=True)
    return out.stdout
def differs(off):
    a, b = local_blk(off), pub_blk(off)
    if len(a) != BLK or len(b) != BLK: return None
    return a != b
lo, hi = 0, SIZE - BLK
# first check the very start and end
print('head differs:', differs(0), ' tail differs:', differs(SIZE-BLK), flush=True)
while lo < hi:
    mid = ((lo + hi) // 2 // BLK) * BLK
    if mid == lo: break
    d = differs(mid)
    if d is None: print('fetch problem at', mid); break
    print(f'  probe {mid}: {"DIFF" if d else "same"}', flush=True)
    if d: hi = mid
    else: lo = mid + BLK
print('FIRST DIFFERING BLOCK at offset', lo, flush=True)
# characterize: compare a 16 MiB window from there
off = lo
n = 16*1024*1024
a = local_blk(off, n); b = pub_blk(off, n)
if len(a) == n and len(b) == n:
    nd = sum(1 for x, y in zip(a, b) if x != y)
    print(f'window at {off}: {nd} of {n} bytes differ ({100.0*nd/n:.2f}%)', flush=True)
    runs = []
    prev = None
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            if prev is None or i - prev > 4096: runs.append([i, i])
            else: runs[-1][1] = i
            prev = i
    print('differing runs (relative to window):', runs[:12], '...' if len(runs) > 12 else '', flush=True)
else:
    print('window fetch failed', len(a), len(b))

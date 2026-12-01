import base64, subprocess, hashlib, pathlib
URL = "https://huggingface.co/nokeepai/Inkling-2-Mini-Unbound-GGUF/resolve/main/Inkling-2-Mini-Unbound-v3-IQ3_M.gguf"
LOCAL = r"D:\models\inkling-unbound\Inkling-2-Mini-Unbound-v3-IQ3_M.gguf"
BLK = 65536
START, END = 50, 70   # blocks to check
off0, off1 = START*BLK, END*BLK - 1
pub = subprocess.run(['curl','-sL','--max-time','180','-r',f'{off0}-{off1}',URL], capture_output=True).stdout
print(f'published bytes for [{off0},{off1+1}]: {len(pub)}')
def local_blk(off, n):
    ps = f"$f=[IO.File]::OpenRead('{LOCAL}'); $f.Seek({off},'Begin')|Out-Null; $b=New-Object byte[] {n}; $r=$f.Read($b,0,{n}); $f.Close(); [Console]::Out.Write([Convert]::ToBase64String($b,0,$r))"
    enc = base64.b64encode(ps.encode('utf-16le')).decode()
    out = subprocess.run(['ssh','-T','-o','BatchMode=yes','winpc','powershell','-NoProfile','-NonInteractive','-EncodedCommand',enc], capture_output=True)
    return base64.b64decode(out.stdout.strip())
bad = []
for i in range(START, END):
    a = local_blk(i*BLK, BLK)
    b = pub[(i-START)*BLK:(i-START+1)*BLK]
    if a != b:
        bad.append(i)
        print(f'  block {i} (offset {i*BLK}) DIFFERS from the published file')
if not bad:
    print('no differing blocks in this window')
else:
    lo, hi = min(bad), max(bad)+1
    print(f'corrupt blocks {lo}..{hi-1} -> bytes [{lo*BLK}, {hi*BLK})')
    payload = pub[(lo-START)*BLK:(hi-START)*BLK]
    pathlib.Path('/tmp/poly-500k.fXqcjm/perf500k/traces/repair-payload.bin').write_bytes(payload)
    print('payload bytes staged:', len(payload))

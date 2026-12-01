#!/usr/bin/env python3
import csv, struct, sys, collections, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent / 'oracle'))
import numpy as np
from i2o2_numpy import Oracle
TAPS, ROUTES, BIAS = sys.argv[1], sys.argv[2], sys.argv[3]
LAYERS=[18,19,20,21,22,23]; NL,NE=6,128; TAU=0.22
raw=pathlib.Path(TAPS).read_bytes(); magic,width,ntaps,_=struct.unpack_from('<4i',raw,0)
off=16; row=8+2*width*4; taps=[]
while off+row<=len(raw):
    pos,=struct.unpack_from('<q',raw,off); v=np.frombuffer(raw,dtype='<f4',count=2*width,offset=off+8)
    taps.append((pos,v[:width].copy(),v[width:].copy())); off+=row
per=collections.defaultdict(lambda: collections.defaultdict(dict))
with open(ROUTES) as f:
    for r in csv.DictReader(f): per[int(r['pos'])][int(r['layer'])][int(r['rank'])]=r
bias12=np.fromfile(BIAS,dtype='<f4').reshape(12,NE)
o=Oracle.load(str(pathlib.Path(__file__).parent/'oracle'/'best_coda_tap01_i8.bin')); o.set_gate_bias(np.ascontiguousarray(bias12[6:12]).reshape(-1))
fp16=lambda x: np.float16(x).astype(np.float32)

# --- are the dumps real hidden states? ---
A=np.stack([t[1] for t in taps]); B=np.stack([t[2] for t in taps])
print('tap0: rms=%.4f std=%.4f min=%.4f max=%.4f  zero frac=%.4f' % (np.sqrt((A**2).mean()), A.std(), A.min(), A.max(), (A==0).mean()))
print('tap1: rms=%.4f std=%.4f min=%.4f max=%.4f  zero frac=%.4f' % (np.sqrt((B**2).mean()), B.std(), B.min(), B.max(), (B==0).mean()))
cos=np.sum(A[:-1]*A[1:],axis=1)/(np.linalg.norm(A[:-1],axis=1)*np.linalg.norm(A[1:],axis=1)+1e-9)
print('tap0 cos(token t, token t+1): mean=%.4f  p10=%.4f' % (cos.mean(), np.percentile(cos,10)))
print('tap0 vs tap1 corr: %.4f' % (np.corrcoef(A.ravel(), B.ravel())[0,1]))

def ids_of(pos):
    out={}
    for li,layer in enumerate(LAYERS):
        rows=per.get(pos,{}).get(layer,{}); out[li]=[int(rows[k]['expert']) for k in sorted(rows)][:8]
    return out
def run(zero_taps=False, hist_only=False):
    last=np.zeros(NL*NE,np.float32); ema=np.zeros(NL*NE,np.float32); prev1=prev2=None
    hit=truth=cand=0; usedhit=used=0
    for pos,t0,t1 in taps:
        if pos not in per: continue
        cur=ids_of(pos)
        if prev2 is not None:
            arr=np.full((NL,8),-1,np.int32)
            for li,ids in prev2.items():
                for k,e in enumerate(ids[:8]): arr[li,k]=e
            last,ema=o.update_hist_from_ids(arr,last,ema)
        if prev1 is not None:
            a1=np.full((NL,8),-1,np.int32)
            for li,ids in prev1.items():
                for k,e in enumerate(ids[:8]): a1[li,k]=e
            cur_pre=o._onehot(a1,NL).astype(np.float32)
        else: cur_pre=np.zeros(NL*NE,np.float32)
        a,b=(t1,t0) if hist_only else (t0,t1)
        if zero_taps: a=np.zeros_like(a); b=np.zeros_like(b)
        x=np.concatenate([fp16(a),fp16(b),last,ema,cur_pre]).astype(np.float32)
        z=o.forward(x)
        pred={(li,e) for li in range(NL) for e in range(NE) if z[li,e]>=TAU}
        cold=set(); us=set()
        for li,layer in enumerate(LAYERS):
            for k,r in per[pos].get(layer,{}).items():
                if r['contributes']!='1': continue
                us.add((li,int(r['expert'])))
                if r['device']=='cpu': cold.add((li,int(r['expert'])))
        hit+=len(pred&cold); truth+=len(cold); cand+=len(pred); usedhit+=len(pred&us); used+=len(us)
        prev2=prev1; prev1=cur
    return hit,truth,cand,usedhit,used
for name,kw in (('real taps',{}),('zero taps (history only)',{'zero_taps':True}),('taps swapped',{'hist_only':True})):
    h,t,c,uh,u=run(**kw)
    print(f'{name:28s} recall(misses)={100.0*h/max(1,t):5.1f}%  recall(all used)={100.0*uh/max(1,u):5.1f}%  cand/tok={c/len(taps):.1f}')
# how concentrated is our routing?  (a predictor should be able to do better than chance)
top=collections.Counter()
for pos,layers in per.items():
    for layer,ranks in layers.items():
        for k,r in ranks.items():
            if r['contributes']=='1': top[(layer,int(r['expert']))]+=1
per_layer=[collections.Counter() for _ in LAYERS]
for (l,e),c in top.items():
    if l in LAYERS: per_layer[LAYERS.index(l)][e]=c
print('\nour routing concentration (per layer 18..23): the top-8 experts of a layer and their share')
for li,layer in enumerate(LAYERS):
    tot=sum(per_layer[li].values()); mc=per_layer[li].most_common(3)
    print(f'  layer {layer}: distinct={len(per_layer[li])}  top3 share={[round(100.0*v/tot,1) for _,v in mc]}  top1 exp={mc[0][0]}')

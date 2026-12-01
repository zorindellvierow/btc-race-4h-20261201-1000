import gzip, json, math
K="/home/hatch/workspace/makefun/btc-race-4h-20261201-1000-kit/extracted/btc-race-4h-20261201-1000-kit"
bars=[json.loads(l) for l in gzip.open(K+"/dataset/bars/CBBTC.ndjson.gz","rt")]
closes=[int(b["c"]) for b in bars]
n=len(closes)
rets=[closes[i]/closes[i-1]-1 for i in range(1,n)]
def autocorr(x, lag):
    m=sum(x)/len(x)
    num=sum((x[i]-m)*(x[i-lag]-m) for i in range(lag,len(x)))
    den=sum((v-m)**2 for v in x)
    return num/den
print("1m ret autocorr lags 1..10 (bps scale irrelevant):")
for lag in range(1,11):
    print(f"  lag {lag}: {autocorr(rets,lag):+.3f}")
# momentum: past k-min return vs next j-min return
def fwdret(i, j): return closes[min(i+j,n-1)]/closes[i]-1
def pastret(i, k): return closes[i]/closes[i-k]-1
for k in (5,10,30,60):
    for j in (5,10,30,60):
        xs=[]; ys=[]
        for i in range(k, n-j):
            xs.append(pastret(i,k)); ys.append(fwdret(i,j))
        mx=sum(xs)/len(xs); my=sum(ys)/len(ys)
        cov=sum((a-mx)*(b-my) for a,b in zip(xs,ys))/len(xs)
        vx=sum((a-mx)**2 for a in xs)/len(xs); vy=sum((b-my)**2 for b in ys)/len(ys)
        print(f"past {k}m -> fwd {j}m: corr {cov/math.sqrt(vx*vy):+.3f}  mean fwd {1e4*my:+.1f}bps")
# quintile test: past 10m return quintiles -> mean next 10m return
k,j=10,10
pairs=[(pastret(i,k), fwdret(i,j)) for i in range(k, n-j)]
pairs.sort()
q=len(pairs)//5
for qi in range(5):
    seg=pairs[qi*q:(qi+1)*q]
    print(f"past10m quintile {qi}: mean past {1e4*sum(p[0] for p in seg)/len(seg):+.1f}bps -> mean next10m {1e4*sum(p[1] for p in seg)/len(seg):+.1f}bps")
# how often do 10m moves exceed 30bps?
for w in (5,10,30,60):
    big=sum(1 for i in range(w,n) if abs(closes[i]/closes[i-w]-1)>0.0030)
    print(f"{w}m moves >30bps: {big}/{n-w} ({100*big/(n-w):.0f}%)")
# per-block momentum: block returns already known; check 60m returns distribution
r60=[closes[i]/closes[i-60]-1 for i in range(60,n)]
print("60m ret: mean bps", 1e4*sum(r60)/len(r60), "std bps", 1e4*(sum((x-sum(r60)/len(r60))**2 for x in r60)/len(r60))**0.5)

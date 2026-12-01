"""Exact-fill backtester replicating sim/bars engine.ts (single asset CBBTC).
Units: cash/notional in micro-USDC (int); prices raw int (price_scale 5);
qty int (qty_scale 8); quote_scale 6. fee 4bps, slippage 2bps.
Fill at next bar open vs o_depth. Flatten at last close vs c_depth.
"""
import gzip, json

KIT="/home/hatch/workspace/makefun/btc-race-4h-20261201-1000-kit/extracted/btc-race-4h-20261201-1000-kit"
FEE_BPS=4; SLIP_BPS=2; MIN_NOTIONAL=100_000_000  # $100
START_CASH=1_000_000_000  # $1000 micro

def load_bars():
    bars=[json.loads(l) for l in gzip.open(KIT+"/dataset/bars/CBBTC.ndjson.gz","rt")]
    for b in bars:
        b["o"]=int(b["o"]); b["c"]=int(b["c"]); b["h"]=int(b["h"]); b["l"]=int(b["l"])
        b["o_depth"]=[int(d) for d in b["o_depth"]]; b["c_depth"]=[int(d) for d in b["c_depth"]]
    return bars

def value_usd(qty, price):
    return qty*price//10**7  # qty*price*10^6/10^13

def run(bars, decide, slip_bps=100, verbose=False):
    """decide(k, bar, state) -> list of orders {side, notional} or {side, qty}.
    state: dict cash, qty, cost, equity, closes list."""
    cash=START_CASH; qty=0; cost=0
    closes=[]
    trades=0; fees=0; rejected=0
    peak=START_CASH; maxdd=0
    equity_hist=[]
    n=len(bars)
    for k in range(n):
        bar=bars[k]
        closes.append(bar["c"])
        # equity at this close
        eq=cash+value_usd(qty, bar["c"])
        equity_hist.append(eq)
        if eq>peak: peak=eq
        dd=(peak-eq)/peak if peak else 0
        if dd>maxdd: maxdd=dd
        if k==n-1: break
        st={"cash":cash,"qty":qty,"cost":cost,"equity":eq,"k":k,"closes":closes}
        orders=decide(k, bar, st) or []
        if not orders: continue
        nxt=bars[k+1]; op=nxt["o"]; D=nxt["o_depth"][0]
        for od in orders:
            if od["side"]=="buy":
                N=od["notional"]
                if N<MIN_NOTIONAL or N>cash:
                    rejected+=1; continue
                spend=N*(10000-FEE_BPS)//10000; fee=N-spend
                # price = open*(10000+slip)*M/10000, M=(D+spend)/D
                price=op*(10000+SLIP_BPS)*(D+spend)//(10000*D)
                if price*10000>bar["c"]*(10000+slip_bps):
                    rejected+=1; continue
                q=spend*10**7//price
                if q<=0: rejected+=1; continue
                cash-=N; qty+=q; cost+=N; fees+=fee; trades+=1
            else:  # sell qty
                Q=min(od["qty"], qty)
                if Q<=0: rejected+=1; continue
                val=value_usd(Q, op)
                if val<MIN_NOTIONAL and Q<qty:
                    rejected+=1; continue
                price=max(1, op*(10000-SLIP_BPS)*D//(10000*(D+val)))
                if price*10000<bar["c"]*(10000-slip_bps):
                    rejected+=1; continue
                gross=Q*price//10**7
                proc=gross*(10000-FEE_BPS)//10000; fee=gross-proc
                cash+=proc; qty-=Q
                # cost basis: pro-rata
                cost=cost*(qty)//(qty+Q) if qty+Q>0 else 0
                fees+=fee; trades+=1
    # flatten at last close vs c_depth
    last=bars[-1]; D=last["c_depth"][0]; op=last["c"]
    if qty>0:
        val=value_usd(qty, op)
        price=max(1, op*(10000-SLIP_BPS)*D//(10000*(D+val)))
        gross=qty*price//10**7
        proc=gross*(10000-FEE_BPS)//10000; fee=gross-proc
        cash+=proc; fees+=fee; qty=0
    eq=cash
    if eq>peak: peak=eq
    dd=(peak-eq)/peak if peak else 0
    maxdd=max(maxdd,dd)
    return {"pnl_usd":(cash-START_CASH)/1e6,"trades":trades,"fees_usd":fees/1e6,
            "maxdd":maxdd,"rejected":rejected,"final_cash":cash/1e6,
            "equity_hist":equity_hist}

def block_pnls(equity_hist, block=240):
    out=[]
    prev=START_CASH
    for i in range(0,len(equity_hist),block):
        seg=equity_hist[i:i+block]
        out.append((seg[-1]-prev)/1e6); prev=seg[-1]
    return out

if __name__=="__main__":
    bars=load_bars()
    # S1 buy-and-hold control
    def s1(k, bar, st):
        if k==0 and st["cash"]>=MIN_NOTIONAL:
            return [{"side":"buy","notional":st["cash"]}]
        return []
    r=run(bars,s1)
    print("S1 buy-hold: pnl %.6f trades %d fees %.6f maxdd %.4f (expect +25.315108, 1 trade)"%(r["pnl_usd"],r["trades"],r["fees_usd"],r["maxdd"]))
    # S2 ema-cross control (EMA8/21, full size, ROI +50% / stop -20%)
    def make_ema(span):
        return {"span":span,"warm":[],"v":None}
    def step(e,c):
        if e["v"] is not None:
            e["v"]+=(2/(e["span"]+1))*(c-e["v"]); return
        e["warm"].append(c)
        if len(e["warm"])==e["span"]: e["v"]=sum(e["warm"])/e["span"]
    def s2(k, bar, st):
        closes=st["closes"]
        if not hasattr(s2,"f"): s2.f=make_ema(8); s2.s=make_ema(21); s2.gap=None; s2.now=None; s2.down=False
        c=bar["c"]
        step(s2.f,c); step(s2.s,c)
        s2.gap=s2.now
        s2.now=(s2.f["v"]-s2.s["v"]) if (s2.f["v"] is not None and s2.s["v"] is not None) else None
        if s2.now is None or s2.now>=0: s2.down=False
        if s2.gap is not None and s2.now is not None:
            if s2.now<0 and s2.gap>=0: s2.down=True
        if st["qty"]>0:
            val=value_usd(st["qty"], c)
            if s2.down or val*2>=st["cost"]*3 or val*5<=st["cost"]*4:
                return [{"side":"sell","qty":st["qty"]}]
        elif s2.gap is not None and s2.now is not None and s2.now>0 and s2.gap<=0:
            return [{"side":"buy","notional":st["cash"]}]
        return []
    r=run(bars,s2)
    print("S2 ema-cross: pnl %.6f trades %d fees %.6f maxdd %.4f (expect -74.318346, 56 trades)"%(r["pnl_usd"],r["trades"],r["fees_usd"],r["maxdd"]))

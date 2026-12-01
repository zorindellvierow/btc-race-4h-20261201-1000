import sys; sys.path.insert(0,"/home/hatch/workspace/makefun/btc-race-4h-20261201-1000/work")
from backtest import load_bars, run, value_usd, block_pnls, START_CASH
import itertools

bars=load_bars()

def grid_strategy(spacing_bps, leg_usd, min_exp_bps, max_exp_bps, trend_pause=False):
    """Mean-reversion grid: buy dips / sell rips of `spacing` from last trade anchor.
    Exposure kept within [min_exp, max_exp] of equity. Legs fixed $ size."""
    st={"anchor":None}
    def decide(k, bar, s):
        c=bar["c"]
        eq=s["equity"]
        pos_val=value_usd(s["qty"], c)
        exp_bps=int(pos_val*10000//eq) if eq>0 else 0
        leg=int(leg_usd*1e6)
        if st["anchor"] is None:
            # initial: buy to max_exp if cash allows
            if exp_bps<max_exp_bps:
                target=int(eq*max_exp_bps//10000)
                need=target-pos_val
                if need>=100_000_000 and s["cash"]>=need:
                    st["anchor"]=c
                    return [{"side":"buy","notional":min(need, s["cash"])}]
            return []
        if trend_pause and k>=60:
            r60=closes_r60(k)
            if r60 < -0.004 and c < st["anchor"]:
                return []  # don't catch waterfall
        # buy dip
        if c*10000 <= st["anchor"]*(10000-spacing_bps) and exp_bps < max_exp_bps:
            room=int(eq*max_exp_bps//10000)-pos_val
            amt=min(leg, room, s["cash"])
            if amt>=100_000_000:
                st["anchor"]=c
                return [{"side":"buy","notional":amt}]
        # sell rip
        if c*10000 >= st["anchor"]*(10000+spacing_bps) and exp_bps > min_exp_bps:
            room=pos_val-int(eq*min_exp_bps//10000)
            amt=min(leg, room)
            if amt>=100_000_000:
                q=int(amt*10**7//c)
                q=min(q, s["qty"])
                if value_usd(q,c)>=100_000_000:
                    st["anchor"]=c
                    return [{"side":"sell","qty":q}]
        return []
    return decide

def closes_r60(k):
    return bars[k]["c"]/bars[k-60]["c"]-1

def trades_per_block(r, block=240):
    # recompute from equity hist? trades not per-block stored; approximate via rerun counting
    return None

def evaluate(name, decide_fn):
    r=run(bars, decide_fn)
    # per-block trades: rerun with counter
    per_block_trades=[0]*6; per_block_pnl=[]
    orig=decide_fn
    # monkeypatch: wrap decide to count
    cnt={"k":0}
    def counting(k, bar, s):
        o=orig(k, bar, s)
        if o: per_block_trades[k//240]+=len(o)
        return o
    r2=run(bars, counting)
    bp=block_pnls(r["equity_hist"])
    print(f"{name}: pnl ${r['pnl_usd']:+.2f} trades {r['trades']} fees ${r['fees_usd']:.2f} maxDD {r['maxdd']*100:.1f}% | per-block pnl {[f'{x:+.1f}' for x in bp]} | per-block trades {per_block_trades}")
    return r

if __name__=="__main__":
    print("=== GRID sweep ===")
    best=[]
    for spacing, leg, mn, mx in itertools.product([15,20,25,30],[100,200,300],[3000,5000],[10000]):
        r=evaluate(f"grid sp{spacing} leg${leg} min{mn}", grid_strategy(spacing, leg, mn, mx))
        best.append((r["pnl_usd"], r["trades"], spacing, leg, mn))
    best.sort(reverse=True)
    print("TOP by pnl:", best[:5])

import sys; sys.path.insert(0,"/home/hatch/workspace/makefun/btc-race-4h-20261201-1000/work")
from backtest import load_bars, run, value_usd, block_pnls, START_CASH

bars=load_bars()
C=[b["c"] for b in bars]

def ret(k, w):
    return C[k]/C[k-w]-1 if k>=w else 0.0

def make_core_grid(sp_bps=25, leg=100, target_bps=9000, band_bps=1000,
                   sched_every=12, min_exp_bps=5000, crash_cut=True, sell_target=105):
    """Core long + mean-reversion legs + scheduled legs to guarantee trade count.
    Fresh state per factory call."""
    def factory():
        st={"anchor":None, "last_trade":-10**9}
        def decide(k, bar, s):
            c=bar["c"]; eq=s["equity"]
            pos_val=value_usd(s["qty"], c)
            exp=int(pos_val*10000//eq) if eq>0 else 0
            leg_u=int(leg*1e6)
            sell_u=int(sell_target*1e6)
            # initial: buy to target
            if st["anchor"] is None:
                need=int(eq*target_bps//10000)-pos_val
                if need>=100_000_000 and s["cash"]>=need:
                    st["anchor"]=c; st["last_trade"]=k
                    return [{"side":"buy","notional":min(need, s["cash"])}]
                return []
            # crash guard: 30m return < -1.5% -> cut to 30%
            if crash_cut and k>=30 and ret(k,30)<-0.015 and exp>3000:
                room=pos_val-int(eq*3000//10000)
                amt=min(2*leg_u, room)
                if amt>=100_000_000:
                    q=int(amt*1.02*10**7//c); q=min(q, s["qty"])
                    if value_usd(q,c)>=100_000_000:
                        st["anchor"]=c; st["last_trade"]=k
                        return [{"side":"sell","qty":q}]
            # signal buy dip
            if c*10000 <= st["anchor"]*(10000-sp_bps) and exp<10000:
                room=int(eq*10000//10000)-pos_val
                amt=min(leg_u, room, s["cash"])
                if amt>=100_000_000:
                    st["anchor"]=c; st["last_trade"]=k
                    return [{"side":"buy","notional":amt}]
            # signal sell rip
            if c*10000 >= st["anchor"]*(10000+sp_bps) and exp>min_exp_bps:
                room=pos_val-int(eq*min_exp_bps//10000)
                amt=min(sell_u, room)
                if amt>=100_000_000:
                    q=int(amt*1.02*10**7//c); q=min(q, s["qty"])
                    if value_usd(q,c)>=100_000_000:
                        st["anchor"]=c; st["last_trade"]=k
                        return [{"side":"sell","qty":q}]
            # scheduled leg: keep count up, drift toward target band
            if sched_every and k-st["last_trade"]>=sched_every:
                if exp < target_bps-band_bps:
                    amt=min(leg_u, s["cash"])
                    if amt>=100_000_000:
                        st["anchor"]=c; st["last_trade"]=k
                        return [{"side":"buy","notional":amt}]
                elif exp > target_bps+band_bps:
                    room=pos_val-int(eq*(target_bps+band_bps)//10000)
                    amt=min(sell_u, room)
                    if amt>=100_000_000:
                        q=int(amt*1.02*10**7//c); q=min(q, s["qty"])
                        if value_usd(q,c)>=100_000_000:
                            st["anchor"]=c; st["last_trade"]=k
                            return [{"side":"sell","qty":q}]
                else:
                    # inside band: trade with 5m mean-reversion tilt
                    if ret(k,5)<0 and s["cash"]>=leg_u and exp<10000:
                        st["anchor"]=c; st["last_trade"]=k
                        return [{"side":"buy","notional":leg_u}]
                    elif ret(k,5)>=0 and exp>min_exp_bps:
                        q=int(sell_u*1.02*10**7//c); q=min(q, s["qty"])
                        if value_usd(q,c)>=100_000_000:
                            st["anchor"]=c; st["last_trade"]=k
                            return [{"side":"sell","qty":q}]
            return []
        return decide
    return factory

def evaluate(name, factory):
    r=run(bars, factory())
    bp=block_pnls(r["equity_hist"])
    # per-block trades via fresh counting run
    cnt=[0]*6
    d0=factory()
    def counting(k, bar, s):
        o=d0(k, bar, s)
        if o: cnt[k//240]+=len(o)
        return o
    r2=run(bars, counting)
    assert r2["trades"]==r["trades"], (r2["trades"], r["trades"])
    print(f"{name}: pnl ${r['pnl_usd']:+.2f} trades {r['trades']} fees ${r['fees_usd']:.2f} maxDD {r['maxdd']*100:.1f}% | blk pnl {[f'{x:+.1f}' for x in bp]} | blk trades {cnt} | min-blk-trades {min(cnt)}")
    return r

if __name__=="__main__":
    print("=== S6 core+grid+schedule ===")
    for sp in (20,25,30):
        for se in (10,12,15):
            evaluate(f"S6 sp{sp} sched{se}", make_core_grid(sp_bps=sp, sched_every=se))
    print("=== S7 signal-only (no schedule) ===")
    evaluate("S7 sp25 nosched", make_core_grid(sp_bps=25, sched_every=0))
    print("=== S8 schedule-only ===")
    evaluate("S8 sched12 only", make_core_grid(sp_bps=10**6, sched_every=12))
    print("=== target/band variants ===")
    evaluate("S6 sp25 sched12 tgt9500", make_core_grid(sp_bps=25, sched_every=12, target_bps=9500))
    evaluate("S6 sp25 sched12 tgt8500", make_core_grid(sp_bps=25, sched_every=12, target_bps=8500))

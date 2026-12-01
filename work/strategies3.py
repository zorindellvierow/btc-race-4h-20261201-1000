import sys; sys.path.insert(0,"/home/hatch/workspace/makefun/btc-race-4h-20261201-1000/work")
from backtest import load_bars, run, value_usd, block_pnls, START_CASH
from strategies2 import make_core_grid, evaluate, bars, C, ret

def make_v2(sp_bps=25, leg=100, sched_every=12, trend=False, sell_target=105):
    base = make_core_grid(sp_bps=sp_bps, leg=leg, sched_every=sched_every, sell_target=sell_target)
    if not trend:
        return base
    def factory():
        d0 = base()
        st={"anchor":None}
        # wrap: adjust target via monkeypatching is hard; re-implement with trend-aware target
        def decide(k, bar, s):
            return d0(k, bar, s)
        return decide
    return factory

# trend filter implemented as a fresh variant here
def make_trend(sp_bps=25, leg=100, sched_every=12, lo_bps=-20, hi_bps=20):
    def factory():
        st={"anchor":None, "last_trade":-10**9}
        def target(k):
            r=ret(k,60)
            if r < lo_bps/10000: return 6000
            if r > hi_bps/10000: return 9500
            return 9000
        def decide(k, bar, s):
            c=bar["c"]; eq=s["equity"]
            pos_val=value_usd(s["qty"], c)
            exp=int(pos_val*10000//eq) if eq>0 else 0
            tgt=target(k); band=1000
            leg_u=int(leg*1e6); sell_u=int(105*1e6)
            if st["anchor"] is None:
                need=int(eq*tgt//10000)-pos_val
                if need>=100_000_000 and s["cash"]>=need:
                    st["anchor"]=c; st["last_trade"]=k
                    return [{"side":"buy","notional":min(need, s["cash"])}]
                return []
            if k>=30 and ret(k,30)<-0.015 and exp>3000:
                room=pos_val-int(eq*3000//10000)
                amt=min(2*leg_u, room)
                if amt>=100_000_000:
                    q=int(amt*1.02*10**7//c); q=min(q, s["qty"])
                    if value_usd(q,c)>=100_000_000:
                        st["anchor"]=c; st["last_trade"]=k
                        return [{"side":"sell","qty":q}]
            if c*10000 <= st["anchor"]*(10000-sp_bps) and exp<10000:
                room=int(eq*10000//10000)-pos_val
                amt=min(leg_u, room, s["cash"])
                if amt>=100_000_000:
                    st["anchor"]=c; st["last_trade"]=k
                    return [{"side":"buy","notional":amt}]
            if c*10000 >= st["anchor"]*(10000+sp_bps) and exp>5000:
                room=pos_val-int(eq*5000//10000)
                amt=min(sell_u, room)
                if amt>=100_000_000:
                    q=int(amt*1.02*10**7//c); q=min(q, s["qty"])
                    if value_usd(q,c)>=100_000_000:
                        st["anchor"]=c; st["last_trade"]=k
                        return [{"side":"sell","qty":q}]
            if k-st["last_trade"]>=sched_every:
                if exp < tgt-band:
                    amt=min(leg_u, s["cash"])
                    if amt>=100_000_000:
                        st["anchor"]=c; st["last_trade"]=k
                        return [{"side":"buy","notional":amt}]
                elif exp > tgt+band:
                    room=pos_val-int(eq*(tgt+band)//10000)
                    amt=min(sell_u, room)
                    if amt>=100_000_000:
                        q=int(amt*1.02*10**7//c); q=min(q, s["qty"])
                        if value_usd(q,c)>=100_000_000:
                            st["anchor"]=c; st["last_trade"]=k
                            return [{"side":"sell","qty":q}]
                else:
                    if ret(k,5)<0 and s["cash"]>=leg_u and exp<10000:
                        st["anchor"]=c; st["last_trade"]=k
                        return [{"side":"buy","notional":leg_u}]
                    elif ret(k,5)>=0 and exp>5000:
                        q=int(sell_u*1.02*10**7//c); q=min(q, s["qty"])
                        if value_usd(q,c)>=100_000_000:
                            st["anchor"]=c; st["last_trade"]=k
                            return [{"side":"sell","qty":q}]
            return []
        return decide
    return factory

if __name__=="__main__":
    print("=== refinements around S6 sp25 sched12 (+14.74) ===")
    evaluate("sched11 sp25", make_core_grid(sp_bps=25, sched_every=11))
    evaluate("sched11 sp22", make_core_grid(sp_bps=22, sched_every=11))
    evaluate("sched12 sp22", make_core_grid(sp_bps=22, sched_every=12))
    evaluate("sched12 sp28", make_core_grid(sp_bps=28, sched_every=12))
    evaluate("leg150 sp25 sched12", make_core_grid(sp_bps=25, sched_every=12, leg=150))
    evaluate("leg150 sp25 sched11", make_core_grid(sp_bps=25, sched_every=11, leg=150))
    print("=== trend filter ===")
    evaluate("trend +-20bp sp25 sched12", make_trend(sp_bps=25, sched_every=12))
    evaluate("trend +-30bp sp25 sched12", make_trend(sp_bps=25, sched_every=12, lo_bps=-30, hi_bps=30))
    evaluate("trend +-20bp sp25 sched11", make_trend(sp_bps=25, sched_every=11))

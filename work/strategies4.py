import sys; sys.path.insert(0,"/home/hatch/workspace/makefun/btc-race-4h-20261201-1000/work")
from backtest import load_bars, run, value_usd, block_pnls, START_CASH
from strategies2 import evaluate, C, ret
import copy

bars=load_bars()

def make_final(sp_bps=28, leg=100, sched_every=12, adaptive=True):
    def factory():
        st={"anchor":None, "last_trade":-10**9, "trade_bars":[]}
        def decide(k, bar, s):
            c=bar["c"]; eq=s["equity"]
            pos_val=value_usd(s["qty"], c)
            exp=int(pos_val*10000//eq) if eq>0 else 0
            tgt=9000; band=1000
            leg_u=int(leg*1e6); sell_u=int(105*1e6)
            def do_buy(amt):
                st["anchor"]=c; st["last_trade"]=k; st["trade_bars"].append(k)
                return [{"side":"buy","notional":amt}]
            def do_sell(amt):
                q=int(amt*1.02*10**7//c); q=min(q, s["qty"])
                if value_usd(q,c)<100_000_000: return []
                st["anchor"]=c; st["last_trade"]=k; st["trade_bars"].append(k)
                return [{"side":"sell","qty":q}]
            if st["anchor"] is None:
                need=int(eq*tgt//10000)-pos_val
                if need>=100_000_000 and s["cash"]>=need:
                    return do_buy(min(need, s["cash"]))
                return []
            if k>=30 and ret(k,30)<-0.015 and exp>3000:
                room=pos_val-int(eq*3000//10000)
                amt=min(2*leg_u, room)
                if amt>=100_000_000:
                    return do_sell(amt)
            if c*10000 <= st["anchor"]*(10000-sp_bps) and exp<10000:
                room=int(eq*10000//10000)-pos_val
                amt=min(leg_u, room, s["cash"])
                if amt>=100_000_000:
                    return do_buy(amt)
            if c*10000 >= st["anchor"]*(10000+sp_bps) and exp>5000:
                room=pos_val-int(eq*5000//10000)
                amt=min(sell_u, room)
                if amt>=100_000_000:
                    return do_sell(amt)
            # adaptive schedule: shorten interval if recent trade pace is low
            interval=sched_every
            if adaptive:
                recent=[t for t in st["trade_bars"] if t>k-120]
                if len(recent)<6: interval=4
                elif len(recent)<10: interval=6
            if k-st["last_trade"]>=interval:
                if exp < tgt-band:
                    amt=min(leg_u, s["cash"])
                    if amt>=100_000_000: return do_buy(amt)
                elif exp > tgt+band:
                    room=pos_val-int(eq*(tgt+band)//10000)
                    amt=min(sell_u, room)
                    if amt>=100_000_000: return do_sell(amt)
                else:
                    if ret(k,5)<0 and s["cash"]>=leg_u and exp<10000:
                        return do_buy(leg_u)
                    elif ret(k,5)>=0 and exp>5000:
                        return do_sell(sell_u)
            return []
        return decide
    return factory

if __name__=="__main__":
    print("=== FINAL candidate: sp28 sched12 adaptive ===")
    evaluate("FINAL sp28 sched12 adapt", make_final())
    evaluate("FINAL sp25 sched12 adapt", make_final(sp_bps=25))
    evaluate("FINAL sp28 sched12 NOadapt", make_final(adaptive=False))
    print("=== stress: reversed bars (down-trending mirror) ===")
    rev=list(reversed(bars))
    import backtest
    r=run(rev, make_final()())
    print(f"reversed: pnl ${r['pnl_usd']:+.2f} trades {r['trades']} maxDD {r['maxdd']*100:.1f}%")
    r=run(rev, (lambda k,bar,s: [{"side":"buy","notional":s["cash"]}] if k==0 else []))
    print(f"reversed buy-hold: pnl ${r['pnl_usd']:+.2f} trades {r['trades']} maxDD {r['maxdd']*100:.1f}%")
    print("=== stress: shuffled 1m returns (flat, no trend) ===")
    import random
    random.seed(7)
    rets=[C[i]/C[i-1] for i in range(1,len(C))]
    random.shuffle(rets)
    sh=[dict(b) for b in bars]
    p=C[0]
    for i,b in enumerate(sh):
        if i==0: b["o"]=b["c"]=C[0]; continue
        p=int(p*rets[i-1]); b["o"]=b["c"]=p; b["h"]=b["l"]=p
    r=run(sh, make_final()())
    print(f"shuffled: pnl ${r['pnl_usd']:+.2f} trades {r['trades']} maxDD {r['maxdd']*100:.1f}%")
    r=run(sh, (lambda k,bar,s: [{"side":"buy","notional":s["cash"]}] if k==0 else []))
    print(f"shuffled buy-hold: pnl ${r['pnl_usd']:+.2f} trades {r['trades']} maxDD {r['maxdd']*100:.1f}%")

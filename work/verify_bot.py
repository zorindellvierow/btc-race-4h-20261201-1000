"""Re-run the chosen strategy with the REAL bot's commit semantics:
anchor/last_trade update only when the fill is reported (1 bar after the
decision), to confirm per-240-bar trade counts and PnL match grade-local."""
import sys; sys.path.insert(0,"/home/hatch/workspace/makefun/btc-race-4h-20261201-1000/work")
from backtest import load_bars, run, value_usd, block_pnls, START_CASH
from strategies2 import C, ret

bars=load_bars()

def make_botlike(sp_bps=28, leg=100, sched_every=12):
    def factory():
        st={"anchor":None, "last_trade":-10**9, "trade_bars":[], "pending":None}
        def decide(k, bar, s):
            # commit last bar's order (assumed filled; grade-local: 0 rejected)
            if st["pending"] is not None:
                p=st["pending"]; st["pending"]=None
                if p["signal"]: st["anchor"]=p["close"]
                st["last_trade"]=p["k"]+1   # fill reported on the next batch
                st["trade_bars"].append(p["k"]+1)
            c=bar["c"]; eq=s["equity"]
            pos_val=value_usd(s["qty"], c)
            exp=int(pos_val*10000//eq) if eq>0 else 0
            tgt=9000; band=1000
            leg_u=int(leg*1e6); sell_u=int(105*1e6)
            def do_buy(amt, signal):
                st["pending"]={"close":c,"signal":signal,"k":k}
                return [{"side":"buy","notional":amt}]
            def do_sell(amt, signal):
                q=int(amt*102*10**7//(100*c)); q=min(q, s["qty"])
                if value_usd(q,c)<100_000_000: return []
                st["pending"]={"close":c,"signal":signal,"k":k}
                return [{"side":"sell","qty":q}]
            if st["anchor"] is None:
                need=int(eq*tgt//10000)-pos_val
                if need>=100_000_000 and s["cash"]>=need:
                    return do_buy(min(need, s["cash"]), True)
                return []
            if k>=30 and ret(k,30)<-0.015 and exp>3000:
                room=pos_val-int(eq*3000//10000)
                amt=min(2*leg_u, room)
                if amt>=100_000_000: return do_sell(amt, True)
            if c*10000 <= st["anchor"]*(10000-sp_bps) and exp<10000:
                room=int(eq*10000//10000)-pos_val
                amt=min(leg_u, room, s["cash"])
                if amt>=100_000_000: return do_buy(amt, True)
            if c*10000 >= st["anchor"]*(10000+sp_bps) and exp>5000:
                room=pos_val-int(eq*5000//10000)
                amt=min(sell_u, room)
                if amt>=100_000_000: return do_sell(amt, True)
            interval=sched_every
            recent=[t for t in st["trade_bars"] if t>k-120]
            if len(recent)<6: interval=4
            elif len(recent)<10: interval=6
            if k-st["last_trade"]>=interval:
                if exp < tgt-band:
                    amt=min(leg_u, s["cash"])
                    if amt>=100_000_000: return do_buy(amt, False)
                elif exp > tgt+band:
                    room=pos_val-int(eq*(tgt+band)//10000)
                    amt=min(sell_u, room)
                    if amt>=100_000_000: return do_sell(amt, False)
                else:
                    if ret(k,5)<0 and s["cash"]>=leg_u and exp<10000:
                        return do_buy(leg_u, False)
                    elif ret(k,5)>=0 and exp>5000:
                        return do_sell(sell_u, False)
            return []
        return decide
    return factory

r=run(bars, make_botlike()())
bp=block_pnls(r["equity_hist"])
cnt=[0]*6
d0=make_botlike()()
def counting(k, bar, s):
    o=d0(k, bar, s)
    if o: cnt[k//240]+=len(o)
    return o
r2=run(bars, counting)
print(f"BOTLIKE backtest: pnl ${r['pnl_usd']:+.2f} trades {r['trades']} fees ${r['fees_usd']:.2f} maxDD {r['maxdd']*100:.1f}%")
print(f"  per-block pnl {[f'{x:+.1f}' for x in bp]} | per-block trades {cnt} | min {min(cnt)}")
print(f"  grade-local said: pnl +$10.078811 trades 151 fees $6.885444 maxDD 2.66%")

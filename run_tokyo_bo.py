"""使い方: python run_tokyo_bo.py data/xaujpy_5m.csv [spread]"""
import sys, itertools
import pandas as pd
from intraday import load_intraday_csv
from tokyo_bo import tokyo_breakout, summarize

bars = load_intraday_csv(sys.argv[1]); spread = float(sys.argv[2]) if len(sys.argv) > 2 else 80.0
mid = bars.index[0] + (bars.index[-1] - bars.index[0]) / 2
print(f"{bars.index[0]} -> {bars.index[-1]} / 前半(IS) < {mid.date()} <= 後半(OOS) / spread={spread}円\n")
rows = []
for re_, stop, tp, ex, filt in itertools.product(["06:00", "07:00"], ["range", "mid"], [1.5, 3.0, None], ["16:00", "21:45"], ["none", "narrow"]):
    T = tokyo_breakout(bars, range_end=re_, stop=stop, tp_R=tp, exit_at=ex, filt=filt, spread=spread)
    R = T["R"]
    a, b = summarize(R[R.index < mid]), summarize(R[R.index >= mid])
    rows.append({"レンジ終": re_, "損切り": stop, "利確R": tp or "-", "決済": ex, "絞込": filt,
                 "IS件": a["trades"], "IS_PF": a["PF"], "IS_sumR": a["sumR"],
                 "OOS件": b["trades"], "OOS_PF": b["PF"], "OOS_sumR": b["sumR"], "全_sumR": round(R.sum(), 1)})
df = pd.DataFrame(rows)
pd.set_option("display.width", 220); pd.set_option("display.unicode.east_asian_width", True)
print("== 前半(IS)の合計Rが良い順 上位10 ==")
print(df.sort_values("IS_sumR", ascending=False).head(10).to_string(index=False))
print(f"\n全{len(df)}通り: ISプラス {int((df.IS_sumR>0).sum())} / OOSプラス {int((df.OOS_sumR>0).sum())} / 両方プラス {int(((df.IS_sumR>0)&(df.OOS_sumR>0)).sum())}")
print(f"IS上位5のOOS合計R平均: {df.sort_values('IS_sumR', ascending=False).head(5).OOS_sumR.mean():.1f}  /  全体のOOS合計R平均: {df.OOS_sumR.mean():.1f}")
df.to_csv("tokyo_bo_grid.csv", index=False)

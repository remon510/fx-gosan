"""使い方: python run_all.py [data.csv]
1) 方向判定 × エントリー(open/pullback) の比較  2) 資金管理方式の比較(同じトレード列で)"""
import sys
import pandas as pd
from data import load_csv, synthetic_usdjpy
from signals import METHODS
from trades import trades
import money

if len(sys.argv) > 1:
    df, note = load_csv(sys.argv[1]), sys.argv[1]
else:
    df, note = synthetic_usdjpy(), "!! 合成データ(動作確認用。成績に意味なし) !!"
years = len(df) / 260
print("data:", note, df.index[0].date(), "->", df.index[-1].date(), "\n")
pd.set_option("display.width", 200)

rows, best = [], {}
for name, fn in METHODS.items():
    sig = fn(df)
    for entry in ("open", "pullback"):
        R = trades(df, sig, entry=entry)
        if len(R) < 5:
            continue
        w, l = R[R > 0].sum(), -R[R < 0].sum()
        rows.append({"method": name, "entry": entry, "trades": len(R), "win%": round((R > 0).mean() * 100, 1),
                     "PF": round(w / l, 2) if l else None, "avgR": round(R.mean(), 3),
                     **money.stats(money.apply(R, "fixed"), years)})
        best[(name, entry)] = R
print("== 方向判定 × エントリー (固定リスク0.5%) ==")
print(pd.DataFrame(rows).to_string(index=False))

key = max(best, key=lambda k: best[k].mean())  # 平均Rが最大の組み合わせで資金管理を比較
print(f"\n== 資金管理の比較: {key} のトレード列 ==")
mm = [{"scheme": s, **money.stats(money.apply(best[key], s), years)}
      for s in ("fixed", "fixed2x", "dd_scale", "eq_filter", "kelly_frac", "anti_mart", "dd_halt")]
print(pd.DataFrame(mm).to_string(index=False))

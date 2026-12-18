"""方向判定4方式(+ADX)を同条件で比較。使い方: python run_compare.py [data.csv]
IS/OOS: 前半を検証用(IS)、後半を未見データ(OOS)として別々に成績を出す。"""
import sys
import pandas as pd
from data import load_csv, synthetic_usdjpy
from signals import METHODS
from backtest import run, stats

if len(sys.argv) > 1:
    df, note = load_csv(sys.argv[1]), sys.argv[1]
else:
    df, note = synthetic_usdjpy(), "!! 合成データ(動作確認用。成績に意味なし) !!"
print("data:", note, df.index[0].date(), "->", df.index[-1].date(), len(df), "bars\n")

mid = df.index[len(df) // 2]
rows = []
for name, fn in METHODS.items():
    res = run(df, fn(df))
    for label, part in (("ALL", res), ("IS", res[res.index < mid]), ("OOS", res[res.index >= mid])):
        rows.append({"method": name, "span": label, **stats(part)})
out = pd.DataFrame(rows)
pd.set_option("display.width", 200)
print(out.to_string(index=False))

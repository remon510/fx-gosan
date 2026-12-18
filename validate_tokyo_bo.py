"""前回(2025-12〜2026-12)で選んだ設定を固定したまま、未使用の期間で検証する。
使い方: python validate_tokyo_bo.py data/xaujpy_5m_long.csv 2025-12-18"""
import sys, itertools
import numpy as np
import pandas as pd
from intraday import load_intraday_csv
from tokyo_bo import tokyo_breakout, summarize

bars = load_intraday_csv(sys.argv[1]); cut = pd.Timestamp(sys.argv[2])
CFG = dict(range_end="06:00", stop="mid", tp_R=None, exit_at="16:00", filt="none")
T = tokyo_breakout(bars, spread=80, **CFG)
new, old = T[T.index < cut], T[T.index >= cut]
print(f"固定設定: {CFG}\n")
print("未使用期間 (〜2025-12-17):", summarize(new.R))
print("設定を選んだ期間 (2025-12-18〜):", summarize(old.R))
print("全期間:", summarize(T.R))
print("\n未使用期間 買い:", summarize(new.R[new.dir > 0])); print("未使用期間 売り:", summarize(new.R[new.dir < 0]))
print("\nスプレッド別 (未使用期間):")
for sp in (0, 80, 160, 240):
    t = tokyo_breakout(bars[bars.index < cut], spread=sp, **CFG); print(f"  {sp:>3}円", summarize(t.R))
print("\n年別:"); print(T.R.groupby(T.index.year).agg(["count", "sum", "mean"]).round(2).to_string())
print("\n四半期別 合計R:"); print(T.R.groupby(T.index.to_period("Q")).sum().round(1).to_string())
eq = T.R.cumsum(); print(f"\n全期間 最大DD: {(eq - eq.cummax()).min():.1f}R / 最長の負け越し期間(高値更新なし): "
      f"{(eq.groupby((eq == eq.cummax()).cumsum()).apply(lambda s: (s.index[-1]-s.index[0]).days)).max()}日")

# 未使用期間での48通りの分布(設定の近傍も通用するか)
nb = bars[bars.index < cut]; res = []
for re_, stop, tp, ex, filt in itertools.product(["06:00", "07:00"], ["range", "mid"], [1.5, 3.0, None], ["16:00", "21:45"], ["none", "narrow"]):
    r = tokyo_breakout(nb, range_end=re_, stop=stop, tp_R=tp, exit_at=ex, filt=filt, spread=80)["R"]
    res.append(r.sum())
res = np.array(res)
print(f"\n未使用期間での48通り: プラス {int((res > 0).sum())}/48, 合計R 中央値 {np.median(res):.1f}, 最小 {res.min():.1f}, 最大 {res.max():.1f}")

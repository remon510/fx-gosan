"""東京ブレイク(固定設定) + 日足トレンドフィルター。ブレイク方向と日足の方向判定が一致する取引だけ残す。
日足は GC=F × USDJPY の合成(前日までの確定データ)。期間を「未使用」と「設定を選んだ期間」に分けて表示。"""
import sys
import pandas as pd
from data import load_csv
from signals import METHODS
from intraday import load_intraday_csv
from tokyo_bo import tokyo_breakout, summarize

bars = load_intraday_csv(sys.argv[1]); cut = pd.Timestamp(sys.argv[2])
gc, uj = load_csv("xauusd_d.csv"), load_csv("usdjpy_d.csv")
j = gc.join(uj, lsuffix="_g", rsuffix="_u", how="inner")
daily = pd.DataFrame({k: j[f"{k}_g"] * j[f"{k}_u"] for k in ("open", "high", "low", "close")})
daily["high"] = daily[["open", "high", "close"]].max(axis=1); daily["low"] = daily[["open", "low", "close"]].min(axis=1)

T = tokyo_breakout(bars, spread=80, range_end="06:00", stop="mid", tp_R=None, exit_at="16:00", filt="none")
days = T.index.normalize()
rows = []
for name in ("なし", "ma_position", "tsmom60"):
    if name == "なし":
        keep = pd.Series(True, index=T.index)
    else:
        b = METHODS[name](daily); b.index = b.index.normalize(); b = b[~b.index.duplicated()]
        bias = b.reindex(b.index.union(days)).ffill().reindex(days).fillna(0).values
        keep = pd.Series(T["dir"].values == bias, index=T.index)
    t = T[keep.values]
    for label, part in (("未使用 〜2025-12", t[t.index < cut]), ("選定期間 2025-12〜", t[t.index >= cut]), ("全期間", t)):
        s = summarize(part.R); rows.append({"フィルター": name, "期間": label, **s})
pd.set_option("display.width", 200); pd.set_option("display.unicode.east_asian_width", True)
print(pd.DataFrame(rows).to_string(index=False))

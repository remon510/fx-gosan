"""使い方: python run_intraday.py bars.csv daily.csv [spread]
bars.csv: 列 t(or time),o,h,l,c(UTC)。daily.csv: date,open,high,low,close"""
import sys
import pandas as pd
from data import load_csv
from signals import METHODS
from intraday import load_intraday_csv, trades_intraday, daily_bias_for
import money

bars, daily = load_intraday_csv(sys.argv[1]), load_csv(sys.argv[2])
spread = float(sys.argv[3]) if len(sys.argv) > 3 else 0.4
days = (bars.index[-1] - bars.index[0]).days
print(f"bars: {len(bars)} ({bars.index[0]} -> {bars.index[-1]}, {days}日) spread={spread}\n")
rows = []
for name in ("ma_position", "tsmom60", "donchian20", "ma_position+adx"):
    bias = daily_bias_for(bars, METHODS[name](daily))
    for mode in ("bias", "inverse", "both"):
        R = trades_intraday(bars, bias, mode=mode, spread=spread)
        if len(R) < 3:
            continue
        w, l = R[R > 0].sum(), -R[R < 0].sum()
        eq = (1 + money.apply(R, "fixed") ).cumprod()
        rows.append({"bias": name, "mode": mode, "trades": len(R), "win%": round((R > 0).mean() * 100, 1),
                     "PF": round(w / l, 2) if l else None, "avgR": round(R.mean(), 3), "sumR": round(R.sum(), 1),
                     "ret%": round((eq.iloc[-1] - 1) * 100, 2), "maxDD%": round((eq / eq.cummax() - 1).min() * 100, 1)})
pd.set_option("display.width", 200)
print(pd.DataFrame(rows).to_string(index=False))

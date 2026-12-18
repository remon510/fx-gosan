"""XAUJPY 分足の検証。方向判定用の日足は GC=F(ゴールド先物) × USDJPY の日足から合成(長期の履歴が要るため)。
使い方: python run_xaujpy.py data/xaujpy_5m.csv [spread円]"""
import sys
import numpy as np
import pandas as pd
from data import load_csv
from signals import METHODS
from intraday import load_intraday_csv, trades_intraday, daily_bias_for

bars5 = load_intraday_csv(sys.argv[1])
spread = float(sys.argv[2]) if len(sys.argv) > 2 else 80.0
bars15 = bars5.resample("15min").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()

gc, uj = load_csv("xauusd_d.csv"), load_csv("usdjpy_d.csv")
j = gc.join(uj, lsuffix="_g", rsuffix="_u", how="inner")
daily = pd.DataFrame({k: j[f"{k}_g"] * j[f"{k}_u"] for k in ("open", "high", "low", "close")})
daily["high"] = daily[["open", "high", "close"]].max(axis=1); daily["low"] = daily[["open", "low", "close"]].min(axis=1)

# 合成日足と実データ(5分足→日足)の水準を比較
real = bars5["close"].resample("D").last().dropna()
cmp = pd.concat([real, daily["close"]], axis=1, join="inner"); cmp.columns = ["real", "synth"]
print(f"合成日足と実データの比較: {len(cmp)}日, 比率 平均{(cmp.synth/cmp.real).mean():.4f}, 相関 {cmp.real.pct_change().corr(cmp.synth.pct_change()):.3f}")
print(f"5分足 {len(bars5)}本 / 15分足 {len(bars15)}本  {bars5.index[0]} -> {bars5.index[-1]}  spread={spread}円\n")

def summarize(R):
    if len(R) < 3:
        return None
    w, l = R[R > 0].sum(), -R[R < 0].sum()
    eq = (1 + R * 0.005).cumprod()
    return {"trades": len(R), "win%": round((R > 0).mean() * 100, 1), "PF": round(w / l, 2) if l else None,
            "avgR": round(R.mean(), 3), "sumR": round(R.sum(), 1), "ret%(0.5%)": round((eq.iloc[-1] - 1) * 100, 1),
            "maxDD%": round((eq / eq.cummax() - 1).min() * 100, 1)}

setups = [("5m ブレイク4h", bars5, dict(entry="nbar", N=48)), ("15m ブレイク4h", bars15, dict(entry="nbar", N=16)),
          ("5m 東京ブレイク", bars5, dict(entry="tokyo", max_per_day=1)), ("15m 東京ブレイク", bars15, dict(entry="tokyo", max_per_day=1))]
rows, keep = [], {}
for bname in ("ma_position", "tsmom60"):
    sig = METHODS[bname](daily)
    for sname, b, kw in setups:
        bias = daily_bias_for(b, sig)
        for mode in ("bias", "inverse", "both"):
            R = trades_intraday(b, bias, mode=mode, spread=spread, **kw)
            st = summarize(R)
            if st:
                rows.append({"方向判定": bname, "エントリー": sname, "mode": mode, **st})
                keep[(bname, sname, mode)] = R
pd.set_option("display.width", 220); pd.set_option("display.unicode.east_asian_width", True)
print(pd.DataFrame(rows).to_string(index=False))

d = daily_bias_for(bars5, METHODS["ma_position"](daily)).groupby(bars5.index.normalize()).first()
print("\n方向判定の内訳(ma_position, 日数): 買い", int((d > 0).sum()), "/ 売り", int((d < 0).sum()), "/ 見送り", int((d == 0).sum()))
d2 = daily_bias_for(bars5, METHODS["tsmom60"](daily)).groupby(bars5.index.normalize()).first()
print("方向判定の内訳(tsmom60, 日数): 買い", int((d2 > 0).sum()), "/ 売り", int((d2 < 0).sum()), "/ 見送り", int((d2 == 0).sum()))

best = max((k for k in keep if k[2] == "bias"), key=lambda k: keep[k].sum())
print(f"\n月別のR合計: {best}")
print(keep[best].groupby(keep[best].index.to_period("M")).sum().round(1).to_string())

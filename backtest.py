"""日次の方向判定 → 当日始値でエントリー、ATR損切り、当日終値で決済。
同一日に損切りと利確が両方触れうる場合は損切りを優先(保守的)。"""
import numpy as np
import pandas as pd
from signals import atr


def run(df, sig, spread=0.003, sl_atr=1.0, risk_pct=0.5):
    """spread: 往復コスト(円)。risk_pct: 1トレードで損切り時に失う資金%(複利)。"""
    a = atr(df).shift(1)
    d = sig.reindex(df.index).fillna(0)
    entry = df["open"]
    sl_dist = sl_atr * a
    # 損切り判定
    stop_long = df["low"] <= entry - sl_dist
    stop_short = df["high"] >= entry + sl_dist
    exit_px = df["close"].copy()
    exit_px[(d > 0) & stop_long] = (entry - sl_dist)[(d > 0) & stop_long]
    exit_px[(d < 0) & stop_short] = (entry + sl_dist)[(d < 0) & stop_short]
    pnl_yen = d * (exit_px - entry) - (d != 0) * spread
    r = (pnl_yen / sl_dist).where(d != 0, 0.0)  # R倍数
    ret = (r * risk_pct / 100).fillna(0)
    return pd.DataFrame({"dir": d, "r": r.fillna(0), "ret": ret})


def stats(res):
    ret = res["ret"]
    eq = (1 + ret).cumprod()
    dd = (eq / eq.cummax() - 1).min()
    trades = res[res["dir"] != 0]
    yrs = len(res) / 260
    gp, gl = trades["r"][trades["r"] > 0].sum(), -trades["r"][trades["r"] < 0].sum()
    by_year = ret.groupby(ret.index.year).apply(lambda x: (1 + x).prod() - 1)
    return {
        "trades": len(trades),
        "win%": round((trades["r"] > 0).mean() * 100, 1) if len(trades) else 0,
        "PF": round(gp / gl, 2) if gl else np.nan,
        "avgR": round(trades["r"].mean(), 3) if len(trades) else 0,
        "CAGR%": round((eq.iloc[-1] ** (1 / yrs) - 1) * 100, 2),
        "maxDD%": round(dd * 100, 1),
        "plus_years": f"{(by_year > 0).sum()}/{len(by_year)}",
    }

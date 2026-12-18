"""資金管理。トレードのR倍数列(1R=損切り時の損失)に対し、1トレードのリスク%を決める方式を比較。
資金管理はエッジを作らない。同じトレード列でDDと成長のバランスを変えるだけ。"""
import numpy as np
import pandas as pd


def apply(R, scheme="fixed", base=0.5):
    eq, peak, hist, wins_streak = 1.0, 1.0, [], 0
    eqs, rets, cool = [], [], 0
    for r in R.values:
        dd = 1 - eq / peak
        if scheme == "fixed":
            risk = base
        elif scheme == "fixed2x":
            risk = base * 2
        elif scheme == "dd_scale":      # DD15%で最小(25%)までリスクを絞る
            risk = base * max(0.25, 1 - dd / 0.15)
        elif scheme == "eq_filter":     # 資金曲線が20トレード平均を下回ったら半分
            risk = base * (0.5 if len(eqs) >= 20 and eq < np.mean(eqs[-20:]) else 1.0)
        elif scheme == "kelly_frac":    # 直近50トレードのKelly×0.25、0.25%〜1.5%に制限
            h = np.array(hist[-50:])
            risk = base
            if len(h) >= 30 and (h < 0).any() and (h > 0).any():
                w, lo = (h > 0).mean(), -h[h < 0].mean()
                k = w - (1 - w) / (h[h > 0].mean() / lo)
                risk = float(np.clip(k * 0.25 * 100, 0.25, 1.5))
        elif scheme == "anti_mart":     # 連勝でリスク+25%/回(上限2倍)、負けで基準に戻す
            risk = base * min(2.0, 1 + 0.25 * wins_streak)
        elif scheme == "dd_halt":       # DD20%超で次の20トレードを見送り(クールダウン)
            if cool == 0 and dd > 0.20:
                cool = 20
            risk = 0.0 if cool > 0 else base
            cool = max(0, cool - 1)
        else:
            raise ValueError(scheme)
        ret = r * risk / 100
        eq *= 1 + ret
        peak = max(peak, eq)
        hist.append(r)
        eqs.append(eq)
        rets.append(ret)
        wins_streak = wins_streak + 1 if r > 0 else 0
    return pd.Series(rets, index=R.index)


def stats(rets, years):
    eq = (1 + rets).cumprod()
    cagr = eq.iloc[-1] ** (1 / years) - 1
    mdd = (eq / eq.cummax() - 1).min()
    return {"CAGR%": round(cagr * 100, 2), "maxDD%": round(mdd * 100, 1),
            "Calmar": round(cagr / abs(mdd), 2) if mdd else np.nan, "final": round(eq.iloc[-1], 3)}

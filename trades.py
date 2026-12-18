"""ポジションを持ち越す版の検証(1ポジションのみ)。
エントリー: open=方向が出た日の始値 / pullback=EMAまで押したら指値で入る
決済: ATRトレーリングストップ(初期損切り=sl_atr×ATR=1R) か 方向判定が変わった日の終値
同一足で損切りと他の条件が重なる場合は損切り優先(保守的)。日足なので足内の順序は不明。"""
import numpy as np
import pandas as pd
from signals import atr, ema


def trades(df, sig, entry="open", sl_atr=2.0, trail=3.0, pb_ema=20, spread=0.003):
    a = atr(df).shift(1).values
    pe = ema(df["close"], pb_ema).shift(1).values
    d = sig.reindex(df.index).fillna(0).values
    O, H, L, C = (df[k].values for k in ("open", "high", "low", "close"))
    out, pos = [], 0
    for i in range(len(df)):
        if np.isnan(a[i]):
            continue
        if pos:
            hit = (pos > 0 and L[i] <= stop) or (pos < 0 and H[i] >= stop)
            px = None
            if hit:
                px = min(O[i], stop) if pos > 0 else max(O[i], stop)
            else:
                ext = max(ext, H[i]) if pos > 0 else min(ext, L[i])
                if d[i] != pos:
                    px = C[i]
                else:
                    stop = max(stop, ext - trail * a[i]) if pos > 0 else min(stop, ext + trail * a[i])
            if px is not None:
                out.append((df.index[i], ((px - ent) * pos - spread) / risk))
                pos = 0
            continue
        if d[i] == 0:
            continue
        p = int(d[i])
        if entry == "open":
            ent = O[i]
        else:  # pullback: 始値がEMAの外側にあり、当日EMAまで戻れば指値約定
            if p > 0 and O[i] > pe[i] >= L[i]:
                ent = pe[i]
            elif p < 0 and O[i] < pe[i] <= H[i]:
                ent = pe[i]
            else:
                continue
        risk = sl_atr * a[i]
        stop = ent - p * risk
        if (p > 0 and L[i] <= stop) or (p < 0 and H[i] >= stop):
            out.append((df.index[i], (-risk - spread) / risk))  # 当日中に損切り
            continue
        pos, ext = p, (max(ent, H[i]) if p > 0 else min(ent, L[i]))
    return pd.Series([r for _, r in out], index=[t for t, _ in out], name="R")

"""分足版。東京の始まり(09:00 JST = 00:00 UTC)に日足の方向判定(前日までの確定データ)で当日の方向を決め、
その日の分足で方向に沿ったブレイクアウトのみエントリー。1ポジション。
決済: ATRトレーリング(初期損切り=sl_atr×ATR=1R) か 当日21:45UTCの強制決済。
同一足で損切りに触れたら損切り優先(保守的)。エントリーはシグナル足の次の足の始値。"""
import numpy as np
import pandas as pd
from signals import atr as atr_daily


def atr_bars(df, n=14):
    pc = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def load_intraday_csv(path):
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    tcol = "t" if "t" in df.columns else "time"
    df["t"] = pd.to_datetime(df[tcol])
    df = df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close"})
    return df.set_index("t").sort_index()[["open", "high", "low", "close"]].dropna()


def daily_bias_for(bars, bias_daily):
    """日足の方向(index=日付)を各分足の日付にマップ。日足に無い日は直前の値を引き継ぐ。"""
    days = pd.DatetimeIndex(bars.index.normalize().unique())
    b = bias_daily.copy(); b.index = pd.DatetimeIndex(b.index).normalize()
    b = b[~b.index.duplicated()]
    b = b.reindex(b.index.union(days)).ffill().reindex(days).fillna(0)
    return pd.Series(bars.index.normalize().map(b).values, index=bars.index)


def trades_intraday(bars, bias, mode="bias", N=16, sl_atr=2.0, trail=3.0, spread=0.4, last_entry="21:00", flat_at="21:45"):
    a = atr_bars(bars).values
    O, H, L, C = (bars[k].values for k in ("open", "high", "low", "close"))
    hh = bars["high"].rolling(N).max().shift(1).values   # 直前N本の高値(当該足を含めない)
    ll = bars["low"].rolling(N).min().shift(1).values
    day = bars.index.normalize().values
    hm = bars.index.hour * 60 + bars.index.minute
    le = int(last_entry[:2]) * 60 + int(last_entry[3:]); fl = int(flat_at[:2]) * 60 + int(flat_at[3:])
    bv = bias.values
    out, pos = [], 0
    n = len(bars)
    for i in range(1, n):
        if np.isnan(a[i]) or np.isnan(hh[i]):
            continue
        if pos:
            if day[i] != day[i - 1]:          # 日跨ぎ(想定外)なら前足終値で決済
                out.append((bars.index[i - 1], ((C[i - 1] - ent) * pos - spread) / risk)); pos = 0
            else:
                hit = (pos > 0 and L[i] <= stop) or (pos < 0 and H[i] >= stop)
                if hit:
                    px = min(O[i], stop) if pos > 0 else max(O[i], stop)
                    out.append((bars.index[i], ((px - ent) * pos - spread) / risk)); pos = 0
                elif hm[i] >= fl:
                    out.append((bars.index[i], ((C[i] - ent) * pos - spread) / risk)); pos = 0
                else:
                    ext = max(ext, H[i]) if pos > 0 else min(ext, L[i])
                    stop = max(stop, ext - trail * a[i]) if pos > 0 else min(stop, ext + trail * a[i])
        if pos or i + 1 >= n or day[i + 1] != day[i] or hm[i] >= le:
            continue
        up, dn = C[i] > hh[i], C[i] < ll[i]
        b = bv[i]
        want = 0
        if mode == "both":
            want = 1 if up else (-1 if dn else 0)
        else:
            sgn = b if mode == "bias" else -b
            want = 1 if (up and sgn > 0) else (-1 if (dn and sgn < 0) else 0)
        if want == 0:
            continue
        ent, risk = O[i + 1], sl_atr * a[i]
        stop = ent - want * risk
        if (want > 0 and L[i + 1] <= stop) or (want < 0 and H[i + 1] >= stop):
            out.append((bars.index[i + 1], (-risk - spread) / risk)); continue
        pos, ext = want, (max(ent, H[i + 1]) if want > 0 else min(ent, L[i + 1]))
    return pd.Series([r for _, r in out], index=[t for t, _ in out], name="R")

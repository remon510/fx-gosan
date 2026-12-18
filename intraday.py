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
    tcol = next(c for c in ("timestamp_utc", "t", "time") if c in df.columns)
    df["t"] = pd.to_datetime(df[tcol], utc=True).dt.tz_localize(None)  # UTCに統一
    df = df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close"})
    return df.set_index("t").sort_index()[["open", "high", "low", "close"]].dropna()


def daily_bias_for(bars, bias_daily):
    """日足の方向(index=日付)を各分足の日付にマップ。日足に無い日は直前の値を引き継ぐ。"""
    days = pd.DatetimeIndex(bars.index.normalize().unique())
    b = bias_daily.copy(); b.index = pd.DatetimeIndex(b.index).normalize()
    b = b[~b.index.duplicated()]
    b = b.reindex(b.index.union(days)).ffill().reindex(days).fillna(0)
    return pd.Series(bars.index.normalize().map(b).values, index=bars.index)


def tokyo_range(bars, start="00:00", end="06:00"):
    """各日の東京時間(既定 00:00-06:00 UTC = 9:00-15:00 JST)の高値・安値。終了時刻より後の足にだけ値が入る。"""
    hm = bars.index.hour * 60 + bars.index.minute
    s0, e0 = int(start[:2]) * 60 + int(start[3:]), int(end[:2]) * 60 + int(end[3:])
    day = bars.index.normalize()
    inside = (hm >= s0) & (hm < e0)
    hi = bars["high"].where(inside).groupby(day).transform("max")
    lo = bars["low"].where(inside).groupby(day).transform("min")
    after = hm >= e0
    return hi.where(after).values, lo.where(after).values


def trades_intraday(bars, bias, mode="bias", N=16, sl_atr=2.0, trail=3.0, spread=0.4, last_entry="21:00", flat_at="21:45",
                    entry="nbar", max_per_day=99):
    """entry: nbar=直前N本の高安ブレイク / tokyo=東京時間レンジのブレイク(15:00 JST以降)"""
    a = atr_bars(bars).values
    O, H, L, C = (bars[k].values for k in ("open", "high", "low", "close"))
    if entry == "tokyo":
        hh, ll = tokyo_range(bars)
    else:
        hh = bars["high"].rolling(N).max().shift(1).values   # 直前N本の高値(当該足を含めない)
        ll = bars["low"].rolling(N).min().shift(1).values
    day = bars.index.normalize().values
    hm = bars.index.hour * 60 + bars.index.minute
    le = int(last_entry[:2]) * 60 + int(last_entry[3:]); fl = int(flat_at[:2]) * 60 + int(flat_at[3:])
    bv = bias.values
    out, pos = [], 0
    n = len(bars)
    taken = {}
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
        if pos or i + 1 >= n or day[i + 1] != day[i] or hm[i] >= le or taken.get(day[i], 0) >= max_per_day:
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
        taken[day[i]] = taken.get(day[i], 0) + 1
        ent, risk = O[i + 1], sl_atr * a[i]
        stop = ent - want * risk
        if (want > 0 and L[i + 1] <= stop) or (want < 0 and H[i + 1] >= stop):
            out.append((bars.index[i + 1], (-risk - spread) / risk)); continue
        pos, ext = want, (max(ent, H[i + 1]) if want > 0 else min(ent, L[i + 1]))
    return pd.Series([r for _, r in out], index=[t for t, _ in out], name="R")

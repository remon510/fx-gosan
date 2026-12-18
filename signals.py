"""方向判定。全て「前日までの確定データ」だけで +1(買い)/-1(売り)/0(見送り)を返す。
返り値は日付 t の朝に使える値(= 内部で shift(1) 済み)。"""
import numpy as np
import pandas as pd


def atr(df, n=14):
    pc = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def adx(df, n=14):
    up, dn = df["high"].diff(), -df["low"].diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    a = atr(df, n)
    pdi = 100 * pd.Series(pdm, index=df.index).rolling(n).mean() / a
    mdi = 100 * pd.Series(mdm, index=df.index).rolling(n).mean() / a
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi)
    return dx.rolling(n).mean()


def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def ma_slope(df, n=50, lookback=5, thr=0.1):
    e = ema(df["close"], n)
    slope = (e - e.shift(lookback)) / lookback / atr(df)
    return np.sign(slope).where(slope.abs() > thr, 0).shift(1)


def ma_position(df, fast=50, slow=200):
    c, f, s = df["close"], ema(df["close"], fast), ema(df["close"], slow)
    sig = pd.Series(0, index=df.index)
    sig[(c > f) & (f > s)] = 1
    sig[(c < f) & (f < s)] = -1
    return sig.shift(1)


def donchian(df, n=20):
    hi, lo = df["high"].rolling(n).max().shift(1), df["low"].rolling(n).min().shift(1)  # 当日を含めない
    sig = pd.Series(np.nan, index=df.index)
    sig[df["close"] >= hi] = 1
    sig[df["close"] <= lo] = -1
    return sig.ffill().fillna(0).shift(1)  # 逆側ブレイクまで方向を維持


def tsmom(df, n=60):
    return np.sign(df["close"].pct_change(n)).shift(1)


def with_adx_filter(sig, df, thr=20):
    return sig.where(adx(df).shift(1) >= thr, 0)


METHODS = {
    "ma_slope": ma_slope,
    "ma_position": ma_position,
    "donchian20": lambda d: donchian(d, 20),
    "donchian55": lambda d: donchian(d, 55),
    "tsmom60": tsmom,
    "ma_position+adx": lambda d: with_adx_filter(ma_position(d), d),
}

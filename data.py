"""データ読み込み。CSV(date,open,high,low,close) か、動作確認用の合成データ。"""
import numpy as np
import pandas as pd


def load_csv(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date").sort_index()[["open", "high", "low", "close"]].dropna()


def synthetic_usdjpy(years: int = 12, seed: int = 7) -> pd.DataFrame:
    """動作確認専用の合成データ(トレンド局面とレンジ局面が交互)。実成績の根拠にはならない。"""
    rng = np.random.default_rng(seed)
    n = years * 260
    regime = np.repeat(rng.choice([-1, 0, 1], size=n // 60 + 1), 60)[:n]
    drift = regime * 0.0004
    ret = drift + rng.normal(0, 0.0055, n)
    close = 110 * np.exp(np.cumsum(ret))
    open_ = np.r_[close[0], close[:-1]] * np.exp(rng.normal(0, 0.0008, n))
    rng_ = np.abs(rng.normal(0, 0.004, n)) * close
    high = np.maximum(open_, close) + rng_
    low = np.minimum(open_, close) - rng_
    idx = pd.bdate_range("2013-01-01", periods=n)
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close}, index=idx)

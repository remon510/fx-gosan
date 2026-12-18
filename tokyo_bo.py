"""東京ブレイク単体(方向判定なし)。
レンジ: 00:00 UTC(9:00 JST) 〜 range_end。range_end以降〜entry_cutoffに、終値がレンジを抜けた最初の足の次の足の始値で入る(1日1回)。
損切り: range=レンジの反対側 / mid=レンジ中央。利確: tp_R(R倍) or None。時間決済: exit_at。
filt: narrow=レンジ幅が直近20日の中央値未満の日だけ。損切りと利確が同じ足で触れたら損切り優先(保守的)。"""
import numpy as np
import pandas as pd


def hm_of(idx):
    return idx.hour * 60 + idx.minute


def tokyo_breakout(bars, range_end="06:00", entry_cutoff="12:00", stop="range", tp_R=None, exit_at="16:00",
                   spread=80.0, filt="none"):
    m = lambda s: int(s[:2]) * 60 + int(s[3:])
    re_, ec, ex = m(range_end), m(entry_cutoff), m(exit_at)
    hm = hm_of(bars.index)
    days = bars.index.normalize()
    step = int(pd.Series(bars.index).diff().median().total_seconds() // 60)  # 足の分数(5m/15m 両対応)
    out = []
    widths = []
    for d, g in bars.groupby(days):
        h = hm_of(g.index)
        rng = g[(h >= 0) & (h < re_)]
        if len(rng) < (re_ // step) * 0.8:   # 東京時間のデータが欠けている日は除外
            continue
        hi, lo = rng["high"].max(), rng["low"].min()
        w = hi - lo
        prev = widths[-20:]
        widths.append(w)
        if filt == "narrow" and (len(prev) < 20 or w >= np.median(prev)):
            continue
        post = g[h >= re_]
        ph = hm_of(post.index)
        O, H, L, C = (post[k].values for k in ("open", "high", "low", "close"))
        pos = 0
        for i in range(len(post) - 1):
            if ph[i] >= ec:
                break
            if C[i] > hi:
                pos = 1
            elif C[i] < lo:
                pos = -1
            if pos:
                j0 = i + 1
                break
        if not pos:
            continue
        ent = O[j0]
        sl = (lo if pos > 0 else hi) if stop == "range" else (hi + lo) / 2
        risk = (ent - sl) * pos
        if risk <= spread:      # 損切り幅がスプレッド以下(既に反対側近く)なら見送り
            continue
        tp = ent + pos * tp_R * risk if tp_R else None
        px = None
        for j in range(j0, len(post)):
            if (pos > 0 and L[j] <= sl) or (pos < 0 and H[j] >= sl):
                px = min(O[j], sl) if pos > 0 else max(O[j], sl); break
            if tp is not None and ((pos > 0 and H[j] >= tp) or (pos < 0 and L[j] <= tp)):
                px = tp; break
            if ph[j] >= ex:
                px = C[j]; break
        if px is None:
            px = C[-1]
        out.append((post.index[j0], pos, ((px - ent) * pos - spread) / risk))
    df = pd.DataFrame(out, columns=["t", "dir", "R"]).set_index("t")
    return df


def summarize(R):
    if len(R) < 5:
        return dict(trades=len(R), PF=np.nan, avgR=np.nan, sumR=np.nan, maxDD=np.nan)
    w, l = R[R > 0].sum(), -R[R < 0].sum()
    eq = R.cumsum()
    return dict(trades=len(R), win=round((R > 0).mean() * 100, 1), PF=round(w / l, 2) if l else np.nan,
                avgR=round(R.mean(), 3), sumR=round(R.sum(), 1), maxDD_R=round((eq - eq.cummax()).min(), 1))

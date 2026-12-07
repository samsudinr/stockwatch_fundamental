import numpy as np, pandas as pd
from sklearn.ensemble import IsolationForest

def analyze(close: pd.Series):
    """1) deteksi penurunan anomali, 2) peluang harga kembali ke rata-rata 1 tahun (proxy harga wajar)."""
    close = close.dropna()
    if len(close) < 400: return None
    lg = np.log(close)
    r1, r5 = lg.diff(), lg.diff(5)
    feats = pd.DataFrame({"r1": r1, "r5": r5, "vol": r1.rolling(20).std()}).dropna()
    z = float((r5.iloc[-1] - r5.mean()) / r5.std())
    iso = IsolationForest(contamination=0.03, random_state=0).fit(feats)
    anomaly = bool(iso.predict(feats.iloc[[-1]])[0] == -1)
    label = "panic" if anomaly and z < -2 else ("turun_tajam" if z < -1.5 else "normal")

    ma = close.rolling(252).mean()
    disc = (ma - close) / ma
    fut_max = close.rolling(126).max().shift(-126)
    hit = fut_max >= ma * 0.95
    valid = disc.notna() & fut_max.notna()
    cur = float(disc.iloc[-1])
    prob, n = None, 0
    if cur >= 0.05:
        thr = np.floor(cur / 0.05) * 0.05
        mask = valid & (disc >= thr)
        n = int(mask.sum())
        if n >= 20: prob = float(hit[mask].mean())
    return {"return_5d_z": round(z, 2), "anomaly": anomaly, "drop_label": label,
            "discount_to_ma252": round(cur, 3), "revert_prob_6m": None if prob is None else round(prob, 2),
            "revert_samples": n, "vol_30d": round(float(r1[-30:].std() * np.sqrt(252)), 3)}

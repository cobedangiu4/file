"""Tự tính chỉ báo bằng pandas/numpy (không dùng TA-Lib / pandas-ta)."""
import numpy as np
import pandas as pd


def _f(x, nd=4):
    """float hoặc None nếu NaN."""
    return None if x is None or pd.isna(x) else round(float(x), nd)


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    c = d["close"]
    # RSI Wilder: trung bình trượt mũ alpha = 1/14
    delta = c.diff()
    avg_gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    avg_loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    with np.errstate(divide="ignore", invalid="ignore"):
        d["rsi14"] = 100 - 100 / (1 + avg_gain / avg_loss)
    d.loc[(avg_loss == 0) & (avg_gain > 0), "rsi14"] = 100.0
    for n in (20, 50, 200):
        d[f"sma{n}"] = c.rolling(n).mean()
    d["ema12"] = c.ewm(span=12, adjust=False).mean()
    d["ema26"] = c.ewm(span=26, adjust=False).mean()
    d["macd"] = d["ema12"] - d["ema26"]
    d["macd_signal"] = d["macd"].ewm(span=9, adjust=False).mean()
    d["macd_hist"] = d["macd"] - d["macd_signal"]
    std20 = c.rolling(20).std(ddof=0)
    d["bb_mid"] = d["sma20"]
    d["bb_upper"] = d["sma20"] + 2 * std20
    d["bb_lower"] = d["sma20"] - 2 * std20
    d["vol_avg20"] = d["volume"].rolling(20).mean()
    return d


def explain_latest(df: pd.DataFrame) -> dict:
    """Giải thích tín hiệu của phiên cuối cho từng chỉ báo (tiếng Việt)."""
    if "rsi14" not in df.columns:
        df = compute_indicators(df)
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else last
    close = float(last["close"])
    out = {}

    # RSI
    r = _f(last["rsi14"], 2)
    if r is None:
        out["rsi"] = {"value": None, "signal": "Chờ", "text": "Chưa đủ dữ liệu để tính RSI."}
    elif r >= 70:
        out["rsi"] = {"value": r, "signal": "Bán", "text": f"RSI = {r:.1f}: vùng quá mua (≥70), giá có thể điều chỉnh giảm."}
    elif r <= 30:
        out["rsi"] = {"value": r, "signal": "Mua", "text": f"RSI = {r:.1f}: vùng quá bán (≤30), giá có thể hồi phục."}
    else:
        out["rsi"] = {"value": r, "signal": "Chờ", "text": f"RSI = {r:.1f}: vùng trung tính (30–70), chưa có tín hiệu rõ."}

    # SMA
    sma = []
    for n, label in ((20, "20 phiên"), (50, "50 phiên"), (200, "200 phiên")):
        v = _f(last[f"sma{n}"], 2)
        if v is None:
            sma.append({"period": n, "value": None, "text": f"Chưa đủ dữ liệu cho SMA{n}."})
        elif close >= v:
            sma.append({"period": n, "value": v, "text": f"Giá đang trên SMA{n} ({v:.2f}) → xu hướng tăng ở khung {label}."})
        else:
            sma.append({"period": n, "value": v, "text": f"Giá đang dưới SMA{n} ({v:.2f}) → xu hướng giảm ở khung {label}."})
    out["sma"] = sma

    # EMA
    e12, e26 = _f(last["ema12"], 2), _f(last["ema26"], 2)
    if e12 is not None and e26 is not None and e12 > e26:
        out["ema"] = {"ema12": e12, "ema26": e26, "signal": "Mua", "text": "EMA12 trên EMA26 → động lượng ngắn hạn tăng."}
    else:
        out["ema"] = {"ema12": e12, "ema26": e26, "signal": "Bán", "text": "EMA12 dưới EMA26 → động lượng ngắn hạn giảm."}

    # MACD
    m, s, h = last["macd"], last["macd_signal"], last["macd_hist"]
    crossed_up = prev["macd"] <= prev["macd_signal"] and m > s
    crossed_dn = prev["macd"] >= prev["macd_signal"] and m < s
    if crossed_up:
        sig, txt = "Mua", "MACD vừa cắt lên đường tín hiệu: tín hiệu tăng mới hình thành."
    elif crossed_dn:
        sig, txt = "Bán", "MACD vừa cắt xuống đường tín hiệu: tín hiệu giảm mới hình thành."
    elif m > s:
        sig, txt = "Mua", "MACD đang nằm trên đường tín hiệu: động lượng tăng."
    else:
        sig, txt = "Bán", "MACD đang nằm dưới đường tín hiệu: động lượng giảm."
    out["macd"] = {"macd": _f(m), "signal_line": _f(s), "histogram": _f(h), "signal": sig, "text": txt}

    # Bollinger
    up, mid, lo = _f(last["bb_upper"], 2), _f(last["bb_mid"], 2), _f(last["bb_lower"], 2)
    if up is None:
        sig, txt = "Chờ", "Chưa đủ dữ liệu để tính Bollinger."
    elif close >= up:
        sig, txt = "Bán", "Giá chạm/vượt dải trên Bollinger: có thể đang căng quá mức."
    elif close <= lo:
        sig, txt = "Mua", "Giá chạm/thủng dải dưới Bollinger: có thể đang bán quá mức."
    else:
        sig, txt = "Chờ", "Giá nằm trong hai dải Bollinger: biến động bình thường."
    out["bollinger"] = {"upper": up, "middle": mid, "lower": lo, "signal": sig, "text": txt}

    # Volume
    v, a = float(last["volume"]), _f(last["vol_avg20"], 0)
    if a:
        ratio = round(v / a, 2)
        if ratio >= 1.5:
            note = "thanh khoản tăng mạnh, tín hiệu giá đáng tin hơn."
        elif ratio < 0.7:
            note = "thanh khoản thấp, tín hiệu giá kém tin cậy."
        else:
            note = "thanh khoản bình thường."
        out["volume"] = {"value": int(v), "avg20": int(a), "ratio": ratio,
                         "text": f"Volume ≈ {ratio:.1f} lần trung bình 20 phiên: {note}"}
    else:
        out["volume"] = {"value": int(v), "avg20": None, "ratio": None,
                         "text": "Chưa đủ dữ liệu để so volume với trung bình 20 phiên."}
    return out

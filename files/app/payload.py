"""Ghép dữ liệu + chỉ báo + mô hình + kiến nghị thành JSON trả về cho frontend."""
import threading
import time

import pandas as pd

from . import data_service
from .indicators import compute_indicators, explain_latest
from .patterns import detect_patterns
from .recommendation import recommend

_IND_COLS = ["rsi14", "sma20", "sma50", "sma200", "ema12", "ema26", "macd", "macd_signal", "macd_hist",
             "bb_mid", "bb_upper", "bb_lower", "vol_avg20"]

# Cache trong RAM: giảm số lần gọi nguồn dữ liệu (tránh bị giới hạn request, nhanh hơn trên Render free)
_TTL_SECONDS = 600
_MAX_ENTRIES = 64
_cache: dict = {}
_lock = threading.Lock()


def build_payload(symbol: str, days: int = 700) -> dict:
    df = data_service.fetch_history(symbol, days)
    if len(df) < 30:
        raise ValueError(f"Không lấy được dữ liệu cho mã '{symbol}': chỉ có {len(df)} phiên, quá ít để phân tích.")
    df = compute_indicators(df)
    analysis = explain_latest(df)
    patterns = detect_patterns(df)
    rec = recommend(df, analysis, patterns)

    c = df.copy()
    c["time"] = c["time"].dt.strftime("%Y-%m-%d")
    c[_IND_COLS] = c[_IND_COLS].round(4)
    c["volume"] = c["volume"].astype("int64")
    # NaN -> None (JSON null)
    candles = c.astype(object).where(pd.notna(c), None).to_dict("records")
    last = df.iloc[-1]
    return {"symbol": symbol.strip().upper(), "count": int(len(df)),
            "last_date": df["time"].iloc[-1].strftime("%Y-%m-%d"),
            "last_close": round(float(last["close"]), 2),
            "analysis": analysis, "patterns": patterns, "recommendation": rec, "candles": candles}


def get_payload(symbol: str, days: int = 700) -> dict:
    """build_payload có cache theo (mã, days). Lỗi không được cache."""
    key = (symbol.strip().upper(), days)
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < _TTL_SECONDS:
            return hit[1]
    result = build_payload(symbol, days)
    with _lock:
        _cache[key] = (now, result)
        while len(_cache) > _MAX_ENTRIES:
            _cache.pop(min(_cache, key=lambda k: _cache[k][0]))
    return result

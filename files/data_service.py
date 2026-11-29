"""Lấy dữ liệu giá cổ phiếu HOSE trực tiếp từ API công khai (không dùng vnstock).

Nguồn 1: VCI (Vietcap)  POST https://trading.vietcap.com.vn/api/chart/OHLCChart/gap-chart
Nguồn 2: TCBS           GET  https://apipubaws.tcbs.com.vn/stock-insight/v1/stock/bars-long-term
Đây là API không chính thức: có thể đổi định dạng hoặc chặn IP máy chủ cloud. Khi một nguồn lỗi,
code tự thử nguồn kế tiếp và trả thông báo tiếng Việt kèm chi tiết từng nguồn.
Đơn vị giá trả ra: nghìn đồng (60.5 = 60.500đ).
"""
import re
import time
from datetime import date, timedelta

import pandas as pd
import requests

_SYMBOL_RE = re.compile(r"^[A-Za-z0-9]{2,10}$")
_COLS = ["time", "open", "high", "low", "close", "volume"]
TIMEOUT = 15
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")


def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Chuẩn hóa về: time (datetime), open/high/low/close/volume (số), tăng dần theo time, giá = nghìn đồng."""
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    df = df.rename(columns={"date": "time", "tradingdate": "time", "trading_date": "time"})
    missing = [c for c in _COLS if c not in df.columns]
    if missing:
        raise ValueError(f"Dữ liệu thiếu cột: {', '.join(missing)}")
    df = df[_COLS].copy()
    df["time"] = pd.to_datetime(df["time"])
    for c in _COLS[1:]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["open", "high", "low", "close"])
    df["volume"] = df["volume"].fillna(0)
    if len(df) and df["close"].median() >= 1000:  # nguồn trả đơn vị đồng -> đổi sang nghìn đồng
        df[["open", "high", "low", "close"]] /= 1000
    return df.sort_values("time").drop_duplicates("time").reset_index(drop=True)


def _fetch_vci(symbol: str, days: int) -> pd.DataFrame:
    count_back = int(days * 5 / 7) + 20  # số phiên giao dịch ước lượng
    r = requests.post(
        "https://trading.vietcap.com.vn/api/chart/OHLCChart/gap-chart",
        json={"timeFrame": "ONE_DAY", "symbols": [symbol], "to": int(time.time()) + 86400, "countBack": count_back},
        headers={"User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json",
                 "Origin": "https://trading.vietcap.com.vn", "Referer": "https://trading.vietcap.com.vn/"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    data = r.json()
    if not isinstance(data, list) or not data or not data[0].get("t"):
        raise ValueError("không có dữ liệu")
    d = data[0]
    t = pd.to_datetime(pd.to_numeric(pd.Series(d["t"])), unit="s", utc=True)
    t = t.dt.tz_convert("Asia/Ho_Chi_Minh").dt.tz_localize(None).dt.normalize()
    return pd.DataFrame({"time": t, "open": d["o"], "high": d["h"], "low": d["l"], "close": d["c"], "volume": d["v"]})


def _fetch_tcbs(symbol: str, days: int) -> pd.DataFrame:
    count_back = int(days * 5 / 7) + 20
    r = requests.get(
        "https://apipubaws.tcbs.com.vn/stock-insight/v1/stock/bars-long-term",
        params={"ticker": symbol, "type": "stock", "resolution": "D", "to": int(time.time()) + 86400,
                "countBack": count_back},
        headers={"User-Agent": UA, "Accept": "application/json", "Origin": "https://tcinvest.tcbs.com.vn",
                 "Referer": "https://tcinvest.tcbs.com.vn/"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    rows = (r.json() or {}).get("data") or []
    if not rows:
        raise ValueError("không có dữ liệu")
    df = pd.DataFrame(rows)
    df["tradingDate"] = pd.to_datetime(df["tradingDate"]).dt.tz_localize(None).dt.normalize()
    return df[["tradingDate", "open", "high", "low", "close", "volume"]]


SOURCES = [("VCI", _fetch_vci), ("TCBS", _fetch_tcbs)]


def fetch_history(symbol: str, days: int = 700) -> pd.DataFrame:
    """Lấy ~`days` ngày lịch. Thử lần lượt các nguồn (mỗi nguồn 2 lần); lỗi thì raise ValueError (tiếng Việt)."""
    symbol = (symbol or "").strip().upper()
    if not _SYMBOL_RE.match(symbol):
        raise ValueError(f"Mã '{symbol}' không hợp lệ (chỉ gồm chữ/số, 2–10 ký tự).")
    cutoff = pd.Timestamp(date.today() - timedelta(days=days))
    errors = []
    for name, fn in SOURCES:
        for attempt in range(2):
            try:
                df = _normalize(fn(symbol, days))
                df = df[df["time"] >= cutoff].reset_index(drop=True)
                if len(df):
                    return df
                errors.append(f"{name}: không có dữ liệu")
                break  # nguồn trả rỗng thì không cần thử lại
            except Exception as e:  # lỗi mạng, HTTP, JSON, định dạng...
                if attempt == 0:
                    time.sleep(1)
                else:
                    errors.append(f"{name}: {type(e).__name__} {str(e)[:120]}")
    raise ValueError(
        f"Không lấy được dữ liệu cho mã '{symbol}'. Hãy kiểm tra mã có thuộc HOSE không, "
        f"hoặc thử lại sau ít phút (nguồn dữ liệu có thể đang chặn hoặc giới hạn request). "
        f"Chi tiết: " + " | ".join(errors)
    )

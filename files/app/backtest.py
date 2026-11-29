"""Backtest điểm kiến nghị theo nhiều ngưỡng + tìm các thời điểm quá khứ giống hiện tại.

Nguyên tắc chống "nhìn trước tương lai" (look-ahead):
- Điểm tại phiên t chỉ dùng dữ liệu đến hết phiên t (chỉ báo và mô hình nến đều là nhân quả).
- Chiến lược mô phỏng: tín hiệu ở phiên t -> khớp lệnh ở GIÁ MỞ CỬA phiên t+1.
- Có tính phí: mua 0,15%; bán 0,15% + thuế 0,1% (ước lượng, có thể khác thực tế).
Kết quả quá khứ không đảm bảo tương lai; mẫu càng nhỏ càng kém tin cậy.
"""
import threading
import time

import numpy as np
import pandas as pd

from . import data_service
from .indicators import compute_indicators
from .patterns import detect_patterns
from .recommendation import _AGE_W, _CONF_W

THRESHOLDS = [1.0, 1.5, 2.0, 2.5, 3.0]
HORIZONS = [5, 10, 20]
START = 200               # bỏ 200 phiên đầu (SMA200 chưa đủ dữ liệu)
COST_BUY, COST_SELL = 0.0015, 0.0025
MIN_ROWS = START + 60


# ------------------------------------------------------------------ điểm theo từng phiên
def score_series(d: pd.DataFrame, patterns: list) -> np.ndarray:
    """Điểm kiến nghị tại MỌI phiên, cùng quy tắc với recommendation.recommend()."""
    n = len(d)
    col = lambda k: d[k].to_numpy(float)
    c = col("close")
    s = np.zeros(n)
    with np.errstate(invalid="ignore"):
        rsi = col("rsi14")
        s += np.where(rsi <= 30, 1.0, np.where(rsi >= 70, -1.0, 0.0))
        s += np.where(col("ema12") > col("ema26"), 1.0, -1.0)
        s += np.where(col("macd") > col("macd_signal"), 1.0, -1.0)
        s += np.where(c >= col("bb_upper"), -1.0, np.where(c <= col("bb_lower"), 1.0, 0.0))
        for k in ("sma50", "sma200"):
            v = col(k)
            s += np.where(np.isnan(v), 0.0, np.where(c >= v, 0.5, -0.5))
    pat = np.zeros(n)
    for p in patterns:
        if p["type"] != "neutral":
            pat[p["index"]] += _CONF_W[p["confidence"]] * (1 if p["type"] == "bullish" else -1)
    for age, w in enumerate(_AGE_W):  # phiên t chịu ảnh hưởng của mô hình ở t, t-1, t-2
        s[age:] += w * pat[: n - age]
    return np.round(s, 2)


# ------------------------------------------------------------------ mô phỏng chiến lược
def run_strategy(op, cl, score, T, lo, hi) -> dict:
    """Chỉ mua (không bán khống): mua khi điểm >= T, bán khi điểm <= -T; khớp ở giá mở cửa phiên sau."""
    eq, ref, holding, entry = 1.0, None, False, None
    peak, mdd, days_in, trades = 1.0, 0.0, 0, []

    def close_trade(exit_price):
        trades.append(exit_price / entry * (1 - COST_BUY) * (1 - COST_SELL) - 1)

    for t in range(lo, hi):
        if t > lo:
            sig = score[t - 1]
            if holding and sig <= -T:
                eq *= op[t] / ref * (1 - COST_SELL)
                close_trade(op[t]); holding = False
            elif not holding and sig >= T:
                eq *= 1 - COST_BUY
                ref = entry = op[t]; holding = True
        if holding:
            eq *= cl[t] / ref; ref = cl[t]; days_in += 1
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    if holding:  # đóng lệnh còn mở ở giá đóng cửa cuối
        eq *= 1 - COST_SELL
        close_trade(cl[hi - 1])
    return {"total": eq - 1, "bh": cl[hi - 1] / cl[lo] - 1, "mdd": mdd, "trades": trades,
            "exposure": days_in / max(1, hi - lo)}


def analyze_symbol(d: pd.DataFrame, score: np.ndarray) -> dict:
    """Số liệu thô của một mã (để gộp nhiều mã)."""
    n = len(d)
    op, cl = d["open"].to_numpy(float), d["close"].to_numpy(float)
    lo, mid = START, START + (n - START) // 2
    fwd = {}
    for h in HORIZONS:
        r = np.full(n, np.nan)
        r[: n - h] = cl[h:] / cl[: n - h] - 1
        fwd[h] = r
    ok = np.arange(n) >= START
    raw = {"n": n, "eval": n - START, "from": d["time"].iloc[START].strftime("%Y-%m-%d"),
           "to": d["time"].iloc[-1].strftime("%Y-%m-%d"),
           "base": {h: fwd[h][ok & ~np.isnan(fwd[h])] for h in HORIZONS}, "T": {}}
    for T in THRESHOLDS:
        entry = {"strategy": {"full": run_strategy(op, cl, score, T, lo, n),
                              "first": run_strategy(op, cl, score, T, lo, mid),
                              "second": run_strategy(op, cl, score, T, mid, n)},
                 "mua": {}, "ban": {}}
        for side, mask in (("mua", score >= T), ("ban", score <= -T)):
            mask = mask & ok
            episodes = int(np.sum(mask & ~np.r_[False, mask[:-1]]))
            entry[side] = {"episodes": episodes,
                           "r": {h: fwd[h][mask & ~np.isnan(fwd[h])] for h in HORIZONS}}
        raw["T"][T] = entry
    return raw


# ------------------------------------------------------------------ tổng hợp (gộp 1 hoặc nhiều mã)
def _pct(x, nd=2):
    return None if x is None or not np.isfinite(x) else round(float(x) * 100, nd)


def _sig_stats(side, r, base):
    if len(r) == 0:
        return {"n": 0}
    win = float(np.mean(r > 0)) if side == "mua" else float(np.mean(r < 0))
    bwin = float(np.mean(base > 0)) if side == "mua" else float(np.mean(base < 0))
    edge = (r.mean() - base.mean()) if side == "mua" else (base.mean() - r.mean())  # dương = có lợi
    return {"n": int(len(r)), "avg": _pct(r.mean()), "median": _pct(np.median(r)), "win": _pct(win, 1),
            "base_avg": _pct(base.mean()), "base_win": _pct(bwin, 1), "edge": _pct(edge)}


def summarize(raws: list) -> dict:
    out = []
    for T in THRESHOLDS:
        row = {"threshold": T, "signals": {"mua": {}, "ban": {}}, "strategy": {}}
        for side in ("mua", "ban"):
            for h in HORIZONS:
                r = np.concatenate([x["T"][T][side]["r"][h] for x in raws])
                base = np.concatenate([x["base"][h] for x in raws])
                st = _sig_stats(side, r, base)
                st["episodes"] = int(sum(x["T"][T][side]["episodes"] for x in raws))
                row["signals"][side][str(h)] = st
        for part in ("full", "first", "second"):
            res = [x["T"][T]["strategy"][part] for x in raws]
            tr = np.array([t for q in res for t in q["trades"]], float)
            row["strategy"][part] = {
                "trades": int(len(tr)),
                "win": _pct(np.mean(tr > 0), 1) if len(tr) else None,
                "avg_trade": _pct(tr.mean()) if len(tr) else None,
                "total": _pct(np.mean([q["total"] for q in res])),
                "bh": _pct(np.mean([q["bh"] for q in res])),
                "mdd": _pct(np.mean([q["mdd"] for q in res])),
                "exposure": _pct(np.mean([q["exposure"] for q in res]), 0)}
        out.append(row)
    return {"thresholds": out, "n_symbols": len(raws), "eval_sessions": int(sum(x["eval"] for x in raws)),
            "period": {"from": min(x["from"] for x in raws), "to": max(x["to"] for x in raws)}}


# ------------------------------------------------------------------ tìm tình huống tương tự
def _features(d: pd.DataFrame) -> pd.DataFrame:
    c = d["close"]
    rng = (d["bb_upper"] - d["bb_lower"]).replace(0, np.nan)
    return pd.DataFrame({
        "rsi": d["rsi14"] / 100,
        "so_sma20": c / d["sma20"] - 1,
        "so_sma50": c / d["sma50"] - 1,
        "so_sma200": c / d["sma200"] - 1,
        "macd_hist": d["macd_hist"] / c,
        "vi_tri_bb": (c - d["bb_lower"]) / rng,
        "volume": np.log((d["volume"] + 1) / (d["vol_avg20"] + 1)).clip(-2, 2),
        "ret5": c.pct_change(5),
        "ret20": c.pct_change(20)}).replace([np.inf, -np.inf], np.nan)


def find_similar(d: pd.DataFrame, score: np.ndarray, k: int = 8, spacing: int = 10, min_future: int = 5) -> dict:
    """k thời điểm quá khứ có "bức tranh kỹ thuật" gần nhất với phiên cuối (khoảng cách Euclid sau chuẩn hóa)."""
    n = len(d)
    X = _features(d)
    if X.iloc[-1].isna().any():
        raise ValueError("Chưa đủ dữ liệu chỉ báo ở phiên cuối để tìm tình huống tương tự.")
    cand = np.array([t for t in range(n - min_future) if not X.iloc[t].isna().any()])
    if len(cand) < 30:
        raise ValueError("Lịch sử quá ngắn để tìm tình huống tương tự (cần thêm dữ liệu).")
    Xc = X.iloc[cand].to_numpy(float)
    mu, sd = Xc.mean(0), Xc.std(0)
    sd[sd == 0] = 1
    z, now = (Xc - mu) / sd, (X.iloc[-1].to_numpy(float) - mu) / sd
    dist = np.sqrt(((z - now) ** 2).sum(1))
    chosen = []
    for i in np.argsort(dist):  # chọn tham lam, cách nhau >= spacing phiên để không trùng lặp
        if all(abs(cand[i] - cand[j]) >= spacing for j in chosen):
            chosen.append(i)
        if len(chosen) == k:
            break
    cl = d["close"].to_numpy(float)
    analogs, paths = [], []
    for i in chosen:
        t = int(cand[i])
        path = [round(float(cl[t + j] / cl[t] - 1) * 100, 2) if t + j < n else None for j in range(21)]
        paths.append(path)
        analogs.append({"index": t, "time": d["time"].iloc[t].strftime("%Y-%m-%d"),
                        "distance": round(float(dist[i]), 2),
                        "similarity_pct": round(float(np.mean(dist > dist[i])) * 100, 1),
                        "score": float(score[t]), "ret5": path[5], "ret10": path[10], "ret20": path[20],
                        "path": path})
    summary = {}
    for h in HORIZONS:
        v = np.array([p[h] for p in paths if p[h] is not None], float)
        summary[str(h)] = ({"n": int(len(v)), "avg": round(float(v.mean()), 2), "median": round(float(np.median(v)), 2),
                            "p25": round(float(np.percentile(v, 25)), 2), "p75": round(float(np.percentile(v, 75)), 2),
                            "up": round(float(np.mean(v > 0)) * 100, 1)} if len(v) else {"n": 0})
    proj = {"median": [], "p25": [], "p75": []}
    for j in range(1, 21):
        v = np.array([p[j] for p in paths if p[j] is not None], float)
        ok = len(v) >= 3
        proj["median"].append(round(float(np.median(v)), 2) if ok else None)
        proj["p25"].append(round(float(np.percentile(v, 25)), 2) if ok else None)
        proj["p75"].append(round(float(np.percentile(v, 75)), 2) if ok else None)
    return {"k": len(analogs), "spacing": spacing, "n_candidates": int(len(cand)),
            "analogs": analogs, "summary": summary, "projection": proj}


# ------------------------------------------------------------------ dịch vụ (có cache)
_TTL, _MAX = 600, 32
_cache: dict = {}
_lock = threading.Lock()


def _analyze(symbol: str, days: int) -> dict:
    key = (symbol.strip().upper(), days)
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < _TTL:
            return hit[1]
    df = data_service.fetch_history(symbol, days)
    if len(df) < MIN_ROWS:
        raise ValueError(f"Mã '{symbol.upper()}' chỉ có {len(df)} phiên, cần ít nhất {MIN_ROWS} phiên để backtest.")
    d = compute_indicators(df)
    score = score_series(d, detect_patterns(d))
    res = {"raw": analyze_symbol(d, score), "d": d, "score": score}
    with _lock:
        _cache[key] = (time.time(), res)
        while len(_cache) > _MAX:
            _cache.pop(min(_cache, key=lambda x: _cache[x][0]))
    return res


def get_backtest(symbol: str, days: int = 1800) -> dict:
    a = _analyze(symbol, days)
    d, score = a["d"], a["score"]
    return {"symbol": symbol.strip().upper(), "sessions": int(len(d)), "last_date": d["time"].iloc[-1].strftime("%Y-%m-%d"),
            "last_close": round(float(d["close"].iloc[-1]), 2), "score_now": float(score[-1]),
            "horizons": HORIZONS, "costs": {"buy": COST_BUY * 100, "sell": COST_SELL * 100},
            "backtest": summarize([a["raw"]]), "similar": find_similar(d, score)}


def get_backtest_multi(symbols: list, days: int = 1800) -> dict:
    raws, ok, errors = [], [], {}
    for s in symbols:
        try:
            raws.append(_analyze(s, days)["raw"]); ok.append(s.strip().upper())
        except ValueError as e:
            errors[s.strip().upper()] = str(e)[:200]
    if not raws:
        raise ValueError("Không lấy được dữ liệu cho bất kỳ mã nào. " + " | ".join(f"{k}: {v}" for k, v in errors.items()))
    return {"symbols_ok": ok, "errors": errors, "horizons": HORIZONS, "backtest": summarize(raws)}

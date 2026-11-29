"""Test backtest bằng dữ liệu giả (không cần Internet)."""
import numpy as np
import pandas as pd
import pytest

from app import backtest as bt
from app import data_service
from app.indicators import compute_indicators, explain_latest
from app.patterns import detect_patterns
from app.recommendation import recommend


def fake_df(n=800, seed=1):
    rng = np.random.default_rng(seed)
    close = 60 * np.exp(np.cumsum(rng.normal(0.0002, 0.013, n)))
    op = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.004, n))
    hi = np.maximum(op, close) * (1 + abs(rng.normal(0, 0.004, n)))
    lo = np.minimum(op, close) * (1 - abs(rng.normal(0, 0.004, n)))
    return pd.DataFrame({"time": pd.bdate_range("2022-01-03", periods=n), "open": op, "high": hi, "low": lo,
                         "close": close, "volume": rng.integers(1_000_000, 3_000_000, n).astype(float)})


def test_diem_theo_phien_khop_voi_recommend_va_khong_nhin_truoc():
    # So điểm vector hóa với recommend() chạy trên dữ liệu bị cắt đến phiên t: nếu khớp thì không có look-ahead.
    for seed in (1, 2, 3):
        d = compute_indicators(fake_df(seed=seed))
        full = bt.score_series(d, detect_patterns(d))
        for t in (250, 400, 555, 700):
            cut = d.iloc[: t + 1].reset_index(drop=True)
            rec = recommend(cut, explain_latest(cut), detect_patterns(cut))
            assert full[t] == pytest.approx(rec["score"], abs=0.011), (seed, t, full[t], rec["score"])


def test_chien_luoc_khop_lenh_o_gia_mo_cua_phien_sau():
    op = np.array([10, 11, 12, 13, 14, 15.0])
    cl = np.array([10, 11.5, 12.5, 13.5, 14.5, 15.5])
    score = np.array([3, 0, -3, 0, 0, 0.0])  # tín hiệu mua ở phiên 0, bán ở phiên 2
    r = bt.run_strategy(op, cl, score, 2.0, 0, 6)
    want = op[3] / op[1] * (1 - bt.COST_BUY) * (1 - bt.COST_SELL) - 1  # mua mở cửa phiên 1, bán mở cửa phiên 3
    assert len(r["trades"]) == 1 and r["trades"][0] == pytest.approx(want)
    assert r["total"] == pytest.approx(want)


def test_tin_hieu_o_phien_cuoi_khong_tao_lenh():
    op = np.array([10, 11, 12.0]); cl = np.array([10, 11, 12.0]); score = np.array([0, 0, 5.0])
    r = bt.run_strategy(op, cl, score, 2.0, 0, 3)
    assert r["trades"] == [] and r["total"] == 0


def test_tong_hop_va_so_tin_hieu_giam_khi_tang_nguong():
    d = compute_indicators(fake_df())
    score = bt.score_series(d, detect_patterns(d))
    s = bt.summarize([bt.analyze_symbol(d, score)])
    assert s["n_symbols"] == 1 and [r["threshold"] for r in s["thresholds"]] == bt.THRESHOLDS
    counts = [r["signals"]["mua"]["5"].get("n", 0) for r in s["thresholds"]]
    assert counts == sorted(counts, reverse=True)
    assert all(r["signals"]["mua"]["5"].get("episodes", 0) <= r["signals"]["mua"]["5"].get("n", 0) + 20 for r in s["thresholds"])


def test_tinh_huong_tuong_tu():
    d = compute_indicators(fake_df())
    score = bt.score_series(d, detect_patterns(d))
    sim = bt.find_similar(d, score, k=8, spacing=10)
    idx = sorted(a["index"] for a in sim["analogs"])
    assert 1 <= sim["k"] <= 8 and idx[-1] <= len(d) - 1 - 5
    assert all(b - a >= 10 for a, b in zip(idx, idx[1:]))
    assert all(0 <= a["similarity_pct"] <= 100 and len(a["path"]) == 21 and a["path"][0] == 0 for a in sim["analogs"])
    assert len(sim["projection"]["median"]) == 20


def test_gop_nhieu_ma_va_ghi_nhan_loi(monkeypatch=None):
    bt._cache.clear()
    orig = data_service.fetch_history

    def fake(symbol, days=700):
        if symbol.upper() == "BAD":
            raise ValueError("Không lấy được dữ liệu cho mã 'BAD'")
        return fake_df(seed=hash(symbol) % 100)

    data_service.fetch_history = fake
    try:
        r = bt.get_backtest_multi(["aaa", "bbb", "bad"])
        assert r["symbols_ok"] == ["AAA", "BBB"] and "BAD" in r["errors"] and r["backtest"]["n_symbols"] == 2
        one = bt.get_backtest("aaa")
        assert one["score_now"] == bt._analyze("aaa", 1800)["score"][-1]
    finally:
        data_service.fetch_history = orig
        bt._cache.clear()

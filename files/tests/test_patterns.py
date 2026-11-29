"""Unit test cho patterns.py: dựng nến giả cho từng mô hình rồi kiểm tra nhận diện đúng."""
import pandas as pd

from app.patterns import detect_patterns

FLAT = [100.0] * 6
DOWN = [100, 98, 96, 94, 92, 90]    # -10% trong 5 phiên -> giảm mạnh, nến cuối đóng cửa 90
UP = [100, 102, 104, 106, 108, 110]  # +10% -> tăng mạnh, nến cuối đóng cửa 110


def make_df(trend, candles):
    """25 phiên đi ngang + 6 phiên xu hướng + các nến của mô hình. candle = (o, h, l, c[, volume])."""
    rows = [(100, 100.2, 99.8, 100, 1000)] * 25
    rows += [(c - 0.1, c + 0.2, c - 0.3, c, 1000) for c in trend]
    rows += [x if len(x) == 5 else (*x, 1000) for x in candles]
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"])
    df["time"] = pd.date_range("2025-01-01", periods=len(df), freq="B")
    return df


def last_patterns(df):
    return {p["key"]: p for p in detect_patterns(df) if p["index"] == len(df) - 1}


CASES = [
    ("doji", DOWN, [(90, 91, 89, 90.05)]),
    ("hammer", DOWN, [(88, 89.1, 85, 89)]),
    ("inverted_hammer", DOWN, [(88, 92, 87.9, 89)]),
    ("shooting_star", UP, [(110.5, 115.5, 110.4, 111.5)]),
    ("bullish_engulfing", DOWN, [(90, 90.2, 88, 88.5), (88.2, 91.5, 88, 91)]),
    ("bearish_engulfing", UP, [(110, 112, 109.9, 111.5), (111.8, 112, 108.8, 109.5)]),
    ("morning_star", DOWN, [(90, 90.2, 85, 85.5), (84.8, 85.5, 84.2, 85), (85.5, 89.5, 85.4, 89.2)]),
    ("evening_star", UP, [(110, 115.2, 109.9, 115), (115.5, 116, 115.2, 115.3), (114.8, 114.9, 110.5, 110.8)]),
    ("bullish_harami", DOWN, [(90, 90.1, 84, 84.5), (85.5, 88.5, 85.4, 88)]),
    ("bearish_harami", UP, [(110, 116, 109.9, 115.5), (114.5, 114.6, 111.5, 112)]),
    ("piercing_line", DOWN, [(90, 90.2, 85.8, 86), (85.5, 88.7, 85.4, 88.5)]),
    ("dark_cloud_cover", UP, [(110, 114.2, 109.8, 114), (114.5, 114.6, 111.4, 111.5)]),
    ("three_white_soldiers", DOWN, [(90, 93.1, 89.9, 93), (92, 96.1, 91.9, 96), (94, 99.1, 93.9, 99)]),
    ("three_black_crows", UP, [(110, 110.1, 106.9, 107), (108, 108.1, 103.9, 104), (106, 106.1, 100.9, 101)]),
]


def test_nhan_dien_du_14_mo_hinh():
    assert len(CASES) == 14
    for key, trend, candles in CASES:
        found = last_patterns(make_df(trend, candles))
        assert key in found, f"Không nhận diện được {key}; thấy: {list(found)}"


def test_loai_mo_hinh_dung():
    for key, trend, candles in CASES:
        p = last_patterns(make_df(trend, candles))[key]
        assert p["type"] in ("bullish", "bearish", "neutral")
        assert p["confidence"] in ("cao", "trung bình", "thấp")
        assert p["explanation"] and p["context"]


def test_dao_chieu_can_xu_huong_truoc_do():
    # Cùng hình dạng nhưng sau giai đoạn đi ngang -> KHÔNG ghi nhận
    for key, _, candles in CASES:
        if key in ("three_white_soldiers", "three_black_crows"):
            continue  # hai mô hình này không yêu cầu xu hướng trước
        assert key not in last_patterns(make_df(FLAT, candles)), key
    # Búa sau xu hướng TĂNG cũng không hợp lệ
    assert "hammer" not in last_patterns(make_df(UP, [(88, 89.1, 85, 89)]))


def test_diem_tin_cay():
    # Nhấn chìm tăng: 2 nến (+1) + xu hướng mạnh (+1) + thân >= 1.5x (+1) + volume gấp > 1.2x (+1) = 4 -> "cao"
    df = make_df(DOWN, [(90, 90.2, 88, 88.5), (88.2, 91.5, 88, 91, 3000)])
    p = last_patterns(df)["bullish_engulfing"]
    assert p["score"] == 4 and p["confidence"] == "cao"
    # Búa sau xu hướng giảm mạnh, volume thường: 1 nến (0) + mạnh (+1) + chuẩn (+1) = 2 -> "trung bình"
    p = last_patterns(make_df(DOWN, [(88, 89.1, 85, 89)]))["hammer"]
    assert p["score"] == 2 and p["confidence"] == "trung bình"

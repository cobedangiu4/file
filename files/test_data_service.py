"""Test data_service bằng phản hồi giả (không cần Internet)."""
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from app import data_service as ds


def _resp(payload):
    r = MagicMock(); r.json.return_value = payload; r.raise_for_status.return_value = None
    return r


def _vci_payload(n=300, scale=1.0):
    now = pd.Timestamp.now().normalize()
    ts = [int((now - pd.Timedelta(days=n - i)).timestamp()) + 3600 for i in range(n)]
    px = [60.0 + i * 0.01 for i in range(n)]
    return [{"t": [str(t) for t in ts], "o": [p * scale for p in px], "h": [p * scale + .5 for p in px],
             "l": [p * scale - .5 for p in px], "c": [p * scale + .1 for p in px], "v": [1_000_000] * n}]


def test_vci_dung_dinh_dang():
    with patch.object(ds.requests, "post", return_value=_resp(_vci_payload())):
        df = ds.fetch_history("vcb", 700)
    assert list(df.columns) == ["time", "open", "high", "low", "close", "volume"]
    assert df["time"].is_monotonic_increasing and 55 < df["close"].iloc[-1] < 70


def test_tu_dong_doi_don_vi_dong_sang_nghin_dong():
    with patch.object(ds.requests, "post", return_value=_resp(_vci_payload(scale=1000))):
        df = ds.fetch_history("VCB", 700)
    assert 55 < df["close"].iloc[-1] < 70


def test_vci_loi_thi_dung_tcbs():
    rows = [{"tradingDate": (pd.Timestamp.now() - pd.Timedelta(days=20 - i)).strftime("%Y-%m-%dT00:00:00.000Z"),
             "open": 60500, "high": 61000, "low": 60000, "close": 60800, "volume": 900000} for i in range(20)]
    with patch.object(ds.requests, "post", side_effect=ConnectionError("chặn")), \
         patch.object(ds.requests, "get", return_value=_resp({"data": rows})), patch.object(ds.time, "sleep"):
        df = ds.fetch_history("FPT", 700)
    assert len(df) == 20 and df["close"].iloc[-1] == 60.8


def test_ca_hai_nguon_loi_thi_bao_loi_tieng_viet():
    with patch.object(ds.requests, "post", side_effect=ConnectionError("x")), \
         patch.object(ds.requests, "get", return_value=_resp({"data": []})), patch.object(ds.time, "sleep"):
        with pytest.raises(ValueError) as e:
            ds.fetch_history("ZZZZ", 700)
    assert "Không lấy được dữ liệu cho mã 'ZZZZ'" in str(e.value) and "VCI" in str(e.value)


def test_ma_khong_hop_le():
    with pytest.raises(ValueError):
        ds.fetch_history("A/../B", 700)

"""Bước 1 - Kiểm tra nguồn dữ liệu: lấy VCB, in 5 dòng đầu/cuối, dtypes và shape.

Chạy:            python scripts/demo_data.py
Chạy + ghi lại:  python scripts/demo_data.py --save   (ghi output THẬT vào cuối file này)
"""
import contextlib
import io
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.data_service import SOURCES, _normalize  # noqa: E402

MARKER = "# ----- OUTPUT THẬT -----"


def main():
    pd.set_option("display.width", 120)
    for name, fn in SOURCES:  # thử riêng từng nguồn để biết nguồn nào hoạt động
        try:
            df = _normalize(fn("VCB", 180))
            print(f"[nguồn: {name}] OK")
            print(df.head()); print(df.tail()); print(df.dtypes); print(df.shape)
        except Exception as e:
            print(f"[nguồn: {name}] LỖI: {type(e).__name__} {e}")


if __name__ == "__main__":
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        main()
    out = buf.getvalue()
    print(out)
    if "--save" in sys.argv:
        src = open(__file__, encoding="utf-8").read().split(MARKER)[0].rstrip()
        block = "\n".join("# " + ln for ln in out.splitlines())
        open(__file__, "w", encoding="utf-8").write(f"{src}\n\n\n{MARKER}\n{block}\n")
        print("Đã ghi output vào cuối file.")

# Chưa có output thật: file này chưa được chạy với kết nối mạng.
# Chạy `python scripts/demo_data.py --save` để ghi output thật vào đây.

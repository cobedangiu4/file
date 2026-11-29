"""Chạy nghiệm thu thật (cần Internet + đã pip install) và ghi kết quả vào README mục 'Kết quả mẫu'.

Chạy từ thư mục gốc dự án:  python scripts/capture_samples.py
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.main import app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402  (cần: pip install httpx)

KEYS = {"symbol", "count", "last_date", "last_close", "analysis", "patterns", "recommendation", "candles"}


def main():
    client, report, parts = TestClient(app), [], []
    demo = subprocess.run([sys.executable, str(ROOT / "scripts" / "demo_data.py")], capture_output=True, text=True, cwd=ROOT)
    parts.append("### demo_data.py\n```\n" + (demo.stdout or demo.stderr).strip() + "\n```")
    report.append(("demo_data.py in dữ liệu thật", demo.returncode == 0 and "(" in demo.stdout))

    h = client.get("/api/health")
    parts.append("### /api/health\n```\n" + h.text + "\n```")
    for sym in ("VCB", "FPT", "HPG"):
        r = client.get(f"/api/stock/{sym}")
        ok = r.status_code == 200 and KEYS <= set(r.json())
        report.append((f"/api/stock/{sym} 200 + đúng schema", ok))
        if sym == "VCB" and ok:
            j = r.json(); j["candles"] = j["candles"][-2:]; j["patterns"] = j["patterns"][-2:]
            parts.append("### /api/stock/VCB (rút gọn)\n```json\n" + json.dumps(j, ensure_ascii=False, indent=1) + "\n```")
    z = client.get("/api/stock/ZZZZ")
    report.append(("/api/stock/ZZZZ trả 404 + tiếng Việt", z.status_code == 404 and "Không lấy được" in z.text))
    parts.append("### /api/stock/ZZZZ\n```\nHTTP " + str(z.status_code) + " " + z.text[:300] + "\n```")

    text = "\n\n".join(parts) + "\n\n### Nghiệm thu tự động\n" + "\n".join(f"- [{'x' if ok else ' '}] {n}" for n, ok in report)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    a, b = "<!-- SAMPLE:START -->", "<!-- SAMPLE:END -->"
    readme = readme.split(a)[0] + a + "\n" + text + "\n" + b + readme.split(b)[1]
    (ROOT / "README.md").write_text(readme, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()

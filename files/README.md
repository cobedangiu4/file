# Phân tích cổ phiếu HOSE

Ứng dụng web (FastAPI + HTML/JS thuần) phân tích cổ phiếu sàn HOSE bằng dữ liệu thật từ API công khai của VCI và TCBS:
chỉ báo (RSI, SMA, EMA, MACD, Bollinger, Volume), 14 mô hình nến và kiến nghị Mua / Bán / Chờ.
Giá tính theo **nghìn đồng** (60.5 = 60.500đ). **Chỉ mang tính tham khảo, không phải lời khuyên đầu tư.**

## Chạy trong VS Code (từng bước)
1. Cài **Python 3.10+** (https://www.python.org/downloads/), tick "Add to PATH" trên Windows.
2. VS Code: *File → Open Folder…* chọn thư mục `vn-stock-analyzer`.
3. Mở Terminal (Ctrl+`) và tạo môi trường ảo: `python -m venv .venv`
4. Kích hoạt:
   - Windows PowerShell: `.venv\Scripts\Activate.ps1` (nếu bị chặn: `Set-ExecutionPolicy -Scope Process Bypass`)
   - macOS/Linux: `source .venv/bin/activate`
5. Chọn interpreter: Ctrl+Shift+P → *Python: Select Interpreter* → chọn `.venv`.
6. Cài thư viện: `pip install -r requirements.txt`
7. Kiểm tra nguồn dữ liệu: `python scripts/demo_data.py`
8. Chạy server: `uvicorn app.main:app --reload --port 8000` hoặc nhấn **F5** (cấu hình trong `.vscode/launch.json`).
9. Mở http://localhost:8000 (cần Internet để tải biểu đồ từ CDN và dữ liệu từ VCI/TCBS).

Test: `pip install -r requirements-dev.txt` rồi `pytest -v`.

## API
- `GET /api/health` → `{"status":"ok"}`
- `GET /api/stock/{symbol}?days=700` → chỉ báo, mô hình nến, kiến nghị và nến (NaN → null). Mã không có dữ liệu → HTTP 404 kèm `detail` tiếng Việt.

## Kết quả mẫu
Điền output THẬT bằng lệnh: `pip install httpx` rồi `python scripts/capture_samples.py` (cần Internet).
<!-- SAMPLE:START -->
_Chưa có output thật: README này được tạo trong môi trường không có Internet nên chưa gọi được nguồn dữ liệu thật._
<!-- SAMPLE:END -->

## Triển khai lên Render
Repo phải có `requirements.txt`, `render.yaml`, `.python-version`, thư mục `app/` và `frontend/` **ở thư mục gốc** (không bọc trong thư mục con).

**Cách 1 – Blueprint (khuyên dùng):** đẩy code lên GitHub → Render Dashboard → *New → Blueprint* → chọn repo. Render đọc `render.yaml`.

**Cách 2 – Tạo thủ công:** *New → Web Service* → chọn repo, rồi điền:
- Runtime: `Python 3`; Root Directory: để trống
- Build Command: `pip install --upgrade pip && pip install -r requirements.txt`
- Start Command: `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Environment: `PYTHON_VERSION` = `3.11.9`
- Health Check Path: `/api/health`

Sau khi deploy, mở `https://<tên-service>.onrender.com/api/health` (phải ra `{"status":"ok"}`) rồi mở trang chủ.

**Lưu ý**
- Gói Free ngủ sau ~15 phút không dùng; lần đầu mở lại mất ~30–60 giây. Kết quả mỗi mã được cache 10 phút trong RAM.
- Ứng dụng gọi API công khai không chính thức của VCI và TCBS. Một số nguồn có thể chặn hoặc giới hạn IP của máy chủ cloud; khi đó API trả 404 kèm thông báo tiếng Việt và chi tiết lỗi từng nguồn. Hãy xem *Logs* trên Render.
- Lỗi `No module named uvicorn` lúc chạy thường do: Build Command trống/khác `pip install -r requirements.txt`, `requirements.txt` không nằm ở thư mục gốc (hoặc Root Directory sai), hoặc đổi Python version mà chưa *Clear build cache & deploy*. Lỗi `No module named backend` do Start Command còn là `backend.main` – phải là `app.main`.


"""FastAPI: API /api/* + phục vụ frontend tĩnh tại '/'.

Chạy local:   uvicorn app.main:app --reload --port 8000
Chạy Render:  python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT
"""
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from .payload import get_payload

app = FastAPI(title="Phân tích cổ phiếu HOSE")
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/stock/{symbol}")
def stock(symbol: str, days: int = Query(700, ge=60, le=3000)):
    try:
        return get_payload(symbol, days)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# Phải mount SAU các route /api
app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")

if __name__ == "__main__":  # python -m app.main  (đọc cổng từ biến PORT của Render)
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))

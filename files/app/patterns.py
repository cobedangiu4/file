"""Nhận diện 14 mô hình nến Nhật. Mô hình được xét tại nến cuối của mô hình (chỉ số i)."""
import numpy as np
import pandas as pd

# key: (tên tiếng Việt, tên ngắn, loại, xu hướng trước đó bắt buộc, giải thích)
META = {
    "doji": ("Doji", "Doji", "neutral", "any",
             "Giá mở cửa và đóng cửa gần bằng nhau: phe mua và bán giằng co, xu hướng trước đó có thể chững lại."),
    "hammer": ("Búa (Hammer)", "Búa ↑", "bullish", "down",
               "Bóng dưới dài, thân nhỏ ở phía trên sau xu hướng giảm: lực bán bị hấp thụ, có thể đảo chiều tăng."),
    "inverted_hammer": ("Búa ngược (Inverted Hammer)", "Búa ngược ↑", "bullish", "down",
                        "Bóng trên dài, thân nhỏ ở phía dưới sau xu hướng giảm: phe mua bắt đầu thử sức, cần nến xác nhận."),
    "shooting_star": ("Sao băng (Shooting Star)", "Sao băng ↓", "bearish", "up",
                      "Bóng trên dài, thân nhỏ ở phía dưới sau xu hướng tăng: giá bị đẩy lên rồi bị bán mạnh, có thể đảo chiều giảm."),
    "bullish_engulfing": ("Nhấn chìm tăng (Bullish Engulfing)", "Nhấn chìm ↑", "bullish", "down",
                          "Nến tăng có thân bao trùm hoàn toàn thân nến giảm trước đó: phe mua giành quyền kiểm soát sau xu hướng giảm."),
    "bearish_engulfing": ("Nhấn chìm giảm (Bearish Engulfing)", "Nhấn chìm ↓", "bearish", "up",
                          "Nến giảm có thân bao trùm hoàn toàn thân nến tăng trước đó: phe bán giành quyền kiểm soát sau xu hướng tăng."),
    "morning_star": ("Sao mai (Morning Star)", "Sao mai ↑", "bullish", "down",
                     "Ba nến: nến giảm dài, nến thân nhỏ, rồi nến tăng mạnh: tín hiệu đáy và đảo chiều tăng."),
    "evening_star": ("Sao hôm (Evening Star)", "Sao hôm ↓", "bearish", "up",
                     "Ba nến: nến tăng dài, nến thân nhỏ, rồi nến giảm mạnh: tín hiệu đỉnh và đảo chiều giảm."),
    "bullish_harami": ("Harami tăng (Bullish Harami)", "Harami ↑", "bullish", "down",
                       "Nến tăng nhỏ nằm gọn trong thân nến giảm lớn trước đó: đà giảm yếu dần, có thể đảo chiều."),
    "bearish_harami": ("Harami giảm (Bearish Harami)", "Harami ↓", "bearish", "up",
                       "Nến giảm nhỏ nằm gọn trong thân nến tăng lớn trước đó: đà tăng yếu dần, có thể đảo chiều."),
    "piercing_line": ("Xuyên thấu (Piercing Line)", "Xuyên thấu ↑", "bullish", "down",
                      "Nến tăng mở cửa thấp rồi đóng cửa vượt quá nửa thân nến giảm trước: lực mua quay lại sau xu hướng giảm."),
    "dark_cloud_cover": ("Mây đen che phủ (Dark Cloud Cover)", "Mây đen ↓", "bearish", "up",
                         "Nến giảm mở cửa cao rồi đóng cửa dưới nửa thân nến tăng trước: lực bán xuất hiện sau xu hướng tăng."),
    "three_white_soldiers": ("Ba chàng lính trắng (Three White Soldiers)", "3 lính trắng ↑", "bullish", None,
                             "Ba nến tăng liên tiếp, đóng cửa cao dần và gần đỉnh phiên: lực mua bền vững."),
    "three_black_crows": ("Ba con quạ đen (Three Black Crows)", "3 quạ đen ↓", "bearish", None,
                          "Ba nến giảm liên tiếp, đóng cửa thấp dần và gần đáy phiên: lực bán bền vững."),
}
N_CANDLES = {"morning_star": 3, "evening_star": 3, "three_white_soldiers": 3, "three_black_crows": 3,
             "bullish_engulfing": 2, "bearish_engulfing": 2, "bullish_harami": 2, "bearish_harami": 2,
             "piercing_line": 2, "dark_cloud_cover": 2}


def _trend(c: np.ndarray, s: int):
    """% thay đổi giá đóng cửa 5 phiên ngay trước nến đầu mô hình (chỉ số s). None nếu thiếu dữ liệu."""
    if s < 6 or c[s - 6] == 0:
        return None
    return float(c[s - 1] / c[s - 6] - 1)


def _trend_label(ch):
    if ch is None or abs(ch) < 0.03:
        return "flat"
    return "up" if ch > 0 else "down"


def detect_patterns(df: pd.DataFrame) -> list:
    d = df.reset_index(drop=True)
    o, h, l, c, v = (d[k].to_numpy(float) for k in ("open", "high", "low", "close", "volume"))
    vavg = d["volume"].rolling(20).mean().to_numpy(float)
    times = pd.to_datetime(d["time"]).dt.strftime("%Y-%m-%d").tolist()
    body, rng = np.abs(c - o), h - l
    upper, lower = h - np.maximum(o, c), np.minimum(o, c) - l
    bull, bear = c > o, c < o
    sig = lambda k: rng[k] > 0 and body[k] >= 0.3 * rng[k]  # nến có thân đáng kể

    out = []

    def add(key, i, clean):
        n = N_CANDLES.get(key, 1)
        s = i - n + 1
        name, short, typ, need, expl = META[key]
        ch = _trend(c, s)
        label = _trend_label(ch)
        if need == "any" and label == "flat":
            return
        if need in ("up", "down") and label != need:
            return
        strong = ch is not None and abs(ch) >= 0.06
        ratio = float(v[i] / vavg[i]) if vavg[i] and not np.isnan(vavg[i]) else None
        score = int(n >= 2) + int(strong) + int(bool(clean)) + int(ratio is not None and ratio >= 1.2)
        conf = "cao" if score >= 3 else "trung bình" if score == 2 else "thấp"
        if ch is None:
            ctx = "Chưa đủ dữ liệu để xác định xu hướng trước đó."
        else:
            tname = {"up": "tăng", "down": "giảm", "flat": "đi ngang"}[label]
            ctx = (f"Xuất hiện sau xu hướng {tname} ({ch * 100:+.1f}% trong 5 phiên trước)."
                   if label != "flat" else f"Không có xu hướng rõ trước đó ({ch * 100:+.1f}% trong 5 phiên trước).")
        if ratio is not None:
            ctx += f" Volume phiên này = {ratio:.1f}x trung bình 20 phiên."
        out.append({"index": int(i), "time": times[i], "key": key, "name_vi": name, "short": short,
                    "type": typ, "confidence": conf, "score": score, "explanation": expl,
                    "context": ctx, "price": round(float(c[i]), 2), "n_candles": n})

    for i in range(len(d)):
        if rng[i] <= 0:
            continue
        p = i - 1
        # ---- 1 nến ----
        if body[i] <= 0.1 * rng[i]:
            add("doji", i, body[i] <= 0.05 * rng[i])
        elif body[i] > 0:
            if lower[i] >= 2 * body[i] and upper[i] <= 0.3 * body[i]:
                clean = lower[i] >= 3 * body[i] and upper[i] <= 0.1 * rng[i]
                add("hammer", i, clean)
            if upper[i] >= 2 * body[i] and lower[i] <= 0.3 * body[i]:
                clean = upper[i] >= 3 * body[i] and lower[i] <= 0.1 * rng[i]
                add("inverted_hammer", i, clean)
                add("shooting_star", i, clean)
        # ---- 2 nến ----
        if p >= 0 and rng[p] > 0:
            if bear[p] and bull[i] and sig(p):
                if o[i] <= c[p] and c[i] >= o[p] and body[i] > body[p]:
                    add("bullish_engulfing", i, body[i] >= 1.5 * body[p])
                if o[i] >= c[p] and c[i] <= o[p] and 0 < body[i] < body[p]:
                    add("bullish_harami", i, body[i] <= 0.5 * body[p])
                if o[i] <= c[p] and (o[p] + c[p]) / 2 < c[i] < o[p]:
                    add("piercing_line", i, c[i] >= c[p] + 0.6 * body[p])
            if bull[p] and bear[i] and sig(p):
                if o[i] >= c[p] and c[i] <= o[p] and body[i] > body[p]:
                    add("bearish_engulfing", i, body[i] >= 1.5 * body[p])
                if o[i] <= c[p] and c[i] >= o[p] and 0 < body[i] < body[p]:
                    add("bearish_harami", i, body[i] <= 0.5 * body[p])
                if o[i] >= c[p] and o[p] < c[i] < (o[p] + c[p]) / 2:
                    add("dark_cloud_cover", i, c[i] <= c[p] - 0.6 * body[p])
        # ---- 3 nến ----
        if i >= 2:
            a, b = i - 2, i - 1
            if rng[a] > 0 and rng[b] > 0:
                if bear[a] and sig(a) and body[b] <= 0.5 * body[a] and max(o[b], c[b]) <= c[a] + 0.25 * body[a] \
                        and bull[i] and c[i] > (o[a] + c[a]) / 2:
                    add("morning_star", i, body[b] <= 0.3 * body[a] and c[i] >= c[a] + 0.6 * body[a])
                if bull[a] and sig(a) and body[b] <= 0.5 * body[a] and min(o[b], c[b]) >= c[a] - 0.25 * body[a] \
                        and bear[i] and c[i] < (o[a] + c[a]) / 2:
                    add("evening_star", i, body[b] <= 0.3 * body[a] and c[i] <= c[a] - 0.6 * body[a])
                ks = (a, b, i)
                if all(rng[k] > 0 and bull[k] and body[k] >= 0.5 * rng[k] and upper[k] <= 0.3 * body[k] for k in ks) \
                        and c[a] < c[b] < c[i] and o[a] <= o[b] <= c[a] and o[b] <= o[i] <= c[b]:
                    add("three_white_soldiers", i, all(body[k] >= 0.6 * rng[k] for k in ks))
                if all(rng[k] > 0 and bear[k] and body[k] >= 0.5 * rng[k] and lower[k] <= 0.3 * body[k] for k in ks) \
                        and c[a] > c[b] > c[i] and c[a] <= o[b] <= o[a] and c[b] <= o[i] <= o[b]:
                    add("three_black_crows", i, all(body[k] >= 0.6 * rng[k] for k in ks))
    return out

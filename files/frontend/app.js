"use strict";
const QUICK = ["VCB", "FPT", "HPG", "VNM", "VIC", "MWG", "TCB", "SSI"];
const $ = (s) => document.querySelector(s);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (x, d = 2) => (x == null ? "–" : Number(x).toLocaleString("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d }));
const darkMq = window.matchMedia("(prefers-color-scheme: dark)");

let charts = {}, S = {}, data = null, syncing = false; selected = null;
const HL = "#f5b301";

const LINES = [
  { key: "sma20", label: "SMA20", color: "#f0a30a", on: true },
  { key: "sma50", label: "SMA50", color: "#2f80ed", on: true },
  { key: "sma200", label: "SMA200", color: "#9b51e0", on: true },
  { key: "ema12", label: "EMA12", color: "#00b8a9", on: false },
  { key: "ema26", label: "EMA26", color: "#e0559b", on: false },
  { key: "bb", label: "Bollinger", color: "#8a96a3", on: false },
];

function themeOpts() {
  const d = darkMq.matches;
  return {
    layout: { background: { type: "solid", color: "transparent" }, textColor: d ? "#8b97a4" : "#66727f" },
    grid: { vertLines: { color: d ? "#232a33" : "#eef0f3" }, horzLines: { color: d ? "#232a33" : "#eef0f3" } },
    rightPriceScale: { borderColor: d ? "#2a323c" : "#e1e5ea", minimumWidth: 70 },
    timeScale: { borderColor: d ? "#2a323c" : "#e1e5ea" },
  };
}
const up = () => (darkMq.matches ? "#2fbf71" : "#0f9d58");
const down = () => (darkMq.matches ? "#f0605a" : "#d93025");

function initCharts() {
  const mk = (id, extra = {}) => LightweightCharts.createChart($(id), { autoSize: true, ...themeOpts(), ...extra });
  charts.main = mk("#chartMain", { timeScale: { visible: false } });
  charts.rsi = mk("#chartRsi", { timeScale: { visible: false } });
  charts.macd = mk("#chartMacd");
  Object.values(charts).forEach((ch) =>
    ch.timeScale().subscribeVisibleLogicalRangeChange((r) => {
      if (syncing || !r) return;
      syncing = true;
      Object.values(charts).forEach((o) => o !== ch && o.timeScale().setVisibleLogicalRange(r));
      syncing = false;
    })
  );
  charts.main.priceScale("right").applyOptions({ scaleMargins: { top: 0.05, bottom: 0.25 } });

  S.band = charts.main.addHistogramSeries({ priceScaleId: "band", lastValueVisible: false, priceLineVisible: false,
    autoscaleInfoProvider: () => ({ priceRange: { minValue: 0, maxValue: 1 } }) });
    charts.main.priceScale("band").applyOptions({ scaleMargins: { top: 0, bottom: 0 } });
  S.candle = charts.main.addCandlestickSeries({ borderVisible: false });
  S.vol = charts.main.addHistogramSeries({ priceScaleId: "vol", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
  charts.main.priceScale("vol").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
  const ln = (chart, color, w = 1) => chart.addLineSeries({ color, lineWidth: w, lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false });
  S.sma20 = ln(charts.main, LINES[0].color); S.sma50 = ln(charts.main, LINES[1].color); S.sma200 = ln(charts.main, LINES[2].color);
  S.ema12 = ln(charts.main, LINES[3].color); S.ema26 = ln(charts.main, LINES[4].color);
  S.bb_upper = ln(charts.main, LINES[5].color); S.bb_mid = ln(charts.main, LINES[5].color); S.bb_lower = ln(charts.main, LINES[5].color);
  S.rsi = ln(charts.rsi, "#8e6bdb", 2);
  S.rsi.createPriceLine({ price: 70, color: "#d93025", lineStyle: 2, lineWidth: 1, axisLabelVisible: true, title: "" });
  S.rsi.createPriceLine({ price: 30, color: "#0f9d58", lineStyle: 2, lineWidth: 1, axisLabelVisible: true, title: "" });
  S.hist = charts.macd.addHistogramSeries({ lastValueVisible: false, priceLineVisible: false });
  S.macd = ln(charts.macd, "#2f80ed", 2); S.sig = ln(charts.macd, "#f0a30a", 2);
  darkMq.addEventListener("change", () => { Object.values(charts).forEach((c) => c.applyOptions(themeOpts())); if (data) paintCharts(); });
}

function buildToggles() {
  const box = $("#toggles");
  box.innerHTML = "";
  LINES.forEach((l) => {
    const b = document.createElement("button");
    b.type = "button"; b.setAttribute("aria-pressed", l.on);
    b.innerHTML = `<i style="background:${l.color}"></i>${l.label}`;
    b.onclick = () => { l.on = !l.on; b.setAttribute("aria-pressed", l.on); applyToggles(); };
    box.appendChild(b);
  });
}
function applyToggles() {
  LINES.forEach((l) => {
    const keys = l.key === "bb" ? ["bb_upper", "bb_mid", "bb_lower"] : [l.key];
    keys.forEach((k) => S[k].applyOptions({ visible: l.on }));
  });
}

// Điểm không có giá trị -> {time} để cả 3 chart cùng số điểm
const series = (key) => data.candles.map((c) => (c[key] == null ? { time: c.time } : { time: c.time, value: c[key] }));

function paintCharts() {
  const C = data.candles;
  S.candle.applyOptions({ upColor: up(), downColor: down(), wickUpColor: up(), wickDownColor: down() });
  paintHighlight();
  S.candle.setData(C.map((c) => ({ time: c.time, open: c.open, high: c.high, low: c.low, close: c.close })));
  S.vol.setData(C.map((c) => ({ time: c.time, value: c.volume, color: (c.close >= c.open ? up() : down()) + "88" })));
  ["sma20", "sma50", "sma200", "ema12", "ema26", "bb_upper", "bb_mid", "bb_lower"].forEach((k) => S[k].setData(series(k)));
  S.rsi.setData(series("rsi14"));
  S.hist.setData(C.map((c) => (c.macd_hist == null ? { time: c.time } : { time: c.time, value: c.macd_hist, color: c.macd_hist >= 0 ? up() : down() })));
  S.macd.setData(series("macd")); S.sig.setData(series("macd_signal"));
  applyToggles(); paintMarkers();
}

const visiblePatterns = () => data.patterns.filter((p) => $("#showLow").checked || p.confidence !== "thấp");

// Tô sáng các nền của mô hình đang chọn: viền + bấc màu vàng, thêm dải nến mở ở phía sau 
function paintHighlight() {
  const C = data.candles, hi = selected ? selected.index : -1, lo = selected ? hi - (selected.n_candles || 1) + 1 : -1;
  S.candle.setData(C.map((c, i) => {
    const o = { time: c.time, open: c.open, high: c.high, low: c.low, close: c.close };
    if (i >= lo && i <= hi) { o.borderColor = HL; o.wickColor = HL; }
    return o;
  }));
  S.band.setData(selected ? C.slice(lo, hi + 1).map((c) => ({ time: c.time, value: 1, color: "rgba(245,179,1,0.20)" })) : []);
}

function renderDetail(p) {
  const C = data.candles, n = p.n_candles || 1, s = p.index - n + 1, base = C[p.index].close;
  const rows = C.slice(s, p.index + 1).map((c, k) => {
    const upc = c.close >= c.open;
    return `<tr><td>Nến ${k + 1}</td><td>${esc(c.time)}</td><td>${fmt(c.open)}</td><td>${fmt(c.high)}</td><td>${fmt(c.low)}</td><td>${fmt(c.close)}</td><td class="${upc ? "up" : "down"}">${upc ? "Tăng" : "Giảm"}</td></tr>`;
  }).join("");
  const after = [1, 3, 5].map((k) => {
    const c = C[p.index + k];
    if (!c) return `<span class="muted">+${k} phiên: chưa có</span>`;
    const ch = (c.close / base - 1) * 100;
    return `<span class="${ch >= 0 ? "up" : "down"}">+${k} phiên: ${ch >= 0 ? "+" : ""}${fmt(ch)}%</span>`;
  }).join("");
  const c5 = C[p.index + 5];
  let verdict = "";
  if (c5 && p.type !== "neutral") {
    const ok = (p.type === "bullish") === (c5.close > base);
    verdict = `<p>${ok ? "Sau 5 phiên, giá diễn biến đúng như kỳ vọng của mô hình." : "Sau 5 phiên, giá diễn biến ngược với kỳ vọng của mô hình."}</p>`;
  }
  const box = $("#patDetail");
  box.innerHTML = `<div class="head"><h3>${esc(p.name_vi)}${p.confidence === "cao" ? " ★" : ""} · ${esc(p.time)}</h3>
    <button type="button" id="patClear">Bỏ chọn</button></div>
    <table><thead><tr><th></th><th>Ngày</th><th>Mở</th><th>Cao</th><th>Thấp</th><th>Đóng</th><th></th></tr></thead><tbody>${rows}</tbody></table>
    <p>${esc(p.explanation)}</p><p class="muted">${esc(p.context)}</p>
    <div class="after"><span class="muted">Diễn biến giá đóng cửa sau mô hình:</span>${after}</div>${verdict}
    <p class="muted small">Chỉ là một trường hợp trong quá khứ, không đảm bảo mô hình sẽ lặp lại. Giá: nghìn đồng.</p>`;
  box.hidden = false;
  $("#patClear").onclick = clearSelection;
}

function selectPattern(p) {
  selected = p;
  paintHighlight(); renderDetail(p); renderPatterns();
  const n = data.candles.length, k = p.n_candles || 1;
  charts.main.timeScale().setVisibleLogicalRange({ from: Math.max(0, p.index - k - 14), to: Math.min(n + 3, p.index + 16) });
  document.querySelector(".chart-card").scrollIntoView({ behavior: "smooth", block: "start" });
}

function clearSelection() {
  selected = null; $("#patDetail").hidden = true;
  if (data) { paintHighlight(); renderPatterns(); }
}

const visiblePatterns = () => data.patterns.filter((p) => $("#showLow").checked || p.confidence !== "thấp");

function paintMarkers() {
  const m = visiblePatterns().map((p) => {
    const star = p.confidence === "cao" ? "★" : "";
    if (p.type === "bullish") return { time: p.time, position: "belowBar", shape: "arrowUp", color: up(), text: star };
    if (p.type === "bearish") return { time: p.time, position: "aboveBar", shape: "arrowDown", color: down(), text: star };
    return { time: p.time, position: "aboveBar", shape: "circle", color: "#e3b341", text: star };
  });
  m.sort((a, b) => (a.time < b.time ? -1 : a.time > b.time ? 1 : 0));
  S.candle.setMarkers(m);
  renderPatterns();
}

function renderPatterns() {
  const list = visiblePatterns().slice().reverse();
  $("#patCount").textContent = `(${list.length})`;
  const ul = $("#patterns");
  ul.innerHTML = list.length ? "" : `<li class="muted">Chưa phát hiện mô hình nào trong giai đoạn này.</li>`;
  list.forEach((p) => {
    const li = document.createElement("li");
    li.tabIndex = 0;
    if (selected && selected.index === p.index && selected.key === p.key) li.classList.add("active");
    const cls = p.type === "bullish" ? "up" : p.type === "bearish" ? "down" : "flat";
    li.innerHTML = `<div class="row"><span class="name ${cls}">${esc(p.name_vi)}${p.confidence === "cao" ? " ★" : ""}</span>
      <span class="date">${esc(p.time)} · giá ${fmt(p.price)}</span><span class="conf ${p.confidence === "cao" ? "cao" : ""}">tin cậy ${esc(p.confidence)}</span></div>
      <p>${esc(p.explanation)}</p><p>${esc(p.context)}</p>`;
    const go = () => selectPattern(p);
    li.onclick = go; li.onkeydown = (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), go());
    ul.appendChild(li);
  });
}

function render() {
  const C = data.candles, last = C[C.length - 1], prev = C[C.length - 2] || last;
  const chg = last.close - prev.close, pct = prev.close ? (chg / prev.close) * 100 : 0;
  const cls = chg > 0 ? "up" : chg < 0 ? "down" : "flat";
  $("#sym").textContent = data.symbol;
  $("#price").textContent = fmt(data.last_close);
  $("#price").className = "price " + cls;
  $("#chg").className = "chg " + cls;
  $("#chg").textContent = `${chg >= 0 ? "+" : ""}${fmt(chg)} (${pct >= 0 ? "+" : ""}${fmt(pct)}%)`;
  $("#meta").textContent = `Phiên ${data.last_date} · ${data.count} phiên dữ liệu`;

  const r = data.recommendation;
  $("#recAction").textContent = r.action; $("#recAction").className = "badge " + r.action;
  $("#recStrength").textContent = `Mức độ: ${r.strength} · điểm ${r.score > 0 ? "+" : ""}${r.score}`;
  $("#gaugeDot").style.left = Math.min(100, Math.max(0, ((r.score + 6) / 12) * 100)) + "%";
  $("#recSummary").textContent = r.summary;
  $("#recDisclaimer").textContent = "⚠ " + r.disclaimer;
  $("#recReasons").innerHTML = r.reasons.map((x) => `<li><span class="tag ${esc(x.effect)}">${esc(x.effect)}</span><span><b>${esc(x.source)}:</b> ${esc(x.text)}</span></li>`).join("");

  const a = data.analysis;
  const items = [["RSI (14)", a.rsi.text], ...a.sma.map((s) => [`SMA${s.period}`, s.text]), ["EMA 12/26", a.ema.text],
    ["MACD", a.macd.text], ["Bollinger", a.bollinger.text], ["Volume", a.volume.text]];
  $("#indicators").innerHTML = items.map(([n, t]) => `<li><b>${esc(n)}</b>${esc(t)}</li>`).join("");

  $("#content").hidden = false;
  paintCharts();
  const n = C.length;
  charts.main.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - 120), to: n + 3 });
}

async function load(symbol) {
  symbol = symbol.trim().toUpperCase();
  if (!symbol) return;
  $("#symbol").value = symbol;
  $("#error").hidden = true; $("#loading").hidden = false;
  selected = null; $("#patDetail").hidden = true;
  try {
    const res = await fetch(`/api/stock/${encodeURIComponent(symbol)}`);
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || `Lỗi máy chủ (HTTP ${res.status}).`);
    data = body; render();
  } catch (e) {
    $("#error").textContent = e instanceof TypeError ? "Không kết nối được tới máy chủ. Hãy kiểm tra server đang chạy (uvicorn) rồi thử lại." : e.message;
    $("#error").hidden = false;
  } finally { $("#loading").hidden = true; }
}

document.addEventListener("DOMContentLoaded", () => {
  if (typeof LightweightCharts === "undefined") {
    $("#error").textContent = "Không tải được thư viện biểu đồ (cần Internet để tải lightweight-charts từ CDN).";
    $("#error").hidden = false; return;
  }
  initCharts(); buildToggles();
  $("#quick").innerHTML = QUICK.map((s) => `<button type="button" data-s="${s}">${s}</button>`).join("");
  $("#quick").onclick = (e) => e.target.dataset.s && load(e.target.dataset.s);
  $("#search").onsubmit = (e) => { e.preventDefault(); load($("#symbol").value); };
  $("#showLow").onchange = () => data && paintMarkers();
  load("VCB");
});

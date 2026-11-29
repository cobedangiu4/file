"use strict";
const QUICK = ["VCB", "FPT", "HPG", "VNM", "VIC", "MWG", "TCB", "SSI"];
const $ = (s) => document.querySelector(s);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (x, d = 2) => (x == null ? "–" : Number(x).toLocaleString("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d }));
const darkMq = window.matchMedia("(prefers-color-scheme: dark)");

let charts = {}, S = {}, data = null, syncing = false, selected = null;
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
  S.candle = charts.main.addCandlestickSeries({ borderVisible: true });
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
  const dash = (color, w) => charts.main.addLineSeries({ color, lineWidth: w, lineStyle: LightweightCharts.LineStyle.Dashed, lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false });
  S.projMed = dash("#2f80ed", 2); S.projLo = dash("#8e6bdb", 1); S.projHi = dash("#8e6bdb", 1);
  darkMq.addEventListener("change", () => { Object.values(charts).forEach((c) => c.applyOptions(themeOpts())); if (simChart) simChart.applyOptions(themeOpts()); if (data) paintCharts(); });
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
  S.candle.applyOptions({ upColor: up(), downColor: down(), wickUpColor: up(), wickDownColor: down(), borderUpColor: up(), borderDownColor: down() });
  paintHighlight();
  S.vol.setData(C.map((c) => ({ time: c.time, value: c.volume, color: (c.close >= c.open ? up() : down()) + "88" })));
  ["sma20", "sma50", "sma200", "ema12", "ema26", "bb_upper", "bb_mid", "bb_lower"].forEach((k) => S[k].setData(series(k)));
  S.rsi.setData(series("rsi14"));
  S.hist.setData(C.map((c) => (c.macd_hist == null ? { time: c.time } : { time: c.time, value: c.macd_hist, color: c.macd_hist >= 0 ? up() : down() })));
  S.macd.setData(series("macd")); S.sig.setData(series("macd_signal"));
  applyToggles(); paintMarkers();
}

// Tô sáng các nến của mô hình đang chọn: viền + bấc màu vàng, thêm dải nền mờ phía sau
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
  bt.single = null; $("#btOut").hidden = true; $("#btError").hidden = true; $("#showProj").checked = false; applyProjection();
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

// ===================== Backtest & tình huống tương tự =====================
const bt = { single: null, multi: null };
let btScope = "single", simChart = null, simSeries = [];
const BASE_D = 20000;  // gốc thời gian giả cho biểu đồ quỹ đạo (trục x = số phiên sau ngày giống)
const sgn = (x) => (x == null ? "flat" : x > 0 ? "up" : x < 0 ? "down" : "flat");
const pc = (x, d = 2) => (x == null ? "–" : `${x > 0 ? "+" : ""}${fmt(x, d)}%`);
const pcell = (x, d = 2, cls = "") => `<td class="${sgn(x)} ${cls}">${pc(x, d)}</td>`;

async function runBt(kind) {
  if (!data) return;
  const loading = $("#btLoading"), err = $("#btError");
  err.hidden = true; loading.hidden = false;
  loading.textContent = kind === "multi" ? "Đang gộp backtest nhiều mã, có thể mất vài chục giây…" : "Đang chạy backtest (tải ~7 năm dữ liệu)…";
  $("#btRun").disabled = $("#btMulti").disabled = true;
  try {
    const url = kind === "multi" ? `/api/backtest-multi?symbols=${QUICK.join(",")}` : `/api/backtest/${encodeURIComponent(data.symbol)}`;
    const res = await fetch(url);
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || `Lỗi máy chủ (HTTP ${res.status}).`);
    bt[kind] = body; btScope = kind; renderBt();
  } catch (e) {
    err.textContent = e instanceof TypeError ? "Không kết nối được tới máy chủ. Hãy kiểm tra server rồi thử lại." : e.message;
    err.hidden = false;
  } finally { loading.hidden = true; $("#btRun").disabled = $("#btMulti").disabled = false; }
}

function renderBt() {
  const scope = btScope === "multi" && bt.multi ? "multi" : bt.single ? "single" : "multi";
  const src = bt[scope];
  if (!src) return;
  $("#btOut").hidden = false;
  $("#btScopeBox").hidden = !(bt.single && bt.multi);
  $("#btScope").value = scope;
  const h = $("#btH").value, B = src.backtest;

  $("#btMeta").textContent = scope === "single"
    ? `Mã ${src.symbol} · ${B.eval_sessions} phiên đánh giá (${B.period.from} → ${B.period.to}) · phí mua ${fmt(src.costs.buy)}%, bán ${fmt(src.costs.sell)}% (gồm thuế)`
    : `Gộp ${B.n_symbols} mã (${src.symbols_ok.join(", ")}) · ${B.eval_sessions} phiên-mã đánh giá` +
      (Object.keys(src.errors).length ? ` · lỗi: ${Object.keys(src.errors).join(", ")}` : "");

  const sigCells = (s, side) => {
    if (!s || !s.n) return `<td class="sep">0</td><td>–</td><td>–</td><td>–</td>`;
    return `<td class="sep">${s.n} (${s.episodes})</td>${pcell(s.avg)}<td>${fmt(s.win, 0)}%</td>${pcell(s.edge)}`;
  };
  let html = `<thead><tr><th rowspan="2">Ngưỡng ±</th>
    <th colspan="4" class="grp sep">Điểm ≥ ngưỡng (Mua)</th><th colspan="4" class="grp sep">Điểm ≤ −ngưỡng (Bán)</th>
    <th colspan="6" class="grp sep">Chiến lược: mua khi Mua, bán khi Bán</th></tr>
    <tr><th class="sep">Tín hiệu (cụm)</th><th>TB sau ${h} phiên</th><th>Tỷ lệ tăng</th><th>Lợi thế</th>
    <th class="sep">Tín hiệu (cụm)</th><th>TB sau ${h} phiên</th><th>Tỷ lệ giảm</th><th>Lợi thế</th>
    <th class="sep">Số lệnh</th><th>Thắng</th><th>Lợi nhuận</th><th>Mua &amp; giữ</th><th>Sụt giảm tối đa</th><th>Nửa đầu → nửa sau</th></tr></thead><tbody>`;
  B.thresholds.forEach((r) => {
    const m = r.signals.mua[h], b = r.signals.ban[h], f = r.strategy.full, a1 = r.strategy.first, a2 = r.strategy.second;
    const small = (m.n || 0) < 30 || (b.n || 0) < 30;
    html += `<tr class="${small ? "small-n" : ""}" ${small ? 'title="Mẫu nhỏ (<30 tín hiệu), kém tin cậy"' : ""}><td>${fmt(r.threshold, 1)}</td>
      ${sigCells(m, "mua")}${sigCells(b, "ban")}
      <td class="sep">${f.trades}</td><td>${f.win == null ? "–" : fmt(f.win, 0) + "%"}</td>${pcell(f.total, 1)}<td class="flat">${pc(f.bh, 1)}</td>${pcell(f.mdd, 1)}
      <td>${pc(a1.total, 1)} → ${pc(a2.total, 1)}</td></tr>`;
  });
  $("#btTable").innerHTML = html + "</tbody>";
  const ref = B.thresholds[0].signals.mua[h];
  $("#btBase").textContent = ref && ref.n ? `Mốc so sánh (mọi phiên): trung bình sau ${h} phiên = ${pc(ref.base_avg)}, tỷ lệ phiên giá tăng = ${fmt(ref.base_win, 0)}%.` : "";

  $("#btSingleOnly").hidden = !bt.single;
  if (bt.single) { renderThr(); renderSim(bt.single.similar); }
}

function renderThr() {
  const sel = $("#btThr"), keep = sel.value || "2";
  sel.innerHTML = bt.single.backtest.thresholds.map((r) => `<option value="${r.threshold}">±${fmt(r.threshold, 1)}</option>`).join("");
  sel.value = [...sel.options].some((o) => o.value === keep) ? keep : "2";
  const T = Number(sel.value), s = bt.single.score_now;
  const label = s >= T ? "Mua" : s <= -T ? "Bán" : "Chờ";
  $("#btNow").innerHTML = `→ điểm hiện tại = <b>${s > 0 ? "+" : ""}${s}</b> → <span class="tag ${label}">${label}</span> <span class="muted small">(thẻ kiến nghị phía trên vẫn dùng ngưỡng ±2)</span>`;
}

function renderSim(sim) {
  const rows = [5, 10, 20].map((h) => {
    const s = sim.summary[h];
    if (!s || !s.n) return `<tr><td>Sau ${h} phiên</td><td colspan="5" class="muted">chưa đủ dữ liệu</td></tr>`;
    return `<tr><td>Sau ${h} phiên</td>${pcell(s.median)}${pcell(s.avg)}<td>${pc(s.p25)} → ${pc(s.p75)}</td><td>${fmt(s.up, 0)}%</td><td>${s.n}</td></tr>`;
  }).join("");
  $("#simSummary").innerHTML = `<table class="bt-table"><thead><tr><th></th><th>Trung vị</th><th>Trung bình</th><th>Khoảng 25–75%</th><th>Tỷ lệ tăng</th><th>Số mẫu</th></tr></thead><tbody>${rows}</tbody></table>
    <p class="muted small">${sim.k} thời điểm giống nhất (cách nhau ≥ ${sim.spacing} phiên) trong ${sim.n_candidates} phiên lịch sử. Mẫu rất nhỏ nên chỉ mang tính tham khảo.</p>`;
  drawSimChart(sim);
  const ul = $("#simList");
  ul.innerHTML = "";
  sim.analogs.forEach((a) => {
    const idx = data.candles.findIndex((c) => c.time === a.time);
    const li = document.createElement("li");
    li.tabIndex = idx >= 0 ? 0 : -1;
    li.innerHTML = `<div class="row"><span class="name">${esc(a.time)}</span><span class="date">giống hơn ${fmt(a.similarity_pct, 0)}% số phiên · điểm lúc đó ${a.score > 0 ? "+" : ""}${a.score}</span>
      <span>${[["5", a.ret5], ["10", a.ret10], ["20", a.ret20]].map(([h, v]) => `<span class="${sgn(v)}">+${h}: ${pc(v)}</span>`).join(" · ")}</span></div>
      <p>${idx >= 0 ? "Bấm để xem ngày này trên biểu đồ giá." : "Ngày này nằm ngoài phạm vi biểu đồ đang hiển thị (700 ngày gần nhất)."}</p>`;
    if (idx >= 0) {
      const go = () => {
        selected = null; $("#patDetail").hidden = true; paintHighlight(); renderPatterns();
        S.band.setData([{ time: a.time, value: 1, color: "rgba(245,179,1,0.25)" }]);
        charts.main.timeScale().setVisibleLogicalRange({ from: Math.max(0, idx - 30), to: Math.min(data.candles.length + 3, idx + 40) });
        document.querySelector(".chart-card").scrollIntoView({ behavior: "smooth", block: "start" });
      };
      li.onclick = go; li.onkeydown = (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), go());
    }
    ul.appendChild(li);
  });
  applyProjection();
}

function drawSimChart(sim) {
  const fmtT = (t) => "+" + (Math.round(t / 86400) - BASE_D);
  if (!simChart) {
    simChart = LightweightCharts.createChart($("#chartSim"), { autoSize: true, ...themeOpts(),
      timeScale: { timeVisible: false, tickMarkFormatter: (t) => fmtT(t), borderColor: themeOpts().timeScale.borderColor },
      localization: { timeFormatter: (t) => fmtT(t) + " phiên" } });
  }
  simSeries.forEach((s) => simChart.removeSeries(s)); simSeries = [];
  const T0 = BASE_D * 86400;
  const mk = (arr, opts) => {
    const s = simChart.addLineSeries({ lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false, ...opts });
    s.setData(arr.map((v, j) => (v == null ? null : { time: T0 + j * 86400, value: v })).filter(Boolean));
    simSeries.push(s); return s;
  };
  const muted = darkMq.matches ? "#5b6673" : "#b4bcc6", P = sim.projection, full = (a) => [0, ...a];
  sim.analogs.forEach((a) => mk(a.path, { color: muted, lineWidth: 1 }));
  mk(full(P.p75), { color: "#8e6bdb", lineWidth: 1, lineStyle: 2 });
  mk(full(P.p25), { color: "#8e6bdb", lineWidth: 1, lineStyle: 2 });
  const med = mk(full(P.median), { color: "#2f80ed", lineWidth: 3 });
  med.createPriceLine({ price: 0, color: muted, lineStyle: 2, lineWidth: 1, axisLabelVisible: false, title: "" });
  simChart.timeScale().fitContent();
}

function nextBusinessDays(dateStr, n) {
  const out = [], d = new Date(dateStr + "T00:00:00Z");
  while (out.length < n) { d.setUTCDate(d.getUTCDate() + 1); const w = d.getUTCDay(); if (w !== 0 && w !== 6) out.push(d.toISOString().slice(0, 10)); }
  return out;
}

function applyProjection() {
  const on = $("#showProj").checked && bt.single && data && bt.single.symbol === data.symbol;
  if (!on) { [S.projMed, S.projLo, S.projHi].forEach((s) => s.setData([])); return; }
  const P = bt.single.similar.projection, days = nextBusinessDays(data.last_date, 20), base = data.last_close;
  const mk = (arr) => [{ time: data.last_date, value: base },
    ...arr.map((v, j) => (v == null ? null : { time: days[j], value: Math.round(base * (1 + v / 100) * 100) / 100 })).filter(Boolean)];
  S.projMed.setData(mk(P.median)); S.projLo.setData(mk(P.p25)); S.projHi.setData(mk(P.p75));
  const n = data.candles.length;
  charts.main.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - 100), to: n + 24 });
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
  $("#btRun").onclick = () => runBt("single");
  $("#btMulti").onclick = () => runBt("multi");
  $("#btH").onchange = renderBt;
  $("#btScope").onchange = (e) => { btScope = e.target.value; renderBt(); };
  $("#btThr").onchange = renderThr;
  $("#showProj").onchange = applyProjection;
  load("VCB");
});

/* Interactive cash balance chart. Draws an SVG from the JSON in #balance-chart-data and
   shows the cash at any point when you hover, tap, or use the arrow keys. No libraries. */
(function () {
  "use strict";
  var box = document.getElementById("balance-chart");
  var dataEl = document.getElementById("balance-chart-data");
  if (!box || !dataEl) { return; }
  var d = JSON.parse(dataEl.textContent);
  var L = d.labels;
  var NS = "http://www.w3.org/2000/svg";
  // Draw at the box's real pixel size so labels stay readable on phones.
  var W = Math.max(box.clientWidth || 1000, 320);
  var narrow = W < 600;
  var H = Math.round(Math.max(280, Math.min(430, W * 0.43)));
  var M = { l: narrow ? 52 : 80, r: narrow ? 10 : 18, t: 14, b: 36 };
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function time(iso) { var p = iso.split("-"); return Date.UTC(+p[0], +p[1] - 1, +p[2]); }
  function money(v) {
    var s = "$" + Math.abs(Math.round(v)).toLocaleString("en-US");
    return v < 0 ? "-" + s : s;
  }
  function tick(v) {          // axis labels: "$80K" on phones so they fit
    if (!narrow || Math.abs(v) < 1000) { return money(v); }
    var k = Math.abs(v) / 1000, s = "$" + (k % 1 ? k.toFixed(1) : k) + "K";
    return v < 0 ? "-" + s : s;
  }
  function day(iso) {
    var t = new Date(time(iso));
    return MONTHS[t.getUTCMonth()] + " " + t.getUTCDate() + ", " + t.getUTCFullYear();
  }
  function make(name, attrs, parent) {
    var e = document.createElementNS(NS, name);
    for (var k in attrs) { e.setAttribute(k, attrs[k]); }
    (parent || svg).appendChild(e);
    return e;
  }

  // ---- series ----
  var today = { date: d.as_of, value: d.start_balance };
  var forecast = [today].concat(d.forecast);
  var scenario = d.scenario ? [today].concat(d.scenario) : null;

  // ---- scales ----
  var values = [];
  d.past.forEach(function (p) { values.push(p.value); });
  d.forecast.forEach(function (p) { values.push(p.value, p.low, p.high); });
  if (scenario) { scenario.forEach(function (p) { values.push(p.value); }); }
  if (d.threshold) { values.push(d.threshold); }
  var lo = Math.min.apply(null, values), hi = Math.max.apply(null, values);
  var rough = (hi - lo || 1) / 5;
  var mag = Math.pow(10, Math.floor(Math.log(rough) / Math.LN10));
  var step = [1, 2, 2.5, 5, 10].map(function (m) { return m * mag; })
    .filter(function (s) { return s >= rough; })[0];
  var y0 = Math.floor(lo / step) * step, y1 = Math.ceil(hi / step) * step;
  var t0 = time(d.past[0].date), t1 = time(d.forecast[d.forecast.length - 1].date);
  function X(iso) { return M.l + (time(iso) - t0) / (t1 - t0) * (W - M.l - M.r); }
  function Y(v) { return H - M.b - (v - y0) / (y1 - y0) * (H - M.t - M.b); }
  function path(points) {
    return points.map(function (p, i) {
      return (i ? "L" : "M") + X(p.date).toFixed(1) + " " + Y(p.value).toFixed(1);
    }).join(" ");
  }

  // ---- drawing ----
  var svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 " + W + " " + H);
  svg.setAttribute("aria-hidden", "true");
  box.appendChild(svg);

  for (var v = y0; v <= y1 + step / 2; v += step) {
    make("line", { x1: M.l, x2: W - M.r, y1: Y(v), y2: Y(v), "class": v === 0 ? "c-zero" : "c-grid" });
    make("text", { x: M.l - 10, y: Y(v) + 5, "text-anchor": "end", "class": "c-tick" })
      .textContent = tick(v);
  }
  var m = new Date(t0);
  m = new Date(Date.UTC(m.getUTCFullYear(), m.getUTCMonth() + 1, 1));
  var first = true;
  while (m.getTime() <= t1) {
    var x = M.l + (m.getTime() - t0) / (t1 - t0) * (W - M.l - M.r);
    make("line", { x1: x, x2: x, y1: M.t, y2: H - M.b, "class": "c-grid" });
    var label = MONTHS[m.getUTCMonth()];
    if ((first && !narrow) || m.getUTCMonth() === 0) { label += " " + m.getUTCFullYear(); }
    make("text", { x: x, y: H - M.b + 22, "text-anchor": "middle", "class": "c-tick" })
      .textContent = label;
    first = false;
    m = new Date(Date.UTC(m.getUTCFullYear(), m.getUTCMonth() + 1, 1));
  }

  var band = d.forecast.map(function (p) { return X(p.date).toFixed(1) + "," + Y(p.high).toFixed(1); })
    .concat(d.forecast.slice().reverse().map(function (p) {
      return X(p.date).toFixed(1) + "," + Y(p.low).toFixed(1);
    }));
  make("polygon", { points: band.join(" "), "class": "c-band" });
  if (d.threshold) {
    make("line", { x1: M.l, x2: W - M.r, y1: Y(d.threshold), y2: Y(d.threshold), "class": "c-threshold" });
  }
  make("line", { x1: X(d.as_of), x2: X(d.as_of), y1: M.t, y2: H - M.b, "class": "c-today" });
  make("path", { d: path(d.past), "class": "c-line c-past" });
  make("path", { d: path(forecast), "class": "c-line c-forecast" });
  if (scenario) { make("path", { d: path(scenario), "class": "c-line c-scenario" }); }

  // ---- legend ----
  var legend = document.createElement("ul");
  legend.className = "chart-legend";
  var items = [["past", L.past], ["forecast", L.forecast], ["range", L.range]];
  if (scenario) { items.push(["scenario", L.scenario]); }
  if (d.threshold) { items.push(["threshold", L.threshold + " (" + money(d.threshold) + ")"]); }
  items.forEach(function (it) {
    var li = document.createElement("li");
    var sw = document.createElement("i");
    sw.className = "sw sw-" + it[0];
    li.appendChild(sw);
    li.appendChild(document.createTextNode(it[1]));
    legend.appendChild(li);
  });
  box.parentNode.insertBefore(legend, box.nextSibling);

  // ---- hover / tap / keyboard ----
  var stops = {};
  d.past.forEach(function (p) { stops[p.date] = { date: p.date, past: p.value }; });
  d.forecast.forEach(function (p) { stops[p.date] = { date: p.date, forecast: p }; });
  if (d.scenario) { d.scenario.forEach(function (p) { stops[p.date].scenario = p.value; }); }
  var list = Object.keys(stops).sort().map(function (k) { return stops[k]; });

  var guide = make("line", { y1: M.t, y2: H - M.b, "class": "c-guide", visibility: "hidden" });
  var dots = ["past", "forecast", "scenario"].map(function (name) {
    return make("circle", { r: 6, "class": "c-dot c-dot-" + name, visibility: "hidden" });
  });
  var tip = document.createElement("div");
  tip.className = "chart-tip";
  tip.hidden = true;
  box.appendChild(tip);
  var current = -1;

  function row(label, value, cls) {
    return '<div class="tip-row"><span><i class="sw sw-' + cls + '"></i>' + label +
      "</span><strong>" + value + "</strong></div>";
  }
  function show(i) {
    current = Math.max(0, Math.min(list.length - 1, i));
    var s = list[current], x = X(s.date), html, marks = [null, null, null];
    if (s.date === d.as_of) {
      html = "<p>" + day(s.date) + "</p>" + row(L.today, money(s.past), "forecast");
      marks[1] = s.past;
    } else if (s.past !== undefined) {
      html = "<p>" + day(s.date) + "</p>" + row(L.past, money(s.past), "past");
      marks[0] = s.past;
    } else {
      html = "<p>Week ending " + day(s.date) + "</p>" + row(L.forecast, money(s.forecast.value), "forecast");
      marks[1] = s.forecast.value;
      if (s.scenario !== undefined) {
        html += row(L.scenario, money(s.scenario), "scenario");
        marks[2] = s.scenario;
      }
      html += row(L.range, money(s.forecast.low) + " to " + money(s.forecast.high), "range");
    }
    guide.setAttribute("x1", x); guide.setAttribute("x2", x);
    guide.setAttribute("visibility", "visible");
    dots.forEach(function (dot, k) {
      if (marks[k] === null) { dot.setAttribute("visibility", "hidden"); return; }
      dot.setAttribute("cx", x); dot.setAttribute("cy", Y(marks[k]));
      dot.setAttribute("visibility", "visible");
    });
    tip.innerHTML = html;
    tip.hidden = false;
    var w = box.clientWidth, px = x / W * w;
    var left = px + 14;
    if (left + tip.offsetWidth > w - 4) { left = px - 14 - tip.offsetWidth; }
    tip.style.left = Math.max(4, left) + "px";
    tip.style.top = "8px";
  }
  function hide() {
    current = -1;
    tip.hidden = true;
    guide.setAttribute("visibility", "hidden");
    dots.forEach(function (dot) { dot.setAttribute("visibility", "hidden"); });
  }
  function nearest(clientX) {
    var r = svg.getBoundingClientRect();
    var x = (clientX - r.left) / r.width * W, best = 0, gap = Infinity;
    list.forEach(function (s, i) {
      var g = Math.abs(X(s.date) - x);
      if (g < gap) { gap = g; best = i; }
    });
    return best;
  }
  box.addEventListener("pointermove", function (e) { show(nearest(e.clientX)); });
  box.addEventListener("pointerdown", function (e) { show(nearest(e.clientX)); });
  box.addEventListener("pointerleave", function (e) { if (e.pointerType === "mouse") { hide(); } });
  box.addEventListener("blur", hide);
  box.addEventListener("keydown", function (e) {
    if (e.key === "ArrowRight") { show(current < 0 ? list.length - d.forecast.length - 1 : current + 1); }
    else if (e.key === "ArrowLeft") { show(current < 0 ? list.length - d.forecast.length - 1 : current - 1); }
    else if (e.key === "Escape") { hide(); }
    else { return; }
    e.preventDefault();
  });
})();

(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

  const CAT_KEY = {
    "Good": "good", "Satisfactory": "sat", "Moderate": "mod",
    "Poor": "poor", "Very poor": "vpoor", "Severe": "severe",
  };
  // Upper edge of each category on the AQI scale.
  const BANDS = [
    { to: 50, cat: "good" }, { to: 100, cat: "sat" }, { to: 200, cat: "mod" },
    { to: 300, cat: "poor" }, { to: 400, cat: "vpoor" }, { to: 500, cat: "severe" },
  ];
  const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const state = { city: "delhi", cities: [], data: null, token: 0 };

  // ---------- helpers ----------
  const sleep = (ms) => new Promise((r) => setTimeout(r, reduceMotion ? 0 : ms));

  async function api(path, options) {
    const res = await fetch(path, options);
    if (!res.ok) throw new Error(`Request failed (${res.status})`);
    return res.json();
  }

  // "2026-12-19T19:00" -> UTC milliseconds (used only for relative maths and labels, never timezone-shifted)
  function parseTs(s) {
    const [d, t] = s.split("T");
    const [y, m, day] = d.split("-").map(Number);
    const [h, min] = t.split(":").map(Number);
    return Date.UTC(y, m - 1, day, h, min);
  }
  const fmtHour = (h) => `${h % 12 === 0 ? 12 : h % 12} ${h < 12 ? "am" : "pm"}`;
  function fmtDay(ms, withMonth = true) {
    const d = new Date(ms);
    return `${DAYS[d.getUTCDay()]} ${d.getUTCDate()}${withMonth ? " " + MONTHS[d.getUTCMonth()] : ""}`;
  }
  function fmtDateOnly(s) {
    const [y, m, d] = s.split("-").map(Number);
    return fmtDay(Date.UTC(y, m - 1, d));
  }
  const catKey = (name) => CAT_KEY[name] || "good";
  const bandFor = (aqi) => (BANDS.find((b) => aqi <= b.to) || BANDS[BANDS.length - 1]).cat;
  const num = (v, digits = 0) => (v == null ? "n/a" : Number(v).toFixed(digits));

  // ---------- city tabs ----------
  function renderTabs() {
    const box = $("#cities");
    box.innerHTML = "";
    for (const c of state.cities) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = c.name;
      b.dataset.city = c.key;
      b.setAttribute("aria-pressed", String(c.key === state.city));
      b.addEventListener("click", () => selectCity(c.key));
      box.appendChild(b);
    }
  }

  function selectCity(key) {
    if (key === state.city) return;
    state.city = key;
    history.replaceState(null, "", `?city=${key}`);
    $$("#cities button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.city === key)));
    loadCity();
  }

  // ---------- loading ----------
  async function loadCity() {
    const token = ++state.token;
    const main = $("#main");
    main.setAttribute("aria-busy", "true");
    try {
      const data = await api(`/api/dashboard?city=${state.city}`);
      if (token !== state.token) return; // a newer request replaced this one
      state.data = data;
      renderAll(data);
      hideNotice();
      showSourceNotice(data);
    } catch (err) {
      if (token !== state.token) return;
      showError("Couldn't load the air quality data.", loadCity);
    } finally {
      if (token === state.token) main.setAttribute("aria-busy", "false");
    }
  }

  function renderAll(data) {
    renderHero(data);
    renderChart(data);
    renderDaily(data);
    renderPipeline(data.last_run, false);
    $("#runBtn").textContent = `Run pipeline for ${data.name}`;
  }

  // ---------- notices ----------
  function showSourceNotice(data) {
    if (data.source === "sample") {
      showNotice("Showing sample data. The live air quality service could not be reached, so these numbers are not real readings.");
    }
  }
  function showNotice(text) {
    const n = $("#notice");
    n.className = "notice";
    n.textContent = text;
    n.hidden = false;
  }
  function hideNotice() { $("#notice").hidden = true; }
  function showError(text, retry) {
    const n = $("#notice");
    n.className = "notice error";
    n.textContent = text + " Check your connection, then";
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = "try again";
    b.addEventListener("click", retry);
    n.appendChild(b);
    n.hidden = false;
  }

  // ---------- hero ----------
  function renderHero(data) {
    $("#title").textContent = `Air quality in ${data.name}`;
    const latest = data.latest;
    const hero = $(".reading");
    if (!latest) {
      $("#aqiNum").textContent = "–";
      $("#aqiCat").textContent = "";
      $("#asof").textContent = "No readings yet";
      $("#pollutants").innerHTML = "";
      return;
    }
    const ms = parseTs(latest.ts);
    const h = new Date(ms).getUTCHours();
    $("#asof").textContent = `Latest hour: ${fmtDay(ms)}, ${fmtHour(h)} IST`;
    $("#aqiNum").textContent = latest.aqi;
    $("#aqiCat").textContent = latest.category;
    hero.dataset.cat = catKey(latest.category);
    $("#marker").style.left = `${Math.min(latest.aqi, 500) / 5}%`;

    const rows = [
      ["PM2.5", latest.pm2_5], ["PM10", latest.pm10],
      ["Nitrogen dioxide", latest.nitrogen_dioxide], ["Ozone", latest.ozone],
    ];
    $("#pollutants").innerHTML = rows
      .map(([name, v]) => `<div><dt>${name}</dt><dd>${num(v)}<small>µg/m³</small></dd></div>`)
      .join("");
  }

  // ---------- chart ----------
  const SVG = "http://www.w3.org/2000/svg";
  function svgEl(name, attrs = {}) {
    const el = document.createElementNS(SVG, name);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    return el;
  }
  const BAND_COLORS = {
    good: "#2f9e6e", sat: "#86b33a", mod: "#d9a91f", poor: "#de7a26", vpoor: "#cf3f2e", severe: "#86182e",
  };

  function renderChart(data) {
    const box = $("#chart");
    box.innerHTML = "";
    const pts = data.readings;
    if (!pts.length) return;

    const W = Math.max(box.clientWidth, 280);
    const H = W < 520 ? 240 : 300;
    const m = { t: 10, r: 36, b: 26, l: 0 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;

    const times = pts.map((p) => parseTs(p.ts));
    const t0 = times[0], t1 = times[times.length - 1] || t0 + 1;
    const maxAqi = Math.max(...pts.map((p) => p.aqi));
    const top = [100, 200, 300, 400, 500].find((v) => v >= maxAqi * 1.05) || 500;

    const x = (t) => m.l + ((t - t0) / (t1 - t0 || 1)) * iw;
    const y = (v) => m.t + ih - (v / top) * ih;

    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
      "aria-label": `Hourly AQI for ${data.name} over the last ${pts.length} hours, from ${Math.min(...pts.map((p) => p.aqi))} to ${maxAqi}.` });

    // category bands
    let lower = 0;
    for (const b of BANDS) {
      if (lower >= top) break;
      const upper = Math.min(b.to, top);
      svg.appendChild(svgEl("rect", {
        x: m.l, y: y(upper), width: iw, height: y(lower) - y(upper),
        fill: BAND_COLORS[b.cat], "fill-opacity": 0.16,
      }));
      lower = b.to;
    }

    // y labels at band edges
    for (const v of [0, 50, 100, 200, 300, 400, 500].filter((v) => v <= top)) {
      const t = svgEl("text", { x: W - m.r + 6, y: y(v) + 4 });
      t.textContent = v;
      svg.appendChild(t);
    }

    // day ticks at midnight
    const first = new Date(t0);
    let day = Date.UTC(first.getUTCFullYear(), first.getUTCMonth(), first.getUTCDate());
    for (; day <= t1; day += 86400000) {
      if (day < t0) continue;
      const px = x(day);
      svg.appendChild(svgEl("line", { class: "daytick", x1: px, x2: px, y1: m.t, y2: m.t + ih + 6 }));
      const t = svgEl("text", { x: px + 4, y: H - 6 });
      t.textContent = fmtDay(day, false);
      svg.appendChild(t);
    }

    // line, broken wherever an hour is missing
    let d = "";
    pts.forEach((p, i) => {
      const gap = i > 0 && times[i] - times[i - 1] > 90 * 60000;
      d += `${i === 0 || gap ? "M" : "L"}${x(times[i]).toFixed(1)} ${y(p.aqi).toFixed(1)}`;
    });
    svg.appendChild(svgEl("path", { class: "line", d }));

    // hover
    const vline = svgEl("line", { class: "hover-line", y1: m.t, y2: m.t + ih, visibility: "hidden" });
    const dot = svgEl("circle", { class: "hover-dot", r: 5, visibility: "hidden" });
    svg.append(vline, dot);
    const catcher = svgEl("rect", { x: m.l, y: m.t, width: iw, height: ih, fill: "transparent" });
    svg.appendChild(catcher);
    box.appendChild(svg);

    const tip = document.createElement("div");
    tip.className = "tip";
    box.appendChild(tip);

    function show(evt) {
      const rect = svg.getBoundingClientRect();
      const px = ((evt.clientX - rect.left) / rect.width) * W;
      const target = t0 + ((px - m.l) / iw) * (t1 - t0);
      let best = 0;
      for (let i = 1; i < pts.length; i++) {
        if (Math.abs(times[i] - target) < Math.abs(times[best] - target)) best = i;
      }
      const p = pts[best], cx = x(times[best]), cy = y(p.aqi);
      vline.setAttribute("x1", cx); vline.setAttribute("x2", cx); vline.setAttribute("visibility", "visible");
      dot.setAttribute("cx", cx); dot.setAttribute("cy", cy); dot.setAttribute("visibility", "visible");
      const hr = new Date(times[best]).getUTCHours();
      tip.innerHTML = `<strong>AQI ${p.aqi}, ${p.category}</strong>${fmtDay(times[best])}, ${fmtHour(hr)}<br>PM2.5 ${num(p.pm2_5)}, PM10 ${num(p.pm10)} µg/m³`;
      tip.classList.add("on");
      const tw = tip.offsetWidth;
      const left = Math.min(Math.max(cx - tw / 2, 0), W - tw);
      tip.style.transform = `translate(${left}px, ${Math.max(cy - tip.offsetHeight - 14, 0)}px)`;
    }
    function hide() {
      vline.setAttribute("visibility", "hidden");
      dot.setAttribute("visibility", "hidden");
      tip.classList.remove("on");
    }
    catcher.addEventListener("pointermove", show);
    catcher.addEventListener("pointerdown", show);
    catcher.addEventListener("pointerleave", hide);
  }

  // ---------- daily table ----------
  function renderDaily(data) {
    $("#daily tbody").innerHTML = data.daily
      .map((r) => {
        const cat = bandFor(r.avg_aqi);
        const name = { good: "Good", sat: "Satisfactory", mod: "Moderate", poor: "Poor", vpoor: "Very poor", severe: "Severe" }[cat];
        return `<tr>
          <td>${fmtDateOnly(r.date)}</td>
          <td><span class="aqi-cell" data-cat="${cat}"><i class="dot"></i><b>${r.avg_aqi}</b><span>${name}</span></span></td>
          <td class="num">${r.worst_hour ?? "n/a"}</td>
          <td class="num">${num(r.max_pm25, 1)}</td>
          <td class="num">${num(r.avg_pm25, 1)}</td>
          <td class="num">${num(r.avg_pm10, 1)}</td>
          <td class="num">${r.hours}</td>
        </tr>`;
      })
      .join("");
  }

  // ---------- pipeline ----------
  const STAGES = ["extract", "transform", "quality", "load"];

  function stageEl(name) { return $(`.stage[data-stage="${name}"]`); }

  function stageContent(name, r) {
    switch (name) {
      case "extract":
        return { count: r.extract.rows, detail: r.source === "live" ? "From the Open-Meteo API" : "From built-in sample data" };
      case "transform": {
        const t = r.transform;
        const parts = [];
        if (t.missing_dropped) parts.push(`${t.missing_dropped} missing`);
        if (t.invalid_dropped) parts.push(`${t.invalid_dropped} invalid`);
        if (t.duplicates_dropped) parts.push(`${t.duplicates_dropped} duplicate`);
        if (t.future_dropped) parts.push(`${t.future_dropped} not yet happened`);
        const removed = parts.length ? `Removed ${r.extract.rows - t.clean_rows}: ${parts.join(", ")}` : "Nothing needed removing";
        return { count: t.clean_rows, detail: removed };
      }
      case "quality": {
        const q = r.quality;
        return { count: `${q.passed}/${q.total}`, detail: q.passed === q.total ? "All checks passed" : `${q.total - q.passed} ${q.total - q.passed === 1 ? "needs" : "need"} attention` };
      }
      case "load":
        return { count: r.load.loaded, detail: `${r.load.inserted} new, ${r.load.updated} updated` };
    }
  }

  function fillStage(name, r) {
    const el = stageEl(name);
    const c = stageContent(name, r);
    $(".count", el).textContent = c.count;
    $(".detail", el).textContent = c.detail;
    el.classList.remove("running");
    el.classList.add("done");
  }

  function clearStage(name) {
    const el = stageEl(name);
    el.classList.remove("done", "running");
    $(".count", el).textContent = "–";
    $(".detail", el).textContent = "";
  }

  function renderChecks(r) {
    $("#checks").innerHTML = r.quality.checks
      .map((c) => `<li><span class="st ${c.passed ? "" : "fail"}">${c.passed ? "Pass" : "Fail"}</span><span>${c.name}</span><span class="d">${c.detail}</span></li>`)
      .join("");
  }

  function renderPipeline(report) {
    if (!report) {
      STAGES.forEach(clearStage);
      $("#checks").innerHTML = "";
      $("#runStatus").textContent = "";
      return;
    }
    STAGES.forEach((s) => fillStage(s, report));
    renderChecks(report);
    $("#runStatus").textContent = `Last run took ${report.duration_ms} ms.`;
  }

  async function runPipeline() {
    const btn = $("#runBtn");
    const status = $("#runStatus");
    btn.disabled = true;
    btn.textContent = "Running…";
    status.textContent = "";
    $("#checks").innerHTML = "";
    STAGES.forEach(clearStage);
    stageEl("extract").classList.add("running");

    try {
      const report = await api(`/api/run?city=${state.city}`, { method: "POST" });
      for (let i = 0; i < STAGES.length; i++) {
        if (i > 0) stageEl(STAGES[i]).classList.add("running");
        await sleep(450);
        fillStage(STAGES[i], report);
        if (STAGES[i] === "quality") renderChecks(report);
      }
      status.textContent = `Finished in ${report.duration_ms} ms. ${report.load.updated} rows were updated and ${report.load.inserted} were new.`;
      if (report.source === "sample") showNotice(report.note || "Showing sample data.");
      // refresh the dashboard with what is now in the database
      const fresh = await api(`/api/dashboard?city=${state.city}`);
      state.data = fresh;
      renderHero(fresh);
      renderChart(fresh);
      renderDaily(fresh);
    } catch (err) {
      STAGES.forEach(clearStage);
      status.textContent = "The pipeline could not run. Try again in a moment.";
    } finally {
      btn.disabled = false;
      btn.textContent = `Run pipeline for ${state.data ? state.data.name : "this city"}`;
    }
  }

  // ---------- start ----------
  let resizeTimer;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => state.data && renderChart(state.data), 150);
  });

  async function init() {
    $("#runBtn").addEventListener("click", runPipeline);
    try {
      state.cities = await api("/api/cities");
    } catch (err) {
      showError("Couldn't reach the server.", () => location.reload());
      $("#main").setAttribute("aria-busy", "false");
      return;
    }
    const wanted = new URLSearchParams(location.search).get("city");
    if (wanted && state.cities.some((c) => c.key === wanted)) state.city = wanted;
    renderTabs();
    loadCity();
  }

  init();
})();

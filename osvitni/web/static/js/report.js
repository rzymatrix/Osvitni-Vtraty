// Report page: tabs, subject switcher, Chart.js charts (single-series bars, one axis each).
(function () {
  var data = JSON.parse(document.getElementById("chart-data").textContent);
  var BLUE = "#257de0", BLUE_HOVER = "#1b64be", GRAY = "#c2c2c2";
  var INK_2 = "#666666", GRID = "#e7e7e7", AXIS = "#c2c2c2";
  var hasChart = typeof Chart !== "undefined";
  var fmt = new Intl.NumberFormat("uk-UA", { maximumFractionDigits: 1 });

  if (hasChart) {
    Chart.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';
    Chart.defaults.color = INK_2;
  }

  function barChart(canvas, labels, values, opts) {
    opts = opts || {};
    var incomplete = opts.incomplete || [];
    var colors = values.map(function (_, i) { return incomplete[i] ? GRAY : BLUE; });
    return new Chart(canvas, {
      type: "bar",
      data: {
        labels: labels,
        datasets: [{
          data: values,
          backgroundColor: colors,
          hoverBackgroundColor: colors.map(function (c) { return c === BLUE ? BLUE_HOVER : "#a8a8a8"; }),
          borderRadius: 4,
          borderSkipped: "start",
          maxBarThickness: 24,
          categoryPercentage: 0.8,
          barPercentage: 0.9,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#ffffff",
            titleColor: "#191919",
            bodyColor: "#191919",
            borderColor: "rgba(11,11,11,0.12)",
            borderWidth: 1,
            padding: 10,
            displayColors: false,
            callbacks: {
              label: function (ctx) {
                var line = fmt.format(ctx.parsed.y) + " " + (opts.unit || "");
                return incomplete[ctx.dataIndex] ? [line, "неповні дані"] : line;
              },
            },
          },
        },
        scales: {
          x: { grid: { display: false }, border: { color: AXIS }, ticks: { maxRotation: 0, autoSkip: true } },
          y: {
            beginAtZero: true,
            grid: { color: GRID },
            border: { display: false },
            ticks: { precision: 0 },
            title: { display: !!opts.yTitle, text: opts.yTitle, color: INK_2 },
          },
        },
      },
    });
  }

  // ---- tabs
  var tabs = Array.prototype.slice.call(document.querySelectorAll('[role="tab"]'));
  var shown = {};
  function selectTab(tab) {
    tabs.forEach(function (t) {
      var on = t === tab;
      t.setAttribute("aria-selected", on ? "true" : "false");
      t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute("aria-controls")).hidden = !on;
    });
    onShow(tab.id);
  }
  tabs.forEach(function (tab, i) {
    tab.addEventListener("click", function () { selectTab(tab); });
    tab.addEventListener("keydown", function (e) {
      var d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (!d) return;
      var next = tabs[(i + d + tabs.length) % tabs.length];
      next.focus();
      selectTab(next);
    });
  });
  document.querySelectorAll("[data-goto]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      e.preventDefault();
      selectTab(document.getElementById(a.dataset.goto));
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });

  function onShow(id) {
    if (!hasChart) return;
    if (id === "tab-subjects" && !shown.subjects) { shown.subjects = true; showSubject(0); }
    if (id === "tab-period" && !shown.period) { shown.period = true; drawPeriod("weeks"); }
  }

  // ---- subjects
  var subjectCharts = {};
  var navButtons = document.querySelectorAll("[data-subject]");
  function showSubject(idx) {
    navButtons.forEach(function (b) { b.setAttribute("aria-current", b.dataset.subject == idx ? "true" : "false"); });
    document.querySelectorAll("[data-subject-panel]").forEach(function (p) {
      var on = p.dataset.subjectPanel == idx;
      p.hidden = !on;
      if (on && hasChart && !subjectCharts[idx]) {
        var sm = data.subjectMonths;
        subjectCharts[idx] = barChart(p.querySelector("canvas"), sm.labels, sm.series[p.dataset.name] || [],
          { unit: "год", yTitle: "годин", incomplete: sm.incomplete });
      }
    });
  }
  navButtons.forEach(function (b) {
    b.addEventListener("click", function () { showSubject(b.dataset.subject); });
  });

  // ---- period
  var lostChart, alertsChart;
  function drawPeriod(unit) {
    var d = data[unit];
    if (lostChart) lostChart.destroy();
    if (alertsChart) alertsChart.destroy();
    lostChart = barChart(document.getElementById("chart-lost"), d.labels, d.lostHours,
      { unit: "год", yTitle: "годин", incomplete: d.incomplete });
    alertsChart = barChart(document.getElementById("chart-alerts"), d.labels, d.alerts,
      { unit: "тривог", yTitle: "тривог", incomplete: d.incomplete });
    document.querySelectorAll("[data-unit]").forEach(function (b) {
      b.setAttribute("aria-pressed", b.dataset.unit === unit ? "true" : "false");
    });
    document.querySelectorAll("[data-unit-table]").forEach(function (t) {
      t.hidden = t.dataset.unitTable !== unit;
    });
  }
  document.querySelectorAll("[data-unit]").forEach(function (b) {
    b.addEventListener("click", function () { drawPeriod(b.dataset.unit); });
  });
})();

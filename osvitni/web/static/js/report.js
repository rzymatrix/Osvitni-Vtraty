// Report page: tabs, subject switcher, Chart.js charts (single-series bars, one axis each).
(function () {
  var data = JSON.parse(document.getElementById("chart-data").textContent);
  var hasChart = typeof Chart !== "undefined";
  var fmt = new Intl.NumberFormat("uk-UA", { maximumFractionDigits: 1 });
  var charts = [];

  // Colours come from CSS custom properties, so light and dark themes each get their own steps.
  function palette() {
    var cs = getComputedStyle(document.documentElement);
    function v(name) { return cs.getPropertyValue(name).trim(); }
    return {
      series: v("--chart-series"), seriesHover: v("--chart-series-hover"), muted: v("--chart-muted"),
      grid: v("--chart-grid"), axis: v("--chart-axis"), ink: v("--chart-ink"),
      tooltipBg: v("--tooltip-bg"), tooltipInk: v("--tooltip-ink"),
    };
  }

  function applyTheme(chart) {
    var c = palette();
    var incomplete = chart.$incomplete || [];
    var ds = chart.data.datasets[0];
    ds.backgroundColor = ds.data.map(function (_, i) { return incomplete[i] ? c.muted : c.series; });
    ds.hoverBackgroundColor = ds.data.map(function (_, i) { return incomplete[i] ? c.muted : c.seriesHover; });
    var o = chart.options;
    o.scales.x.border.color = c.axis;
    o.scales.x.ticks.color = c.ink;
    o.scales.y.grid.color = c.grid;
    o.scales.y.ticks.color = c.ink;
    o.scales.y.title.color = c.ink;
    o.plugins.tooltip.backgroundColor = c.tooltipBg;
    o.plugins.tooltip.titleColor = c.tooltipInk;
    o.plugins.tooltip.bodyColor = c.tooltipInk;
    o.plugins.tooltip.borderColor = c.axis;
  }

  if (hasChart) {
    Chart.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';
  }
  document.addEventListener("themechange", function () {
    charts.forEach(function (ch) { applyTheme(ch); ch.update("none"); });
  });

  function barChart(canvas, labels, values, opts) {
    opts = opts || {};
    var incomplete = opts.incomplete || [];
    var chart = new Chart(canvas, {
      type: "bar",
      data: {
        labels: labels,
        datasets: [{
          data: values,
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
          x: { grid: { display: false }, border: {}, ticks: { maxRotation: 0, autoSkip: true } },
          y: {
            beginAtZero: true,
            grid: {},
            border: { display: false },
            ticks: { precision: 0 },
            title: { display: !!opts.yTitle, text: opts.yTitle },
          },
        },
      },
    });
    chart.$incomplete = incomplete;
    applyTheme(chart);
    chart.update("none");
    charts.push(chart);
    return chart;
  }

  function destroy(chart) {
    if (!chart) return;
    charts = charts.filter(function (c) { return c !== chart; });
    chart.destroy();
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

  // ---- subject search: filters the list (and the all-subjects table); opens the first match
  var search = document.getElementById("subject-search");
  var empty = document.getElementById("subject-empty");
  if (search) {
    search.addEventListener("input", function () {
      var q = search.value.trim().toLowerCase();
      var first = null, current = null;
      navButtons.forEach(function (b) {
        var match = !q || b.dataset.name.indexOf(q) !== -1;
        b.hidden = !match;
        if (match && !first) first = b;
        if (match && b.getAttribute("aria-current") === "true") current = b;
      });
      document.querySelectorAll("#panel-subjects tr[data-name]").forEach(function (tr) {
        tr.hidden = !!q && tr.dataset.name.indexOf(q) === -1;
      });
      empty.hidden = !!first;
      if (first && !current) showSubject(first.dataset.subject);
    });
  }

  // ---- group / boys-girls filter: re-request the report for the chosen part of the class
  // The open tab, subject and week/month choice go along with the request; the server renders
  // the new page already on them (no flash of the first tab).
  var filters = document.getElementById("filters");
  if (filters) {
    filters.addEventListener("change", function () {
      var tab = tabs.filter(function (t) { return t.getAttribute("aria-selected") === "true"; })[0];
      var subj = document.querySelector("[data-subject-panel]:not([hidden])");
      var unit = document.querySelector('[data-unit][aria-pressed="true"]');
      if (tab) filters.elements.view_tab.value = tab.id;
      if (subj) filters.elements.view_subject.value = subj.dataset.name;
      if (unit) filters.elements.view_unit.value = unit.dataset.unit;
      filters.classList.add("busy");
      filters.submit();
    });
  }

  // ---- period
  var lostChart, alertsChart;
  function drawPeriod(unit) {
    var d = data[unit];
    destroy(lostChart);
    destroy(alertsChart);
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

  // ---- the page may open on any tab (kept across a filter change): draw its charts now
  (function initial() {
    if (!hasChart) return;
    var tab = tabs.filter(function (t) { return t.getAttribute("aria-selected") === "true"; })[0];
    if (!tab || tab.id === "tab-overview") return;
    if (tab.id === "tab-subjects") {
      shown.subjects = true;
      var panel = document.querySelector("[data-subject-panel]:not([hidden])");
      showSubject(panel ? panel.dataset.subjectPanel : 0);
    } else {
      shown.period = true;
      var unit = document.querySelector('[data-unit][aria-pressed="true"]');
      drawPeriod(unit ? unit.dataset.unit : "weeks");
    }
  })();
})();

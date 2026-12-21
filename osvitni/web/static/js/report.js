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
    if (id === "tab-period" && !shown.period) { shown.period = true; var u = document.querySelector('[data-unit][aria-pressed="true"]'); drawPeriod(u ? u.dataset.unit : "weeks"); }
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
      filters.elements.view_period.value = rangeState();
      filters.classList.add("busy");
      filters.submit();
    });
  }

  // ---- period: alerts chart + table by weeks / months
  var alertsChart;
  function drawAlerts(unit) {
    var d = data[unit];
    destroy(alertsChart);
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
    b.addEventListener("click", function () { drawAlerts(b.dataset.unit); });
  });

  // ---- period: lost time for a chosen range (last 5 school days by default)
  var daily = data.daily || { days: [], lessons: {}, gaps: [] };
  var DOW = ["Нд", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"];
  var MAX_DAY_BARS = 31; // longer custom ranges are shown by week
  var mode = "last5";
  var lostChart;
  var el = {
    card: document.getElementById("lost-card"),
    sub: document.getElementById("lost-sub"),
    summary: document.getElementById("lost-summary"),
    empty: document.getElementById("lost-empty"),
    canvas: document.getElementById("chart-lost"),
    day: document.getElementById("pick-day"),
    week: document.getElementById("pick-week"),
    from: document.getElementById("pick-from"),
    to: document.getElementById("pick-to"),
  };

  function dmy(iso) { return iso.slice(8, 10) + "." + iso.slice(5, 7); }
  function dmyy(iso) { return dmy(iso) + "." + iso.slice(0, 4); }
  function dow(iso) { return DOW[new Date(iso + "T12:00:00").getDay()]; }
  function inGap(iso) {
    return daily.gaps.some(function (g) { return g[0] <= iso && iso <= g[1]; });
  }
  function mondayOf(iso) {
    var d = new Date(iso + "T12:00:00");
    d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    return d.toISOString().slice(0, 10);
  }
  function hm(minutes) {
    var m = Math.round(minutes);
    var h = Math.floor(m / 60);
    return h ? h + " год " + (m % 60) + " хв" : m + " хв";
  }
  function daysBetween(a, b) {
    return daily.days.filter(function (d) { return d[0] >= a && d[0] <= b; });
  }

  // Defaults for the pickers: the last school day / the last 5 school days.
  var lastDay = daily.days.length ? daily.days[daily.days.length - 1][0] : "";
  var last5 = daily.days.slice(-5);
  if (lastDay) {
    el.day.value = lastDay;
    el.from.value = last5[0][0];
    el.to.value = lastDay;
  }

  function series() {
    // -> {labels, values, incomplete, unit, sub, scheduled, lost, empty}
    var out = { labels: [], values: [], incomplete: [], unit: "хв", scheduled: 0, lost: 0 };
    function byDay(days) {
      days.forEach(function (d) {
        out.labels.push([dow(d[0]), dmy(d[0])]);
        out.values.push(Math.round(d[2]));
        out.incomplete.push(inGap(d[0]));
        out.scheduled += d[1];
        out.lost += d[2];
      });
    }
    if (mode === "last5") {
      byDay(last5);
      out.sub = "Останні 5 навчальних днів" + (last5.length ? " · " + dmy(last5[0][0]) + "–" + dmyy(lastDay) : "");
      out.empty = "Ще немає навчальних днів.";
    } else if (mode === "day") {
      var day = el.day.value;
      (daily.lessons[day] || []).forEach(function (l) {
        out.labels.push([l[0], l[1]]);
        out.values.push(Math.round(l[3]));
        out.incomplete.push(inGap(day));
        out.lost += l[3];
      });
      var total = daily.days.filter(function (d) { return d[0] === day; })[0];
      if (total) { out.scheduled = total[1]; out.lost = total[2]; }
      out.sub = day ? dow(day) + ", " + dmyy(day) + " · по уроках" : "Оберіть день";
      out.empty = day ? "У цей день уроків за розкладом немає." : "Оберіть день.";
    } else if (mode === "week") {
      var w = el.week.value.split("|");
      byDay(daysBetween(w[0], w[1]));
      out.sub = "Тиждень " + dmy(w[0]) + "–" + dmyy(w[1]);
      out.empty = "Цього тижня уроків немає.";
    } else if (mode === "range") {
      var a = el.from.value, b = el.to.value;
      if (!a || !b || a > b) {
        out.sub = "Свій період";
        out.empty = "Оберіть початковий і кінцевий день (початок — не пізніше кінця).";
        return out;
      }
      var days = daysBetween(a, b);
      out.sub = dmyy(a) + " — " + dmyy(b);
      out.empty = "У цьому періоді уроків немає.";
      if (days.length <= MAX_DAY_BARS) {
        byDay(days);
      } else { // long range: one bar per week, in hours
        var weeks = {};
        var order = [];
        days.forEach(function (d) {
          var k = mondayOf(d[0]);
          if (!weeks[k]) { weeks[k] = { s: 0, l: 0, gap: false, first: d[0], last: d[0] }; order.push(k); }
          weeks[k].s += d[1]; weeks[k].l += d[2]; weeks[k].last = d[0];
          weeks[k].gap = weeks[k].gap || inGap(d[0]);
        });
        out.unit = "год";
        order.forEach(function (k) {
          var x = weeks[k];
          out.labels.push(dmy(x.first) + "–" + dmy(x.last));
          out.values.push(Math.round(x.l / 6) / 10);
          out.incomplete.push(x.gap);
          out.scheduled += x.s; out.lost += x.l;
        });
        out.sub += " · по тижнях";
      }
    } else { // year
      var all = data.weeks;
      out.unit = "год";
      out.labels = all.labels; out.values = all.lostHours; out.incomplete = all.incomplete;
      daily.days.forEach(function (d) { out.scheduled += d[1]; out.lost += d[2]; });
      out.sub = "Увесь навчальний рік · по тижнях";
      out.empty = "Ще немає даних.";
    }
    return out;
  }

  function drawLost() {
    var s = series();
    document.querySelectorAll("[data-mode]").forEach(function (b) {
      b.setAttribute("aria-pressed", b.dataset.mode === mode ? "true" : "false");
    });
    document.querySelectorAll("[data-pick]").forEach(function (p) { p.hidden = p.dataset.pick !== mode; });
    el.sub.textContent = s.sub;
    var has = s.values.length > 0;
    el.summary.innerHTML = has
      ? "Втрачено <strong>" + hm(s.lost) + "</strong> з " + hm(s.scheduled) + " уроків" +
        (s.scheduled ? " · <strong>" + fmt.format(100 * s.lost / s.scheduled) + "%</strong>" : "")
      : "";
    el.empty.hidden = has;
    el.empty.textContent = s.empty || "";
    el.canvas.style.visibility = has ? "" : "hidden";
    destroy(lostChart);
    lostChart = null;
    if (has && hasChart) {
      lostChart = barChart(el.canvas, s.labels, s.values, {
        unit: s.unit, yTitle: s.unit === "год" ? "годин" : "хвилин", incomplete: s.incomplete,
      });
    }
  }

  function rangeState() {
    if (mode === "day") return "day|" + el.day.value;
    if (mode === "week") return "week|" + el.week.value;
    if (mode === "range") return "range|" + el.from.value + "|" + el.to.value;
    return mode;
  }

  // Restore the range saved before a filter change.
  (function restoreRange() {
    var parts = (el.card && el.card.dataset.state || "").split("|");
    if (!parts[0]) return;
    mode = parts[0];
    if (mode === "day" && parts[1]) el.day.value = parts[1];
    if (mode === "week" && parts[2]) {
      var v = parts[1] + "|" + parts[2];
      if (Array.prototype.some.call(el.week.options, function (o) { return o.value === v; })) el.week.value = v;
    }
    if (mode === "range" && parts[2]) { el.from.value = parts[1]; el.to.value = parts[2]; }
  })();

  document.querySelectorAll("[data-mode]").forEach(function (b) {
    b.addEventListener("click", function () { mode = b.dataset.mode; drawLost(); });
  });
  [el.day, el.week, el.from, el.to].forEach(function (input) {
    input.addEventListener("change", drawLost);
  });

  function drawPeriod(unit) {
    drawAlerts(unit);
    drawLost();
  }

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

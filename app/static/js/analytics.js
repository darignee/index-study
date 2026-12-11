/* Weekly analytics: one data source, five visualizations, no page reloads. */
(function () {
  "use strict";

  const payload = window.INDEX_ANALYTICS;
  const select = document.getElementById("chartType");
  const canvas = document.getElementById("studyChart");
  const stage = document.getElementById("chartStage");
  const empty = document.getElementById("chartEmpty");
  const summary = document.getElementById("chartSummary");

  if (!payload || !select || !canvas || !stage) return;

  const CHART_TYPES = {
    bar: "bar",
    pie: "pie",
    line: "line",
    area: "line",
  };

  let chart = null;
  const reduceMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  ).matches;

  function accentColor() {
    const value = getComputedStyle(document.documentElement)
      .getPropertyValue("--accent")
      .trim();
    return value || "#18181b";
  }

  function withAlpha(hex, alpha) {
    const match = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
    if (!match) return "rgba(24, 24, 27, " + alpha + ")";
    return (
      "rgba(" +
      parseInt(match[1], 16) +
      ", " +
      parseInt(match[2], 16) +
      ", " +
      parseInt(match[3], 16) +
      ", " +
      alpha +
      ")"
    );
  }

  function hasData() {
    return (payload.minutes || []).some(function (value) {
      return value > 0;
    });
  }

  function renderSummary() {
    const body = document.getElementById("summaryBody");
    if (!body) return;
    const days = [
      "Monday",
      "Tuesday",
      "Wednesday",
      "Thursday",
      "Friday",
      "Saturday",
      "Sunday",
    ];

    body.innerHTML = "";
    (payload.minutes || []).forEach(function (minutes, index) {
      const row = document.createElement("tr");

      const name = document.createElement("th");
      name.scope = "row";
      name.className = "fw-semibold";
      name.textContent = days[index];

      const date = document.createElement("td");
      date.textContent = ((payload.dates || [])[index] || "").replace(
        /^\w+, /,
        ""
      );

      const studied = document.createElement("td");
      studied.textContent = minutes ? payload.values[index] : "—";

      const goal = document.createElement("td");
      goal.className = "text-end";
      if (minutes >= 60) {
        goal.innerHTML =
          '<span class="priority priority-low"><span class="priority-dot"></span>Met</span>';
      } else if (minutes > 0) {
        goal.innerHTML =
          '<span class="priority priority-medium"><span class="priority-dot"></span>' +
          minutes +
          "m</span>";
      } else {
        goal.innerHTML = '<span class="panel-hint">Off</span>';
      }

      row.append(name, date, studied, goal);
      body.appendChild(row);
    });

    const total = document.getElementById("summaryTotal");
    if (total) total.textContent = payload.totalLabel;
  }

  function buildChart(type) {
    const accent = accentColor();
    const values = payload.minutes || [];
    const labels = payload.labels || [];

    if (chart) {
      chart.destroy();
      chart = null;
    }

    const isPie = type === "pie";
    const isArea = type === "area";
    const lineLike = type === "line" || isArea;

    chart = new window.Chart(canvas.getContext("2d"), {
      type: CHART_TYPES[type],
      data: {
        labels: labels,
        datasets: [
          {
            label: "Study minutes",
            data: values,
            backgroundColor: isPie
              ? values.map(function (_value, index) {
                  return withAlpha(accent, Math.max(0.35, 0.9 - index * 0.08));
                })
              : lineLike
                ? withAlpha(accent, isArea ? 0.18 : 0.05)
                : accent,
            borderColor: accent,
            borderWidth: lineLike ? 2 : 0,
            borderRadius: isPie ? 0 : 5,
            fill: isArea,
            tension: 0.32,
            pointRadius: lineLike ? 3 : 0,
            pointHoverRadius: 5,
            pointBackgroundColor: accent,
            pointBorderColor: "#ffffff",
            pointBorderWidth: 2,
            hoverOffset: isPie ? 6 : 0,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: reduceMotion ? false : { duration: 350 },
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            display: isPie,
            position: "bottom",
            labels: {
              boxWidth: 10,
              boxHeight: 10,
              usePointStyle: true,
              padding: 16,
              color: accentColor(),
              font: { family: "Inter, sans-serif", size: 11 },
            },
          },
          tooltip: {
            backgroundColor: "#18181b",
            titleFont: { family: "Inter, sans-serif", size: 12 },
            bodyFont: { family: "Inter, sans-serif", size: 12 },
            padding: 10,
            displayColors: !isPie,
            callbacks: {
              title: function (items) {
                const index = items[0].dataIndex;
                return (payload.dates || [])[index] || labels[index];
              },
              label: function (item) {
                return " " + (payload.values || [])[item.dataIndex];
              },
            },
          },
        },
        scales: isPie
          ? {}
          : {
              x: {
                grid: { display: false },
                border: { display: false },
                ticks: {
                  color: accentColor(),
                  font: { family: "Inter, sans-serif", size: 11 },
                },
              },
              y: {
                beginAtZero: true,
                grid: { color: "rgba(0, 0, 0, 0.06)" },
                border: { display: false },
                ticks: {
                  color: accentColor(),
                  font: { family: "Inter, sans-serif", size: 11 },
                  callback: function (value) {
                    return value + "m";
                  },
                },
              },
            },
      },
    });
  }

  function show(type) {
    const summaryMode = type === "summary";
    const dataPresent = hasData();

    stage.setAttribute("data-chart-type", type);
    canvas.hidden = summaryMode || !dataPresent;
    summary.hidden = !summaryMode;
    empty.hidden = summaryMode || dataPresent;

    if (summaryMode) {
      renderSummary();
      if (chart) {
        chart.destroy();
        chart = null;
      }
      return;
    }

    if (!window.Chart || !dataPresent) {
      if (chart) {
        chart.destroy();
        chart = null;
      }
      return;
    }

    buildChart(type);
  }

  function savePreference(type) {
    const token = document
      .querySelector('meta[name="csrf-token"]')
      .getAttribute("content");
    const body = new FormData();
    body.append("chart_type", type);
    body.append("csrf_token", token);

    fetch("/settings/chart", {
      method: "POST",
      body: body,
      headers: { "X-Requested-With": "fetch" },
      credentials: "same-origin",
    }).catch(function () {
      /* The chart still switches locally if the preference cannot be saved. */
    });
  }

  select.addEventListener("change", function () {
    const type = select.value;
    show(type);
    savePreference(type);
  });

  show(payload.chartType || "bar");
})();

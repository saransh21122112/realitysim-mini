// Thin Plotly wrappers. One fixed colour per strategy, used on every chart.
export const COLORS = ["#52c7e6", "#e5ad4e", "#8f8ff0", "#5ccf9f", "#e583b5", "#4d87e0"];

export function plot(el, traces, layout = {}) {
  const axis = { gridcolor: "#1b3254", zerolinecolor: "#1b3254", automargin: true };
  const { xaxis, yaxis, ...rest } = layout;
  return window.Plotly.react(el, traces, {
    paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", font: { color: "#dce8f6", size: 12 },
    margin: { l: 55, r: 15, t: 46, b: 95 }, legend: { orientation: "h", yref: "container", y: 0, yanchor: "bottom" }, height: 360,
    ...rest, xaxis: { ...axis, ...xaxis }, yaxis: { ...axis, ...yaxis },
  }, { responsive: true, displaylogo: false });
}

const scaleOf = (metric) => (metric.unit === "%" || metric.kind === "proportion" ? 100 : 1);

export function histogram(el, metric, series) {
  const k = scaleOf(metric);
  plot(el, series.map(({ name, color, summary }) => {
    const { counts, edges } = summary.histogram;
    const total = counts.reduce((a, b) => a + b, 0);
    return { type: "scatter", mode: "lines", name, line: { color, shape: "hvh", width: 1.8 }, fill: "tozeroy",
             fillcolor: color + "22", x: counts.map((_, i) => k * (edges[i] + edges[i + 1]) / 2),
             y: counts.map((c) => c / total) };
  }), { title: { text: `Distribution: ${metric.label}` },
        xaxis: { title: { text: metric.unit || "value" } }, yaxis: { title: { text: "Share of runs" } } });
}

export function intervalBars(el, title, metric, series) {
  const k = scaleOf(metric);
  plot(el, [{ type: "bar", x: series.map((s) => s.name), y: series.map((s) => k * s.summary.mean),
    marker: { color: series.map((s) => s.color) },
    error_y: { type: "data", symmetric: false, color: "#dce8f6",
      array: series.map((s) => k * (s.summary.ci[1] - s.summary.mean)),
      arrayminus: series.map((s) => k * (s.summary.mean - s.summary.ci[0])) } }],
    { title: { text: title }, showlegend: false,
      yaxis: { title: { text: k === 100 ? "%" : metric.unit }, rangemode: "tozero" } });
}

export function generic(el, chart) {
  const traces = [];
  chart.series.forEach((s, i) => {
    const color = COLORS[i % COLORS.length];
    if (s.band) traces.push(
      { x: s.x, y: s.band.low, mode: "lines", line: { width: 0 }, showlegend: false, hoverinfo: "skip" },
      { x: s.x, y: s.band.high, mode: "lines", line: { width: 0 }, fill: "tonexty", fillcolor: color + "33",
        name: s.band.name });
    traces.push({ x: s.x, y: s.y, mode: "lines", name: s.name, line: { color, width: 1.5 } });
  });
  plot(el, traces, { title: { text: chart.title }, xaxis: { title: { text: chart.x_label } },
                     yaxis: { title: { text: chart.y_label } } });
}

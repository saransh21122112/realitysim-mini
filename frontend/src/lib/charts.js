// Chart specs. Palette: the dark categorical set, validated against the panel surface #071528
// (lightness, chroma, colour-blind separation, contrast all pass). Colour follows the strategy, never its rank.
import Plotly from "plotly.js-dist-min";

const PALETTES = {
  dark: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23"],
  // light: passes the checks; some slots are under 3:1 on white, so every chart keeps text labels and a table
  light: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"],
};
const theme = () => document.documentElement.dataset.theme ?? "dark";
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
export const color = (index) => PALETTES[theme()][index % PALETTES.dark.length];

const scaleOf = (metric) => (metric.unit === "%" || metric.kind === "proportion" ? 100 : 1);
const unitOf = (metric) => (scaleOf(metric) === 100 ? "%" : metric.unit);

function layout(title, { xaxis, yaxis, showlegend = true }) {
  const axis = { gridcolor: css("--chart-grid"), zeroline: false, linecolor: css("--chart-grid"), automargin: true };
  return {
    title: { text: title, font: { size: 15 }, x: 0.02, xanchor: "left" },
    paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    font: { color: css("--text"), size: 13, family: "-apple-system, BlinkMacSystemFont, Inter Variable, system-ui, sans-serif" },
    margin: { l: 55, r: 16, t: 48, b: showlegend ? 95 : 50 }, height: 360, showlegend,
    legend: { orientation: "h", yref: "container", y: 0, yanchor: "bottom" },
    hoverlabel: { bgcolor: css("--solid"), bordercolor: css("--edge-hot"), font: { color: css("--text") } },
    xaxis: { ...axis, ...xaxis }, yaxis: { ...axis, ...yaxis },
  };
}

export const histogramSpec = (metric, series) => {
  const k = scaleOf(metric);
  return {
    data: series.map(({ name, color, summary }) => {
      const { counts, edges } = summary.histogram;
      const total = counts.reduce((a, b) => a + b, 0);
      return { type: "scatter", mode: "lines", name, line: { color, shape: "hvh", width: 2 }, fill: "tozeroy",
        fillcolor: color + "1f", x: counts.map((_, i) => (k * (edges[i] + edges[i + 1])) / 2),
        y: counts.map((c) => c / total) };
    }),
    layout: layout(`Distribution: ${metric.label}`, { xaxis: { title: { text: unitOf(metric) || "value" } },
      yaxis: { title: { text: "Share of runs" } } }),
  };
};

/** Bars from zero with 95% intervals. Names sit under each bar, so no legend is needed. */
export const intervalSpec = (title, metric, series) => {
  const k = scaleOf(metric);
  return {
    data: [{ type: "bar", x: series.map((s) => s.name), y: series.map((s) => k * s.summary.mean), width: 0.55,
      marker: { color: series.map((s) => s.color), cornerradius: 4 },
      error_y: { type: "data", symmetric: false, color: css("--text"), thickness: 1.5,
        array: series.map((s) => k * (s.summary.ci[1] - s.summary.mean)),
        arrayminus: series.map((s) => k * (s.summary.mean - s.summary.ci[0])) },
      hovertemplate: "%{x}<br>%{y:,.2f}<extra></extra>" }],
    layout: layout(title, { showlegend: false, yaxis: { title: { text: unitOf(metric) }, rangemode: "tozero" } }),
  };
};

export const linesSpec = (title, xTitle, yTitle, data) => ({
  data, layout: { ...layout(title, { xaxis: { title: { text: xTitle } }, yaxis: { title: { text: yTitle } } }),
    hovermode: "x unified" },
});

/** Cost against success, one point per strategy with 95% intervals on both axes. The dashed line is the success limit. */
export const tradeoffSpec = (xMetric, yMetric, series, minSuccess) => {
  const kx = scaleOf(xMetric), ky = scaleOf(yMetric);
  const bars = (summary, k) => ({ type: "data", symmetric: false, color: css("--muted"), thickness: 1.2,
    array: [k * (summary.ci[1] - summary.mean)], arrayminus: [k * (summary.mean - summary.ci[0])] });
  const xs = series.map((s) => kx * s.x.mean);
  const pad = (Math.max(...xs) - Math.min(...xs)) * 0.15 || 1;
  const limit = minSuccess == null ? [] : [{ type: "scatter", mode: "lines", x: [Math.min(...xs) - pad, Math.max(...xs) + pad],
    y: [ky * minSuccess, ky * minSuccess], line: { dash: "dash", color: css("--muted"), width: 1 }, name: "Success limit", hoverinfo: "skip" }];
  return {
    data: [...limit, ...series.map((s) => ({ type: "scatter", mode: "markers", name: s.name, x: [kx * s.x.mean], y: [ky * s.y.mean],
      marker: { color: s.color, size: 12 }, error_x: bars(s.x, kx), error_y: bars(s.y, ky) }))],
    layout: layout(`Trade-off: ${yMetric.label} against ${xMetric.label}`, {
      xaxis: { title: { text: `${xMetric.label}${unitOf(xMetric) ? ` (${unitOf(xMetric)})` : ""}` } },
      yaxis: { title: { text: `${yMetric.label} (${unitOf(yMetric)})` }, rangemode: "tozero" } }),
  };
};

export function diagnosticSpec(chart) {
  const data = [];
  chart.series.forEach((s, i) => {
    const hue = color(i);
    if (s.band) data.push(
      { x: s.x, y: s.band.low, mode: "lines", line: { width: 0 }, showlegend: false, hoverinfo: "skip" },
      { x: s.x, y: s.band.high, mode: "lines", line: { width: 0 }, fill: "tonexty", fillcolor: hue + "33",
        name: s.band.name, hoverinfo: "skip" });
    data.push({ x: s.x, y: s.y, mode: "lines", name: s.name, line: { color: hue, width: 2 } });
  });
  return linesSpec(chart.title, chart.x_label, chart.y_label, data);
}

export function draw(element, spec) {
  Plotly.react(element, spec.data, spec.layout, { responsive: true, displaylogo: false });
}
export const purge = (element) => Plotly.purge(element);

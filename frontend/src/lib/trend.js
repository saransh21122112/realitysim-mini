/**
 * Keeps a short history of each gauge as a share of its maximum, for the live trend chart.
 * Rewinding (seek, reset) drops every point at or after the new time, so the line never doubles back on itself.
 * A point is only added when time has moved on by at least `step`, which keeps the chart light at animation frame rates.
 */
export function appendPoint(history, t, gauges, step) {
  for (const g of gauges) {
    const line = history[g.label] ?? (history[g.label] = { x: [], y: [] });
    while (line.x.length && line.x[line.x.length - 1] >= t) { line.x.pop(); line.y.pop(); }
    const last = line.x[line.x.length - 1];
    if (last === undefined || t - last >= step) { line.x.push(t); line.y.push(g.max ? (100 * g.value) / g.max : 0); }
  }
  return history;
}

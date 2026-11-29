"""Statistics over run outcomes, and strategy ranking."""
import numpy as np

Z95 = 1.959963984540054


def wilson(successes: float, n: int, z: float = Z95) -> tuple[float, float]:
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return float(max(0.0, centre - half)), float(min(1.0, centre + half))


def mean_ci(values: np.ndarray, z: float = Z95) -> tuple[float, float]:
    n = len(values)
    half = z * values.std(ddof=1) / np.sqrt(n) if n > 1 else float("inf")
    m = float(values.mean())
    return (m - float(half), m + float(half)) if np.isfinite(half) else (m, m)


def summarize(values: np.ndarray, spec) -> dict:
    n = len(values)
    mean = float(values.mean())
    if spec.kind == "proportion":
        return {"mean": mean, "ci": list(wilson(float(values.sum()), n))}
    worst_is_high = spec.direction == "min"
    p5, p50, p95 = (float(x) for x in np.percentile(values, [5, 50, 95]))
    cut = p95 if worst_is_high else p5
    tail = values[values >= cut] if worst_is_high else values[values <= cut]
    low, high = float(values.min()), float(values.max())
    if high - low <= 1e-9 * max(1.0, abs(mean)):  # constant up to float rounding: 30 bins would be zero-width
        counts, edges = np.histogram(values, bins=1, range=(low - 0.5, low + 0.5))
    else:
        counts, edges = np.histogram(values, bins=30)
    return {
        "mean": mean, "ci": list(mean_ci(values)), "std": float(values.std(ddof=1)) if n > 1 else 0.0,
        "p5": p5, "p50": p50, "p95": p95,
        "worst": float(values.max() if worst_is_high else values.min()),
        "tail_mean": float(tail.mean()),  # average of the worst ~5% of runs (CVaR)
        "histogram": {"counts": counts.tolist(), "edges": edges.tolist()},
    }


def summarize_all(arrays: dict, specs) -> dict:
    return {sid: {m.key: summarize(a[m.key], m) for m in specs} for sid, a in arrays.items()}


def paired_difference(a: np.ndarray, b: np.ndarray) -> dict:
    """CI of a-b on matched runs. Matching removes shared environment noise (common random numbers)."""
    d = a - b
    lo, hi = mean_ci(d)
    return {"mean": float(d.mean()), "ci": [lo, hi], "separated": bool(lo > 0 or hi < 0)}


def rank_strategies(summaries: dict, specs) -> list[dict]:
    """Order strategies from best to worst.

    summaries[strategy_id][metric_key] holds 'mean', 'ci' and, for non-proportion metrics,
    'p95', 'worst' and 'tail_mean'. `specs` are MetricSpec objects; m.role is one of
    objective (operating cost PLUS penalties) | cost | service | completion | utilization.
    'success' and 'failure' are always present.

    Returns [{"id": str, "score": float (higher is better), "reason": str}, ...] best first.
    """
    # TODO(saransh): this is YOUR decision. The baseline below only looks at success probability,
    # then average objective cost. It ignores failure risk and tail cost. See README "Your turn".
    objective = next(m.key for m in specs if m.role == "objective")
    order = sorted(summaries, key=lambda s: (-summaries[s]["success"]["mean"], summaries[s][objective]["mean"]))
    return [{
        "id": sid,
        "score": float(len(order) - i),
        "reason": f"success {summaries[sid]['success']['mean']:.1%}, "
                  f"mean total cost {summaries[sid][objective]['mean']:,.0f}",
    } for i, sid in enumerate(order)]

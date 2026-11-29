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


DEFAULT_LIMITS = {"min_success": 0.80, "max_failure": 0.05}


def rank_strategies(summaries: dict, specs, limits: dict | None = None) -> list[dict]:
    """The winner is the CHEAPEST strategy that meets the user's minimum success rate and failure limit.

    "Cheapest" is the mean objective cost (operating cost plus penalties). Strategies that miss a limit can
    never win however cheap they are. They are listed after the qualifying ones, closest to the limits first.
    If ranking[0]["qualifies"] is False there is NO acceptable winner. "borderline" means a 95% interval
    straddles a limit, so pass/fail could change with more runs.
    """
    limits = {**DEFAULT_LIMITS, **(limits or {})}
    low, high = limits["min_success"], limits["max_failure"]
    objective = next(m.key for m in specs if m.role == "objective")
    entries = []
    for sid, summary in summaries.items():
        success, failure, cost = summary["success"], summary["failure"], summary[objective]["mean"]
        short = max(0.0, low - success["mean"]) + max(0.0, failure["mean"] - high)
        missed = []
        if success["mean"] < low:
            missed.append(f"success {success['mean']:.1%} is below {low:.0%}")
        if failure["mean"] > high:
            missed.append(f"critical failure {failure['mean']:.1%} is above {high:.0%}")
        # the edges matter: 10,000 successes out of 10,000 still cannot prove a 100% requirement
        borderline = success["ci"][0] < low <= success["ci"][1] or failure["ci"][0] <= high < failure["ci"][1]
        reason = "; ".join(missed) if missed else (
            f"meets both limits (success {success['mean']:.1%}, critical failure {failure['mean']:.1%}) "
            f"with mean total cost {cost:,.0f}")
        entries.append({"id": sid, "qualifies": not missed, "borderline": bool(borderline), "reason": reason,
                        "_order": (bool(missed), short, cost)})
    entries.sort(key=lambda e: e.pop("_order"))
    return [{**e, "score": float(len(entries) - i)} for i, e in enumerate(entries)]

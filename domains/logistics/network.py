"""Shared synthetic map and travel-time model for logistics scenarios."""
import numpy as np

AREA_KM = 40.0
ROAD_FACTOR = 1.3  # road distance / straight-line distance


def spread_points(n: int, rng, lo=0.15, hi=0.85) -> np.ndarray:
    """Pick well-separated points (farthest-point sampling over random candidates)."""
    cand = rng.uniform(lo, hi, (max(50, n * 10), 2)) * AREA_KM
    chosen = [cand[0]]
    while len(chosen) < n:
        d = np.min([np.linalg.norm(cand - c, axis=1) for c in chosen], axis=0)
        chosen.append(cand[int(d.argmax())])
    return np.array(chosen)


def distance_matrix(points: np.ndarray) -> np.ndarray:
    diff = points[:, None, :] - points[None, :, :]
    return np.sqrt((diff ** 2).sum(-1)) * ROAD_FACTOR


def zones(points: np.ndarray) -> np.ndarray:
    return (points[:, 0] > AREA_KM / 2).astype(int) + 2 * (points[:, 1] > AREA_KM / 2).astype(int)


def rush_factor(clock_hour: float, peak: float) -> float:
    """Congestion multiplier (>=1) with morning and evening peaks."""
    h = clock_hour % 24
    return 1 + peak * float(np.exp(-((h - 8.5) / 1.2) ** 2) + np.exp(-((h - 17.5) / 1.5) ** 2))


def sample_traffic(n_points: int, uncertainty: float, rng) -> dict:
    """Median-1 lognormal factors: one city-wide (correlates all legs), four zonal, one per road leg."""
    return {
        "day": float(rng.lognormal(0, 0.6 * uncertainty)),
        "zone": rng.lognormal(0, 0.4 * uncertainty, 4),
        "leg": rng.lognormal(0, 0.3 * uncertainty, (n_points, n_points)),
    }

"""Reproducible random streams and named alternative operating conditions."""
import numpy as np

# Independent stream ids. Tuning and evaluation never share random worlds.
EVAL, TUNING, WORLD = 0, 1, 2


def rng_for(seed: int, stream: int, index: int = 0) -> np.random.Generator:
    """Depends only on (seed, stream, index), so batching and worker count cannot change results."""
    return np.random.default_rng([seed, stream, index])


def apply_preset(scenario, params: dict, preset: str | None) -> dict:
    """Apply a scenario's condition preset (multipliers on settings), clipped to the schema bounds."""
    validated = scenario.Params(**params).model_dump()
    if not preset or preset == "baseline":
        return validated
    if preset not in scenario.presets:
        raise ValueError(f"Unknown condition preset '{preset}'")
    schema = scenario.Params.model_json_schema()["properties"]
    for key, factor in scenario.presets[preset].items():
        spec = schema[key]
        value = validated[key] * factor
        value = min(max(value, spec.get("minimum", value)), spec.get("maximum", value))
        validated[key] = int(round(value)) if spec.get("type") == "integer" else value
    return scenario.Params(**validated).model_dump()

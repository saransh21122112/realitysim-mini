export function defaultConfig(scenario, overrides = {}) {
  const params = {};
  for (const [key, spec] of Object.entries(scenario.params_schema.properties)) {
    params[key] = overrides.params?.[key] ?? spec.default;
  }
  return {
    scenario_id: scenario.id,
    strategies: overrides.strategies ?? scenario.strategies.map((s) => s.id),
    strategy: overrides.strategy ?? scenario.strategies[0].id,
    preset: "", seed: overrides.seed ?? 42, run: 1, max_runs: overrides.max_runs ?? 10000,
    tune: overrides.tune ?? false, tune_trials: overrides.tune_trials ?? 20,
    limits: { min_success: 80, max_failure: 5, ...(overrides.limits && {
      min_success: +(overrides.limits.min_success * 100).toFixed(2), max_failure: +(overrides.limits.max_failure * 100).toFixed(2) }) },
    criteria: { proportion_half_width: 0.01, relative_half_width: 0.01, stability: 0.01, ...overrides.criteria },
    params,
  };
}

/** Form state (strings while editing) -> API request body. */
export function toRequest(config) {
  const params = {};
  for (const [key, value] of Object.entries(config.params)) {
    if (value === "" || value === null || value === undefined) continue;
    params[key] = Array.isArray(value) ? value : Number(value);
  }
  return {
    ...config, params, preset: config.preset || null, seed: Number(config.seed), run: Number(config.run) - 1,
    max_runs: Number(config.max_runs), tune_trials: Number(config.tune_trials),
    criteria: Object.fromEntries(Object.entries(config.criteria).map(([k, v]) => [k, Number(v)])),
    // the form shows percentages; the API takes fractions
    limits: Object.fromEntries(Object.entries(config.limits).map(([k, v]) => [k, Number(v) / 100])),
  };
}

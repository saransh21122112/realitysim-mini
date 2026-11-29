import pytest
from pydantic import ValidationError
from recipe_fixture import coffee

from simulation_engine.adaptive_controller import run_experiment
from simulation_engine.base import Recorder
from simulation_engine.expressions import Formula, FormulaError
from simulation_engine.monte_carlo import run_batch
from simulation_engine.recipe import Recipe, RecipeScenario, smoke_test
from simulation_engine.registry import all_scenarios, get_scenario, save_recipe
from simulation_engine.scenario_generator import rng_for


@pytest.mark.parametrize("attack", [
    "__import__('os').system('id')", "().__class__", "open('/etc/passwd')", "x.__dict__", "x[0]",
    "[i for i in range(10)]", "lambda: 1", "exec('1')", "getattr(x, 'a')", "'text'", "x := 3", "print(x)",
    "eval(x)", "globals()", "_power(2, 3)", "min.__self__", "f'{x}'", "10**10**10", "x" * 500,
])
def test_formulas_reject_anything_but_arithmetic(attack):
    try:
        formula = Formula(attack, {"x"})
    except FormulaError:
        return
    with pytest.raises(FormulaError):  # syntactically harmless but must fail safely, e.g. huge powers
        formula({"x": 2.0})


def test_formula_arithmetic_and_safe_failures():
    assert Formula("clip(a ** 2 / 3, 0, 10) if a > 1 and a < 9 else -1", {"a"})({"a": 6.0}) == 10
    for text in ("1 / (a - a)", "log(-a)", "exp(a * 1000)"):
        with pytest.raises(FormulaError):
            Formula(text, {"a"})({"a": 2.0})


@pytest.mark.parametrize("broken,message", [
    ({"success": "nonsense > 1"}, "unknown name"),
    ({"variables": [{"key": "cost", "formula": "served * 2"}, {"key": "served", "formula": "1"}]}, "unknown name"),
    ({"randoms": [{"key": "arrivals", "distribution": "normal", "args": ["1"]}]}, "needs 2"),
    ({"levers": [{"key": "min", "label": "x", "default": 1}]}, "reserved"),
])
def test_inconsistent_recipes_are_rejected(broken, message):
    with pytest.raises(ValueError, match=message):
        RecipeScenario(Recipe(**coffee(**broken)), "ai.test")


def test_a_change_that_could_not_affect_results_is_rejected():
    silent = {"id": "rush", "label": "Arrivals", "target": "arrival_rate", "low": 0.2, "high": 4, "default": 2}
    with pytest.raises(ValueError, match="no effect"):
        RecipeScenario(Recipe(**coffee(changes=[silent])), "ai.test")


def test_unknown_fields_and_bad_links_are_rejected():
    with pytest.raises(ValidationError):
        Recipe(**coffee(python="import os"))
    bad = coffee()
    bad["parameters"][0]["source"] = {"url": "javascript:alert(1)"}
    with pytest.raises(ValidationError):
        Recipe(**bad)


def test_saved_recipe_runs_like_any_other_scenario(tmp_path, monkeypatch):
    monkeypatch.setenv("RECIPE_DIR", str(tmp_path))
    sid = save_recipe(Recipe(**coffee()))
    assert sid in all_scenarios()
    scenario = get_scenario(sid)
    assert smoke_test(scenario) is not None
    params = scenario.Params().model_dump()
    strategies = {s.id: s.defaults() for s in scenario.strategies}
    whole = run_batch(sid, params, strategies, 3, 0, 20)
    again = run_batch(sid, params, strategies, 3, 10, 10)
    assert (whole["two"]["total_cost"][10:] == again["two"]["total_cost"]).all()  # reproducible
    assert whole["two"]["peak_queue"].mean() > whole["four"]["peak_queue"].mean()  # more staff, shorter queue
    result = run_experiment({"scenario_id": sid, "max_runs": 300, "tune": True, "tune_trials": 5,
                             "events": [{"t": 60, "type": "rush", "value": 2}]})
    assert len(result["ranking"]) == 3


def test_recipe_changes_never_rewrite_the_past_and_replay_has_gauges():
    scenario = RecipeScenario(Recipe(**coffee()), "ai.test")
    p = scenario.Params()
    env = scenario.sample_environment(p, None, rng_for(1, 0, 0))
    traces = []
    for events in ((), ({"t": 100, "type": "rush", "value": 3},)):
        rec = Recorder()
        scenario.simulate(p, None, env, "two", {}, rec, events=events)
        traces.append(rec.export(240, "minutes")["gauges"][0]["points"])
    assert [x for x in traces[0] if x[0] < 100] == [x for x in traces[1] if x[0] < 100]
    assert traces[0] != traces[1]


def test_scenario_ids_cannot_escape_the_recipe_folder():
    for bad in ("ai.../../etc/passwd", "ai.a/b", "ai.", "ai.UPPER"):
        with pytest.raises(ValueError):
            get_scenario(bad)

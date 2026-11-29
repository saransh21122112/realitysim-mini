import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from simulation_engine.base import MetricSpec
from simulation_engine.evaluators import rank_strategies, wilson

SPECS = (MetricSpec("cost", "Cost", role="objective"),)


def result(success, failure, cost, n=10_000):
    return {"success": {"mean": success, "ci": list(wilson(success * n, n))},
            "failure": {"mean": failure, "ci": list(wilson(failure * n, n))}, "cost": {"mean": cost}}


# the numbers from the trial experiment that exposed the old rule (failure there means "inconclusive")
TRIAL = {"n1000": result(.616, .384, 48.4), "n2000": result(.909, .091, 29.1),
         "n4000": result(.997, .003, 40.3), "n8000": result(1.0, 0.0, 80.0)}


def order(limits=None, data=TRIAL):
    return [(x["id"], x["qualifies"]) for x in rank_strategies(data, SPECS, limits)]


def test_cheapest_qualifying_strategy_wins_not_the_highest_success():
    assert order()[:2] == [("n4000", True), ("n8000", True)]
    assert dict(order())["n2000"] is False  # cheapest overall, but 9.1% serious failures exceeds 5%


def test_loosening_the_failure_limit_changes_the_winner():
    assert order({"max_failure": 0.10})[0] == ("n2000", True)


def test_cheap_but_unacceptable_never_wins():
    data = {"cheap": result(.10, .80, 1), "good": result(.95, .01, 1000)}
    assert order(data=data) == [("good", True), ("cheap", False)]


def test_no_winner_lists_the_closest_first_and_says_why():
    ranking = rank_strategies(TRIAL, SPECS, {"min_success": 1.0, "max_failure": 0.0} | {"min_success": 1.0001})
    assert not any(x["qualifies"] for x in ranking)
    assert ranking[0]["id"] == "n8000" and "below" in ranking[0]["reason"]


def test_limits_are_inclusive_and_close_calls_are_flagged():
    exact = rank_strategies({"a": result(0.80, 0.05, 1)}, SPECS)[0]
    assert exact["qualifies"] and exact["borderline"]
    assert not rank_strategies({"a": result(0.99, 0.001, 1)}, SPECS)[0]["borderline"]


def test_a_perfect_sample_cannot_settle_a_perfect_requirement():
    top = rank_strategies({"a": result(1.0, 0.0, 1)}, SPECS, {"min_success": 1.0, "max_failure": 0.0})[0]
    assert top["qualifies"] and top["borderline"]
    assert not rank_strategies({"a": result(1.0, 0.0, 1)}, SPECS)[0]["borderline"]  # far from 80% / 5%


def test_limits_flow_from_the_request_to_the_stored_winner(tmp_path):
    import time
    with TestClient(create_app(f"sqlite:///{tmp_path / 'r.db'}", workers=1)) as client:
        def finished(limits):
            body = {"scenario_id": "logistics.warehouse", "max_runs": 100, "limits": limits}
            eid = client.post("/api/experiments", json=body).json()["id"]
            for _ in range(200):
                e = client.get(f"/api/experiments/{eid}").json()
                if e["status"] not in ("queued", "running"):
                    return e
                time.sleep(0.1)
            raise AssertionError("timeout")

        lenient = finished({"min_success": 0, "max_failure": 1})
        assert lenient["best"]["acceptable"] and lenient["results"]["limits"]["max_failure"] == 1
        costs = {k: v["total_cost"]["mean"] for k, v in lenient["results"]["summaries"].items()}
        assert lenient["best"]["id"] == min(costs, key=costs.get) and "top_two" in lenient["results"]
        impossible = finished({"min_success": 1, "max_failure": 0})
        if not any(x["qualifies"] for x in impossible["results"]["ranking"]):
            assert impossible["best"] == {"id": None, "name": "No acceptable strategy", "acceptable": False,
                                          "success": None}
            assert "top_two" not in impossible["results"]
        assert client.post("/api/experiments", json={"scenario_id": "logistics.warehouse",
                                                     "limits": {"min_success": 80}}).status_code == 422

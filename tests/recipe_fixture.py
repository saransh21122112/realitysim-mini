"""A small hand-written recipe (a coffee counter) used to test the recipe engine without calling an AI."""
import copy

COFFEE = {
    "name": "Coffee Counter", "description": "Customers queue for coffee through one day.",
    "objective": "Serve quickly without overstaffing.", "keywords": ["coffee shop", "cafe"], "time_unit": "minutes",
    "steps": 240,
    "parameters": [
        {"key": "arrival_rate", "label": "Arrivals per minute", "value": 1.2, "minimum": 0, "maximum": 20, "role": "resource"},
        {"key": "per_barista", "label": "Drinks per barista per minute", "value": 0.6, "minimum": 0.05, "maximum": 5},
        {"key": "wage", "label": "Barista cost per minute", "value": 0.3, "minimum": 0, "maximum": 50},
        {"key": "wait_cost", "label": "Cost per queued customer minute", "value": 0.2, "minimum": 0, "maximum": 50},
        {"key": "budget", "label": "Budget", "value": 400, "minimum": 0, "maximum": 100000, "role": "constraint"}],
    "randoms": [{"key": "arrivals", "distribution": "poisson", "args": ["arrival_rate"]},
                {"key": "pace", "distribution": "lognormal", "args": ["1", "0.15"]}],
    "levers": [{"key": "baristas", "label": "Baristas", "default": 2}],
    "stocks": [{"key": "queue", "label": "Queue", "initial": "0", "change": "arrivals - served"}],
    "variables": [{"key": "served", "formula": "min(queue + arrivals, floor(baristas * per_barista * pace + 0.5))"},
                  {"key": "cost", "formula": "baristas * wage + queue * wait_cost"}],
    "metrics": [{"key": "total_cost", "label": "Total cost", "unit": "$", "direction": "min", "of": "cost", "aggregate": "sum", "role": "objective"},
                {"key": "peak_queue", "label": "Longest queue", "direction": "min", "of": "queue", "aggregate": "max"}],
    "strategies": [{"id": "two", "name": "Two baristas", "description": "Lean", "levers": {"baristas": 2}},
                   {"id": "three", "name": "Three baristas", "description": "Standard", "levers": {"baristas": 3},
                    "tunable": [{"lever": "baristas", "low": 1, "high": 6}]},
                   {"id": "four", "name": "Four baristas", "description": "Generous", "levers": {"baristas": 4}}],
    "changes": [{"id": "rush", "label": "Arrivals (x normal)", "target": "arrivals", "low": 0.2, "high": 4, "default": 2}],
    "gauges": [{"label": "Queue", "of": "queue", "maximum": "60", "high": 0.5}],
    "success": "total_cost <= budget and peak_queue <= 20", "failure": "peak_queue > 40",
    "assumptions": ["One drink type."], "limitations": ["Customers never leave the queue."],
}


def coffee(**changes):
    recipe = copy.deepcopy(COFFEE)
    recipe.update(changes)
    return recipe

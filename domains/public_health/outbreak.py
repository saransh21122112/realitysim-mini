"""Toy stochastic SIR outbreak. It has no map and no moving objects: the chamber shows it from gauges alone."""
import numpy as np
from pydantic import Field

from simulation_engine.base import (Conditions, Intervention, Knob, MetricSpec, Scenario, ScenarioParams,
                                    StrategySpec)


class Params(ScenarioParams):
    population: int = Field(10_000, ge=100, le=10_000_000, title="Population")
    initial_cases: int = Field(10, ge=1, le=10_000, title="Initial cases")
    days: int = Field(180, ge=30, le=730, title="Horizon (days)")
    contact_rate: float = Field(0.3, ge=0.01, le=2, title="Transmission rate per case per day")
    infectious_days: float = Field(7, ge=1, le=60, title="Mean infectious period (days)")
    severe_share: float = Field(0.05, ge=0, le=1, title="Share of cases needing a bed")
    beds: int = Field(60, ge=1, le=1_000_000, title="Beds available")
    case_cost: float = Field(200, ge=0, le=1e6, title="Cost per infection")
    overflow_cost: float = Field(2000, ge=0, le=1e7, title="Cost per bed-day over capacity")
    budget: float = Field(1_500_000, ge=0, le=1e11, title="Total cost budget")


class OutbreakScenario(Scenario):
    id = "public_health.outbreak"
    name = "Outbreak Response"
    description = "An infection spreads through a well-mixed population with limited beds."
    objective = "Keep bed demand within capacity at the lowest total cost."
    Params = Params
    time_unit = "days"
    order = 1
    example = "outbreak with a population of 20000 and 80 beds"
    keywords = ("outbreak", "epidemic", "infection")
    aliases = {"population": ("population of", "people"), "beds": ("beds",), "initial_cases": ("initial cases",),
               "days": ("days",), "budget": ("budget",)}
    constraints = ("budget",)
    preview = "bell"
    visuals = {"scenery": "none", "props": [
        {"type": "crowd", "label": "Population", "unit": "person", "total": "population", "offset": [-8, 4],
         "groups": [{"gauge": "Active cases", "label": "Infected now", "color": "#ff3b52"},
                    {"gauge": "Still susceptible", "label": "Not yet infected", "color": "#3d8bff"}],
         "rest": {"label": "Recovered or immune", "color": "#35e08a"}},
        {"type": "slots", "label": "Hospital beds", "unit": "bed", "gauge": "Bed demand", "capacity": "beds",
         "offset": [11, 4], "color": "#ffd60a"},
    ]}
    metrics = (
        MetricSpec("total_cost", "Total cost incl. overflow", "$", converge=True, role="objective"),
        MetricSpec("operating_cost", "Programme cost", "$", role="cost"),
        MetricSpec("attack_rate", "Share of population infected", "%", converge=True, role="service"),
        MetricSpec("peak_beds", "Peak bed demand", "beds"),
        MetricSpec("utilization", "Average bed utilisation (capped)", "%", "max", role="utilization"),
    )
    strategies = (
        StrategySpec("none", "No intervention", "Let the outbreak run."),
        StrategySpec("vaccinate", "Daily vaccination", "Immunise part of the population each day.",
                     {"daily_share": Knob(0.001, 0.02, 0.005, False, "Share vaccinated per day")}),
        StrategySpec("distance", "Triggered distancing", "Reduce contact while cases are high.",
                     {"trigger": Knob(0.002, 0.1, 0.01, False, "Active-case trigger share"),
                      "reduction": Knob(0.1, 0.8, 0.4, False, "Contact reduction")}),
    )
    interventions = (Intervention("transmission", "Transmission (x normal)", 0.2, 3, 1.5),)
    assumptions = [
        "A toy well-mixed SIR model for demonstrating the platform. NOT calibrated and not medical guidance.",
        "Daily new infections and recoveries use a normal approximation to binomial noise.",
        "Vaccination costs $25 per dose with immediate full protection; distancing costs $1 per person per active day.",
        "Success: no bed overflow and total cost within budget. Critical failure: demand above twice capacity.",
    ]

    def duration(self, params):
        return params.days

    def sample_environment(self, p, ctx, rng):
        return {"infect": rng.standard_normal(p.days).tolist(), "recover": rng.standard_normal(p.days).tolist(),
                "variation": rng.lognormal(0, 0.15)}

    def simulate(self, p, ctx, w, strategy_id, knobs, rec=None, events=()):
        cond = Conditions(events)

        def draw(n, prob, z):
            return float(np.clip(round(n * prob + z * np.sqrt(max(n * prob * (1 - prob), 0))), 0, n))

        infected = float(min(p.initial_cases, p.population))
        susceptible, total, peak, programme, overflow, bed_use = p.population - infected, infected, 0.0, 0.0, 0.0, 0.0
        for day in range(p.days):
            contact = p.contact_rate * w["variation"] * cond.value("transmission", day, 1.0)
            if strategy_id == "distance" and infected >= knobs["trigger"] * p.population:
                contact *= 1 - knobs["reduction"]
                programme += p.population
            if strategy_id == "vaccinate":
                doses = min(susceptible, knobs["daily_share"] * p.population)
                susceptible -= doses
                programme += 25 * doses
            new = draw(susceptible, 1 - np.exp(-contact * infected / p.population), w["infect"][day])
            gone = draw(infected, 1 - np.exp(-1 / p.infectious_days), w["recover"][day])
            susceptible -= new
            infected += new - gone
            total += new
            demand = infected * p.severe_share
            peak = max(peak, demand)
            overflow += max(0.0, demand - p.beds)
            bed_use += min(1.0, demand / p.beds)
            if rec:
                rec.gauge("Active cases", day, infected, p.population * 0.25, high=0.8)
                rec.gauge("Still susceptible", day, susceptible, p.population, high=None)
                rec.gauge("Bed demand", day, demand, 2 * p.beds, high=0.5)
                if demand > p.beds >= (infected - new + gone) * p.severe_share:
                    rec.event(day, "Bed capacity exceeded", None, "bad")
        cost = programme + total * p.case_cost + overflow * p.overflow_cost
        return {"total_cost": cost, "operating_cost": programme, "attack_rate": total / p.population,
                "peak_beds": peak, "utilization": bed_use / p.days,
                "success": float(overflow == 0 and cost <= p.budget), "failure": float(peak > 2 * p.beds)}

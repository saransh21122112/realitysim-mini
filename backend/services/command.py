"""Rule-based interpreter for typed simulation requests. Runs locally; it is NOT a language model.

All vocabulary comes from the scenarios themselves, so new topics get commands without changes here.
It reports what it understood, what it assumed and what it ignored, and never runs anything itself.
"""
import re

from pydantic import ValidationError

NUMBER = r"(\$?\d[\d,]*(?:\.\d+)?)"
NEGATION = re.compile(r"\b(no|without|not|remove|ignore)\b(?:\s+\w+){0,2}\s*$")


def _value(text: str) -> float:
    return float(text.replace("$", "").replace(",", ""))


def pick_scenario(text: str, scenarios: dict):
    scores = {sid: sum(len(k.split()) for k in s.keywords if re.search(rf"\b{re.escape(k)}", text))
              for sid, s in scenarios.items()}
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    if not ranked or ranked[0][1] == 0:
        return None, []
    alternatives = [sid for sid, score in ranked[1:] if score == ranked[0][1]]
    return scenarios[ranked[0][0]], alternatives


def interpret(text: str, scenarios: dict) -> dict:
    lowered = " ".join(text.lower().split())
    scenario, alternatives = pick_scenario(lowered, scenarios)
    if scenario is None:
        return {"understood": False, "scenario_id": None,
                "message": "I could not tell which kind of simulation you mean. Mention one of these.",
                "choices": [{"id": s.id, "name": s.name, "keywords": list(s.keywords[:3])}
                            for s in scenarios.values()]}
    schema = scenario.Params.model_json_schema()["properties"]
    params, given, notes, used = {}, [], [], []
    # longest aliases first so "orders per day" wins over "orders"
    pairs = sorted(((a, key) for key, names in scenario.aliases.items() for a in names), key=lambda p: -len(p[0]))
    for alias, key in pairs:
        if key in params:
            continue
        word = re.escape(alias)
        for pattern in (rf"{NUMBER}[\s-]+(?:delivery |new |customer )?{word}\b",
                        rf"\b{word}\s*(?:of|is|to|at|=|:)?\s*{NUMBER}"):
            match = next((m for m in re.finditer(pattern, lowered)
                          if not any(m.start(1) < e and s < m.end(1) for s, e in used)), None)
            if match:
                value = _value(match.group(1))
                params[key] = int(value) if schema[key].get("type") == "integer" else value
                given.append({"setting": key, "label": schema[key]["title"], "value": params[key]})
                used.append(match.span(1))
                break

    conditions, events_wanted = [], []
    for pattern, effect in scenario.phrases:
        match = re.search(pattern, lowered)
        if not match:
            continue
        if NEGATION.search(lowered[:match.start()]):
            notes.append(f"'{match.group(0)}' appears negated, so it was not applied.")
            continue
        for key, value in effect.get("params", {}).items():
            if key not in params:
                params[key] = value
                conditions.append({"phrase": match.group(0), "label": schema[key]["title"], "value": value})
        if "event" in effect:
            events_wanted.append((match.group(0), effect["event"]))

    explicit = {g["setting"] for g in given}
    assumed = []
    try:
        complete = scenario.Params(**params).model_dump()
        for key, (value, reason) in scenario.suggest(complete, explicit).items():
            params[key] = value
            assumed.append({"label": schema[key]["title"], "value": value, "reason": reason})
        complete = scenario.Params(**params).model_dump()
    except ValidationError as exc:
        return {"understood": False, "scenario_id": scenario.id,
                "message": "Some values are outside what this scenario supports: " + "; ".join(
                    f"{schema.get(str(e['loc'][0]) if e['loc'] else '', {}).get('title', 'settings')}: {e['msg']}"
                    for e in exc.errors()), "choices": []}
    duration = scenario.duration(scenario.Params(**complete))
    events = []
    for phrase, event in events_wanted:
        t = round(event["at"] * duration, 2)
        events.append({"t": t, "type": event["type"], "value": event["value"]})
        label = next(i.label for i in scenario.interventions if i.id == event["type"])
        conditions.append({"phrase": phrase, "label": f"{label}, from time {t:g} {scenario.time_unit}",
                           "value": event["value"]})
    ignored = [m.group(1) for m in re.finditer(NUMBER, lowered)
               if not any(m.start(1) < e and s < m.end(1) for s, e in used)]
    if ignored:
        notes.append(f"These numbers did not match a setting and were ignored: {', '.join(ignored)}.")
    if alternatives:
        notes.append("Also plausible: " + ", ".join(scenarios[a].name for a in alternatives) + ".")
    # Settings a user would most likely care about but did not specify
    missing = [{"label": schema[k]["title"], "value": complete[k]} for k in scenario.aliases
               if k not in params and complete.get(k) is not None]
    return {"understood": True, "scenario_id": scenario.id, "scenario_name": scenario.name,
            "domain": scenario.id.split(".")[0], "params": params, "events": events,
            "given": given, "conditions": conditions, "assumed": assumed, "defaults": missing, "notes": notes,
            "plan": f"Compare {len(scenario.strategies)} strategies. Objective: {scenario.objective}",
            "interpreter": "Local keyword rules (not a language model). Check the values before running."}

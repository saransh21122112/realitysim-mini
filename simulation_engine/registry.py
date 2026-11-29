"""Discovers every Scenario subclass under the `domains` package. Adding a topic = adding a folder."""
import importlib
import inspect
import json
import logging
import os
import pkgutil
import re
import uuid
from functools import lru_cache
from pathlib import Path

from .base import Scenario


@lru_cache(maxsize=1)
def _load() -> tuple[dict, dict]:
    root = importlib.import_module("domains")
    scenarios, domains = {}, {}
    for info in pkgutil.walk_packages(root.__path__, "domains."):
        module = importlib.import_module(info.name)
        if info.ispkg and info.name.count(".") == 1:
            domains[info.name.split(".")[1]] = getattr(module, "DOMAIN_NAME", info.name.split(".")[1])
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if issubclass(cls, Scenario) and cls is not Scenario and not inspect.isabstract(cls) \
                    and cls.__module__ == module.__name__:
                if cls.id in scenarios:
                    raise RuntimeError(f"Duplicate scenario id {cls.id}")
                scenarios[cls.id] = cls()
    return scenarios, domains


# Approved recipes live as JSON files, so worker processes can load them by id.
RECIPE_DOMAIN = "ai"


def recipe_dir() -> Path:
    return Path(os.environ.get("RECIPE_DIR") or Path(__file__).resolve().parents[1] / "data" / "recipes")


@lru_cache(maxsize=64)
def _recipe_scenario(path: str) -> Scenario:
    from .recipe import Recipe, RecipeScenario
    file = Path(path)
    return RecipeScenario(Recipe.model_validate_json(file.read_text()), f"{RECIPE_DOMAIN}.{file.stem}")


def save_recipe(recipe) -> str:
    """Recipes are immutable once saved: saved experiments must keep meaning the same model."""
    from .recipe import RecipeScenario, slug
    name = f"{slug(recipe.name)}_{uuid.uuid4().hex[:6]}"
    scenario_id = f"{RECIPE_DOMAIN}.{name}"
    RecipeScenario(recipe, scenario_id)  # never store something that does not compile
    recipe_dir().mkdir(parents=True, exist_ok=True)
    (recipe_dir() / f"{name}.json").write_text(json.dumps(recipe.model_dump(), indent=1))
    return scenario_id


def _recipes() -> dict[str, Scenario]:
    found = {}
    for file in sorted(recipe_dir().glob("*.json")) if recipe_dir().is_dir() else []:
        try:
            scenario = _recipe_scenario(str(file))
            found[scenario.id] = scenario
        except ValueError as exc:  # a hand-edited or outdated file must not take the app down
            logging.getLogger("realitysim").warning("ignoring recipe %s: %s", file.name, exc)
    return found


def all_scenarios() -> dict[str, Scenario]:
    return {**_load()[0], **_recipes()}


def all_domains() -> dict[str, str]:
    domains = dict(_load()[1])
    if _recipes():
        domains[RECIPE_DOMAIN] = "AI-designed models"
    return domains


def get_scenario(scenario_id: str) -> Scenario:
    if scenario_id in _load()[0]:
        return _load()[0][scenario_id]
    match = re.fullmatch(rf"{RECIPE_DOMAIN}\.([a-z0-9_]{{1,60}})", scenario_id)
    if match and (file := recipe_dir() / f"{match.group(1)}.json").is_file():
        return _recipe_scenario(str(file))
    raise ValueError(f"Unknown scenario '{scenario_id}'")

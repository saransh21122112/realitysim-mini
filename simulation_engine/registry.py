"""Discovers every Scenario subclass under the `domains` package. Adding a topic = adding a folder."""
import importlib
import inspect
import pkgutil
from functools import lru_cache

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


def all_scenarios() -> dict[str, Scenario]:
    return _load()[0]


def all_domains() -> dict[str, str]:
    return _load()[1]


def get_scenario(scenario_id: str) -> Scenario:
    try:
        return all_scenarios()[scenario_id]
    except KeyError:
        raise ValueError(f"Unknown scenario '{scenario_id}'") from None

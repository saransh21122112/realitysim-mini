from simulation_engine import registry
from simulation_engine.base import PREVIEWS


def test_every_built_in_topic_declares_a_known_preview_and_the_catalog_carries_it():
    for scenario in registry.all_scenarios().values():
        if getattr(scenario, "ai", False) or scenario.id.startswith("ai."):
            continue  # AI-designed topics get the neutral glyph
        assert scenario.preview in PREVIEWS, scenario.id
        assert scenario.describe()["preview"] == scenario.preview

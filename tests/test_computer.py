"""The Computer with a fake AI: no network and no model calls."""
import threading

import pytest
from fastapi.testclient import TestClient

from backend.llm.providers import ClaudeCode, ProviderError, Reply
from backend.main import create_app
from backend.services.computer import Action, Computer, build_context, check_action


class Fake:
    web, name = True, "fake"

    def __init__(self, data):
        self.data, self.options, self.seen = data, {"model": "m"}, {}

    def unavailable(self):
        return None

    def complete(self, system, prompt, schema, progress, cancel):
        self.seen.update(system=system, prompt=prompt, schema=schema, options=dict(self.options))
        return Reply(self.data, model="fake-1")


ROUTING = "logistics.routing"


@pytest.mark.parametrize("action,ok", [
    ({"type": "set_inputs", "values": [{"key": "vehicles", "value": 9}]}, True),
    ({"type": "set_inputs", "values": [{"key": "vehicles", "value": -1}]}, False),
    ({"type": "set_inputs", "values": [{"key": "deadline_hours", "value": 14}, {"key": "max_shift_hours", "value": 6}]}, False),
    ({"type": "set_inputs", "values": [{"key": "__class__", "value": 1}]}, False),
    ({"type": "set_inputs"}, False),
    ({"type": "apply_change", "id": "traffic", "value": 3}, True),
    ({"type": "apply_change", "id": "traffic", "value": 99}, False),
    ({"type": "set_strategy", "id": "savings"}, True),
    ({"type": "set_strategy", "id": "nope"}, False),
    ({"type": "switch_scenario", "id": "logistics.fleet"}, True),
    ({"type": "switch_scenario", "id": "ai.../../x"}, False),
    ({"type": "speed", "value": 100}, False),
    ({"type": "run_experiments", "value": 10_000_000}, False),
    ({"type": "design_model", "text": "short"}, False),
    ({"type": "theme", "id": "light"}, True),
])
def test_every_proposed_action_is_checked(action, ok):
    assert (check_action(Action(**action), ROUTING) is None) == ok


def test_the_model_cannot_invent_actions_or_approve_itself():
    for bad in ({"type": "delete_everything"}, {"type": "run_experiments", "confirmed": True}):
        computer = Computer(lambda: Fake({"say": "ok", "actions": [bad]}))
        with pytest.raises(ProviderError):
            computer.turn("hi", [], {}, ROUTING)


def test_turn_returns_valid_actions_reports_rejected_ones_and_uses_no_web():
    fake = Fake({"say": "I propose this.", "actions": [{"type": "apply_change", "id": "traffic", "value": 3},
                                                     {"type": "apply_change", "id": "traffic", "value": 500}]})
    out = Computer(lambda: fake).turn("more traffic", [{"role": "user", "text": "hello"}],
                                      build_context(ROUTING, {"vehicles": 7}, {"time": 1}, None), ROUTING)
    assert [a["value"] for a in out["actions"]] == [3] and len(out["rejected"]) == 1
    assert fake.seen["options"]["allow_web"] is False
    assert '"vehicles"' in fake.seen["prompt"] and "User: more traffic" in fake.seen["prompt"]
    assert "cannot predict whether any vaccine" in fake.seen["system"]


def test_chat_command_has_no_tools():
    command = ClaudeCode({"model": "m", "allow_web": False, "allow_page_fetch": True}).command("s", {})
    assert command[command.index("--tools") + 1] == "" and "--allowedTools" not in command
    assert "--restricted" in command and "--safe-mode" in command


def test_one_turn_at_a_time():
    gate, release = threading.Event(), threading.Event()

    class Slow(Fake):
        def complete(self, *args):
            gate.set()
            release.wait(5)
            return super().complete(*args)

    computer = Computer(lambda: Slow({"say": "done"}))
    thread = threading.Thread(target=computer.turn, args=("a", [], {}, None))
    thread.start()
    gate.wait(5)
    with pytest.raises(RuntimeError):
        computer.turn("b", [], {}, None)
    release.set()
    thread.join()


def test_chat_endpoint_reads_results_from_storage_and_changes_nothing(tmp_path):
    fake = Fake({"say": "Run it?", "actions": [{"type": "run_experiments", "value": 500}]})
    with TestClient(create_app(f"sqlite:///{tmp_path / 'c.db'}", workers=1)) as client:
        client.app.state.computer = Computer(lambda: fake)
        r = client.post("/api/ai/chat", json={"message": "run it", "scenario_id": ROUTING, "experiment_id": "forged"})
        assert r.status_code == 200 and r.json()["actions"][0]["type"] == "run_experiments"
        assert "latest_experiment" not in fake.seen["prompt"]
        assert client.get("/api/experiments").json() == []  # proposing is not doing
        assert client.post("/api/ai/chat", json={"message": "x"}, headers={"origin": "https://evil.example"}).status_code == 403
        assert client.post("/api/ai/chat", json={"message": "x" * 5000}).status_code == 422

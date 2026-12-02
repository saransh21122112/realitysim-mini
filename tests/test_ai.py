"""AI layer, tested with a fake provider: no network and no model calls."""
import json
import threading
import time

import pytest
from fastapi.testclient import TestClient
from recipe_fixture import coffee

from backend.llm.providers import ClaudeCode, ProviderError, Reply, get_provider, load_config
from backend.main import create_app
from backend.services.designer import Designer, build_draft


class Fake:
    web, name, options = True, "fake", {}

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def unavailable(self):
        return None

    def complete(self, system, prompt, schema, progress, cancel):
        self.prompts.append(prompt)
        data, urls = self.replies.pop(0)
        return Reply(data, set(urls), searches=len(urls), model="fake-1")


def cited(url):
    recipe = coffee()
    recipe["parameters"][0].update(basis="cited", source={"url": url, "title": "t", "note": "n"})
    return recipe


def draft(*replies):
    return build_draft("a coffee shop queue", Fake(*replies), lambda _: None, threading.Event())


def test_citations_survive_only_if_the_page_was_really_retrieved():
    kept = draft((cited("https://example.org/data"), ["http://www.example.org/data/"]))
    assert kept["recipe"]["parameters"][0]["basis"] == "cited"
    faked = draft((cited("https://invented.example/stats"), ["https://example.org/data"]))
    first = faked["recipe"]["parameters"][0]
    assert first["basis"] == "estimate" and first["source"] is None
    assert any("never retrieved" in w for w in faked["warnings"])


def test_a_claim_of_citation_without_a_source_is_downgraded_and_no_search_is_flagged():
    recipe = coffee()
    recipe["parameters"][0]["basis"] = "cited"
    out = draft((recipe, []))
    assert out["recipe"]["parameters"][0]["basis"] == "estimate"
    assert any("No web search" in w for w in out["warnings"])


def test_medical_topics_always_carry_a_not_evidence_warning():
    out = build_draft("will this viral vaccine work in rats and humans", Fake((coffee(), [])), lambda _: None,
                      threading.Event())
    assert any("not medical evidence" in w for w in out["warnings"])
    assert not any("not medical evidence" in w for w in draft((coffee(), []))["warnings"])


def test_invalid_recipe_gets_one_repair_then_fails():
    provider = Fake((coffee(success="import_os()"), []), (coffee(), []))
    build_draft("a coffee shop queue", provider, lambda _: None, threading.Event())
    assert "rejected" in provider.prompts[1]
    with pytest.raises(ProviderError, match="twice"):
        draft((coffee(success="x[0]"), []), ({"name": "?"}, []))


def test_recipe_schema_patterns_are_valid_javascript_unicode_regexes():
    """The claude command checks the schema with JavaScript, which is stricter about escapes than Python."""
    import shutil
    import subprocess
    from simulation_engine.recipe import Recipe
    if not shutil.which("node"):
        pytest.skip("node not installed")
    found = []

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get("pattern"), str):
                found.append(node["pattern"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(Recipe.model_json_schema())
    assert found
    script = "for (const p of JSON.parse(process.argv[1])) new RegExp(p, 'u')"
    subprocess.run(["node", "-e", script, json.dumps(found)], check=True, capture_output=True)


def test_claude_code_command_is_locked_down():
    command = ClaudeCode({"model": "m"}).command("sys", {})
    for flag in ("--restricted", "--safe-mode", "--strict-mcp-config", "--no-session-persistence"):
        assert flag in command
    assert command[command.index("--tools") + 1] == "WebSearch"
    assert command[command.index("--permission-prompts") + 1] == "none"
    assert not any("dangerously" in part or "Bash" in part for part in command)
    assert ClaudeCode({"allow_page_fetch": True}).command("s", {}).count("WebSearch,WebFetch") == 2


def test_only_web_tool_results_count_as_seen_pages():
    reply, calls = Reply({}), set()
    read = lambda content: ClaudeCode._read({"type": "x", "message": {"content": content}}, reply, calls, lambda _: None)
    read([{"type": "text", "text": "see https://made-up.example/a"},
          {"type": "tool_use", "id": "1", "name": "WebSearch", "input": {"query": "q"}},
          {"type": "tool_use", "id": "2", "name": "StructuredOutput", "input": {"url": "https://made-up.example/b"}}])
    read([{"type": "tool_result", "tool_use_id": "1", "content": "Links: https://real.example/page"},
          {"type": "tool_result", "tool_use_id": "2", "content": "https://made-up.example/c"}])
    assert reply.seen_urls == {"https://real.example/page"} and reply.searches == 1


def test_every_configured_provider_loads_and_missing_setup_is_explained(monkeypatch):
    config = load_config()
    for name in config["providers"]:
        provider = get_provider({**config, "provider": name})
        assert provider.unavailable() is None or isinstance(provider.unavailable(), str)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert get_provider({**config, "provider": "openai"}).unavailable()
    assert not any("sk-" in json.dumps(v) for v in config["providers"].values())


def test_design_review_approve_and_run(tmp_path, monkeypatch):
    monkeypatch.setenv("RECIPE_DIR", str(tmp_path / "recipes"))
    with TestClient(create_app(f"sqlite:///{tmp_path / 'a.db'}", workers=1)) as client:
        client.app.state.designer = Designer(lambda: Fake((cited("https://example.org/d"), ["https://example.org/d"])))
        job = client.post("/api/ai/design", json={"description": "a coffee shop queue"}).json()["id"]
        for _ in range(100):
            body = client.get(f"/api/ai/design/{job}").json()
            if body["status"] != "working":
                break
            time.sleep(0.1)
        assert body["status"] == "ready", body
        before = len(client.get("/api/scenarios").json()["scenarios"])  # a draft is not runnable
        assert client.post(f"/api/ai/design/{job}/approve", json={"values": {"nope": 1}}).status_code == 422
        sid = client.post(f"/api/ai/design/{job}/approve", json={"values": {"arrival_rate": 2.5}}).json()["scenario_id"]
        entry = client.get("/api/audit").json()[0]  # approval is a human decision, so it is on the record
        assert entry["action"] == "model.approved" and entry["subject_id"] == sid and entry["detail"] == {"edited_inputs": ["arrival_rate"]}
        catalog = client.get("/api/scenarios").json()
        assert len(catalog["scenarios"]) == before + 1 and catalog["domains"]["ai"]
        mine = next(s for s in catalog["scenarios"] if s["id"] == sid)
        assert mine["ai"] and mine["inputs"][0]["basis"] == "user" and mine["inputs"][0]["source"] is None
        eid = client.post("/api/experiments", json={"scenario_id": sid, "max_runs": 200}).json()["id"]
        for _ in range(300):  # runs in a separate worker process, which must be able to load the recipe
            e = client.get(f"/api/experiments/{eid}").json()
            if e["status"] not in ("queued", "running"):
                break
            time.sleep(0.2)
        assert e["status"] == "not_converged", e["error"]
        assert client.get(f"/api/experiments/{eid}/trace", params={"strategy": "two"}).json()["gauges"]
        assert client.post("/api/ai/design", json={"description": "a coffee shop queue"},
                           headers={"origin": "https://evil.example"}).status_code == 403

"""Interchangeable AI connections. Each returns the model's JSON plus the web addresses it actually retrieved.

Settings come from config/llm.json (falls back to llm.example.json). API keys are read from environment
variables only and are never stored in the project.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

import httpx

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
URL = re.compile(r"https?://[^\s\"'<>)\]}\\]+")


class ProviderError(RuntimeError):
    pass


@dataclass
class Reply:
    data: dict
    seen_urls: set = field(default_factory=set)
    searches: int = 0
    model: str = ""


def load_config() -> dict:
    path = Path(os.environ.get("LLM_CONFIG") or CONFIG_DIR / "llm.json")
    if not path.is_file():
        path = CONFIG_DIR / "llm.example.json"
    config = json.loads(path.read_text())
    if override := os.environ.get("LLM_PROVIDER"):
        config["provider"] = override
    return config


class ClaudeCode:
    """The locally installed `claude` command, using its existing sign-in. For personal local use.

    Locked down: only web search (and page fetch if enabled); no shell, file, MCP, plugin, memory or settings access.
    """
    web = True

    def __init__(self, options: dict):
        self.options = options
        self.binary = shutil.which("claude")

    def unavailable(self) -> str | None:
        return None if self.binary else "The 'claude' command is not installed. See config/llm.example.json."

    def command(self, system: str, schema: dict) -> list[str]:
        tools = "WebSearch,WebFetch" if self.options.get("allow_page_fetch") else "WebSearch"
        if not self.options.get("allow_web", True):
            tools = ""  # chat turns get no tools at all
        command = [self.binary or "claude", "-p", "--restricted", "--safe-mode", "--strict-mcp-config",
                   "--tools", tools, *(["--allowedTools", tools] if tools else []), "--permission-prompts", "none",
                   "--no-session-persistence", "--system-prompt", system, "--json-schema", json.dumps(schema),
                   "--output-format", "stream-json", "--verbose"]
        if self.options.get("model"):
            command += ["--model", self.options["model"]]
        if self.options.get("effort"):
            command += ["--effort", self.options["effort"]]
        return command

    def complete(self, system: str, prompt: str, schema: dict, progress, cancel: threading.Event) -> Reply:
        # a clean environment so a surrounding Claude Code session cannot leak into the child
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
        reply, web_calls, outcome = Reply({}), set(), None
        with tempfile.TemporaryDirectory(prefix="realitysim-ai-") as empty, tempfile.TemporaryFile("w+") as errors:
            process = subprocess.Popen(self.command(system, schema), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=errors, text=True, cwd=empty, env=env)
            timed_out = threading.Event()

            def watchdog():
                if not cancel.wait(float(self.options.get("timeout_s", 600))):
                    timed_out.set()
                if process.poll() is None:
                    process.kill()

            finished = threading.Event()
            threading.Thread(target=watchdog, daemon=True).start()
            try:
                process.stdin.write(prompt)
                process.stdin.close()
                for line in process.stdout:
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if event.get("type") == "result":
                        outcome = event
                    self._read(event, reply, web_calls, progress)
                process.wait(timeout=30)
            finally:
                finished.set()
                if process.poll() is None:
                    process.kill()
            errors.seek(0)
            stderr = errors.read()[-800:]
        if timed_out.is_set():
            raise ProviderError("Claude took too long and was stopped.")
        if cancel.is_set():
            raise ProviderError("Cancelled.")
        if not outcome or outcome.get("subtype") != "success" or outcome.get("is_error"):
            detail = (outcome or {}).get("result") or stderr or "no result returned"
            raise ProviderError(f"Claude Code failed: {str(detail)[:500]}")
        if not isinstance(outcome.get("structured_output"), dict):
            raise ProviderError("Claude did not return a structured recipe.")
        reply.data = outcome["structured_output"]
        return reply

    @staticmethod
    def _read(event, reply, web_calls, progress):
        if event.get("type") == "system" and event.get("subtype") == "init":
            reply.model = event.get("model", "")
        content = (event.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else []:
            if block.get("type") == "tool_use" and block.get("name") in ("WebSearch", "WebFetch"):
                web_calls.add(block["id"])
                wanted = block.get("input", {})
                if block["name"] == "WebSearch":
                    reply.searches += 1
                    progress(f"Searching: {wanted.get('query', '')[:120]}")
                else:
                    progress(f"Reading: {wanted.get('url', '')[:120]}")
            # only addresses that came back from a web tool count as "seen"; the model's own text does not
            if block.get("type") == "tool_result" and block.get("tool_use_id") in web_calls \
                    and not block.get("is_error"):
                reply.seen_urls.update(URL.findall(json.dumps(block.get("content"))))


class ClaudeAPI:
    """Official Anthropic SDK with the server-side web search tool. Needs `pip install anthropic` and a key."""
    web = True

    def __init__(self, options: dict):
        self.options = options

    def unavailable(self) -> str | None:
        try:
            import anthropic  # noqa: F401
        except ImportError:
            return "Install the SDK: uv pip install anthropic"
        name = self.options.get("api_key_env", "ANTHROPIC_API_KEY")
        return None if os.environ.get(name) else f"Set the {name} environment variable."

    def complete(self, system, prompt, schema, progress, cancel) -> Reply:
        import anthropic
        client = anthropic.Anthropic(api_key=os.environ[self.options.get("api_key_env", "ANTHROPIC_API_KEY")])
        model = self.options.get("model") or "claude-opus-5-5"
        tools = [{"name": "submit_recipe", "description": "Submit your finished structured answer.",
                  "input_schema": schema}]
        if self.options.get("allow_web", True):
            tools.insert(0, {"type": "web_search_20260209", "name": "web_search",
                             "max_uses": int(self.options.get("max_searches", 8))})
        messages = [{"role": "user", "content": prompt + "\n\nWhen you are ready, call submit_recipe once with your answer."}]
        reply = Reply({}, model=model)
        for _ in range(6):  # server tools may pause a long turn; resume it
            try:
                with client.beta.messages.stream(
                        model=model, max_tokens=64000, system=system, messages=messages, tools=tools,
                        thinking={"type": "adaptive"}, output_config={"effort": self.options.get("effort", "high")},
                        betas=["server-side-fallback-2026-07-01"], fallbacks="default") as stream:
                    response = stream.get_final_message()
            except anthropic.AuthenticationError:
                raise ProviderError("The Claude API key was rejected.") from None
            except anthropic.RateLimitError:
                raise ProviderError("Claude API rate limit reached. Try again shortly.") from None
            except anthropic.APIStatusError as exc:
                raise ProviderError(f"Claude API error {exc.status_code}: {exc.message}") from None
            except anthropic.APIConnectionError:
                raise ProviderError("Could not reach the Claude API.") from None
            if cancel.is_set():
                raise ProviderError("Cancelled.")
            if response.stop_reason == "refusal":
                raise ProviderError("Claude declined this request.")
            for block in response.content:
                if block.type == "web_search_tool_result" and isinstance(block.content, list):
                    reply.searches += 1
                    reply.seen_urls.update(result.url for result in block.content)
                    progress(f"Searched the web ({reply.searches})")
                if block.type == "tool_use" and block.name == "submit_recipe":
                    if response.stop_reason == "max_tokens":
                        raise ProviderError("The recipe was cut off before it finished.")
                    reply.data = block.input
                    return reply
            if response.stop_reason != "pause_turn":
                break
            messages = [messages[0], {"role": "assistant", "content": response.content}]
        raise ProviderError("Claude did not submit a recipe.")


class OpenAICompatible:
    """Any chat-completions endpoint (OpenAI, Gemini, Grok, a local model). No web research through this route."""
    web = False

    def __init__(self, options: dict):
        self.options = options

    def unavailable(self) -> str | None:
        if not self.options.get("model"):
            return "Set a model name for this provider in config/llm.json."
        name = self.options.get("api_key_env")
        return None if not name or os.environ.get(name) else f"Set the {name} environment variable."

    def complete(self, system, prompt, schema, progress, cancel) -> Reply:
        name = self.options.get("api_key_env")
        headers = {"Authorization": f"Bearer {os.environ[name]}"} if name else {}
        progress("Asking the model (this connection cannot search the web)")
        try:
            response = httpx.post(
                self.options["base_url"].rstrip("/") + "/chat/completions", headers=headers,
                timeout=float(self.options.get("timeout_s", 300)),
                json={"model": self.options["model"], "response_format": {"type": "json_object"}, "messages": [
                    {"role": "system", "content": f"{system}\nReply with JSON only, matching this JSON Schema:\n"
                                                  f"{json.dumps(schema)}"},
                    {"role": "user", "content": prompt}]})
            response.raise_for_status()
            data = json.loads(response.json()["choices"][0]["message"]["content"])
        except httpx.HTTPStatusError as exc:
            raise ProviderError(f"Provider returned HTTP {exc.response.status_code}.") from None
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise ProviderError(f"Provider reply could not be used ({type(exc).__name__}).") from None
        return Reply(data, model=self.options["model"])


TYPES = {"claude_code": ClaudeCode, "anthropic": ClaudeAPI, "openai_compatible": OpenAICompatible}


def get_provider(config: dict | None = None):
    config = config or load_config()
    name = config["provider"]
    options = config["providers"].get(name)
    if not options or options.get("type") not in TYPES:
        raise ProviderError(f"Provider '{name}' is not configured correctly.")
    provider = TYPES[options["type"]](options)
    provider.name = name
    return provider

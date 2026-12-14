"""One draft from Claude. The class proxy drops structured-output settings, so the draft comes back as a strict tool call."""
from __future__ import annotations

import json
from pathlib import Path

PROMPTS = Path(__file__).with_name("prompts")
_TEXT = {"type": "string"}
SUBMIT = {
    "name": "submit_post",
    "description": "Submit the post for checking and queueing.",
    "strict": True,
    "input_schema": {
        "type": "object", "additionalProperties": False, "required": ["stories", "post_text", "footnotes"],
        "properties": {
            "stories": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["id", "why"],
                                                   "properties": {"id": _TEXT, "why": _TEXT}}},
            "post_text": _TEXT,
            "footnotes": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                     "required": ["id", "stat", "value"],
                                                     "properties": {"id": _TEXT, "stat": _TEXT, "value": _TEXT}}},
        },
    },
}


class NoDraft(RuntimeError):
    """The model did not call submit_post (refusal, cut off, or plain text)."""


def system_prompt(version: str) -> str:
    return (PROMPTS / version / "system.md").read_text()


def request_text(version: str, series: str, platform: str, limit: int, candidates: list[dict], note: str = "") -> str:
    brief = json.loads((PROMPTS / version / "series.json").read_text())[series]
    return (f"{brief}\nPlatform: {platform}. Character limit: {limit}.\n{note}\nFinalists:\n"
            + "\n".join(json.dumps({k: v for k, v in c.items() if v is not None}) for c in candidates))


class Drafter:
    def __init__(self, client, model: str, system: str, max_tokens: int):
        self.client, self.model, self.system, self.max_tokens = client, model, system, max_tokens
        self.messages: list = []
        self.tokens_in = self.tokens_out = 0

    def _ask(self) -> tuple[str, dict]:
        with self.client.messages.stream(model=self.model, max_tokens=self.max_tokens, system=self.system, tools=[SUBMIT],
                                         tool_choice={"type": "auto"}, messages=self.messages) as stream:
            reply = stream.get_final_message()
        u = reply.usage
        self.tokens_in += u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
        self.tokens_out += u.output_tokens
        self.messages.append({"role": "assistant", "content": reply.content})
        call = next((b for b in reply.content if b.type == "tool_use" and b.name == "submit_post"), None)
        if reply.stop_reason in ("refusal", "max_tokens") or call is None:
            raise NoDraft(f"no submit_post call (stop_reason {reply.stop_reason})")
        draft = call.input
        if not isinstance(draft, dict) or not {"stories", "post_text", "footnotes"} <= set(draft):
            raise NoDraft("submit_post input did not match its schema")
        self._call_id = call.id
        return draft

    def first(self, request: str) -> dict:
        self.messages = [{"role": "user", "content": request}]
        return self._ask()

    def redraft(self, reasons: list[str]) -> dict:
        self.messages.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": self._call_id, "is_error": True,
                              "content": "Rejected. Fix every point and call submit_post again:\n- " + "\n- ".join(reasons)}]})
        return self._ask()

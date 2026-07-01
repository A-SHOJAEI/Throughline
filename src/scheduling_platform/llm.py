# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Self-hosted LLM serving client (ADR 0009): an OpenAI-compatible vLLM endpoint exposed as the injectable
`llm(prompt, tools) -> CopilotDraft` the gated orchestration expects. Key-free OSS default
(Qwen3.6-35B-A3B-AWQ); env-configured. The request shape + response parser are unit-tested with an injected
transport (no live server); the live call + the nightly Qwen-vs-Gemma A/B run on the GPU/serving lane.
"""
from __future__ import annotations

import json
import os

from . import agent

DEFAULT_MODEL = "Qwen3.6-35B-A3B-AWQ"          # MoE, strong tool-calling, fits a 24GB GPU (AWQ 4-bit)


def _default_transport(url, payload, headers=None):  # pragma: no cover - exercised on the serving lane
    import urllib.request

    if not str(url).startswith(("http://", "https://")):         # refuse file:// and other schemes (B310)
        raise ValueError(f"vLLM endpoint must be an http(s) URL, got: {url!r}")
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    # scheme is asserted http(s) above; the endpoint is the operator-configured vLLM server.
    with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310  # nosec B310
        return json.loads(resp.read().decode("utf-8"))


def _parse_edit(d: dict):
    """Map one structured edit dict → an authoring op (None if unknown/malformed — the validator gate is
    the safety net regardless)."""
    from . import authoring

    table = {
        "add_activity": authoring.AddActivity, "modify_duration": authoring.ModifyDuration,
        "add_relationship": authoring.AddRelationship, "remove_relationship": authoring.RemoveRelationship,
        "retype_relationship": authoring.RetypeRelationship, "set_constraint": authoring.SetConstraint,
    }
    op = d.get("op")
    cls = table.get(op) if isinstance(op, str) else None        # a hostile op may be an unhashable list/dict
    if cls is None:
        return None
    try:
        return cls(**{k: v for k, v in d.items() if k != "op"})
    except TypeError:
        return None


def _parse(content: str):
    """Parse a model response into a CopilotDraft, degrading on hostile/malformed output (non-JSON →
    an empty draft; malformed claims/edits dropped) rather than crashing the turn. The faithfulness +
    authoring gates remain the safety net regardless."""
    from . import copilot

    try:
        obj = json.loads(content)
    except (ValueError, TypeError, RecursionError):
        # non-structured output, a too-large int literal (ValueError), or pathological nesting
        # (RecursionError) → surface nothing. JSONDecodeError is a ValueError subclass.
        return copilot.CopilotDraft(answer="")
    if not isinstance(obj, dict):
        return copilot.CopilotDraft(answer="")

    def _aslist(v):                                          # a hostile model may send a non-list here
        return v if isinstance(v, list) else []

    claims = tuple(
        agent.Claim(fact_key=c["fact_key"], value=c["value"], citation_id=c["citation_id"])
        for c in _aslist(obj.get("claims"))
        if isinstance(c, dict) and {"fact_key", "value", "citation_id"} <= c.keys())
    edits = tuple(e for d in _aslist(obj.get("proposed_edits"))
                  if isinstance(d, dict) and (e := _parse_edit(d)) is not None)
    answer = obj.get("answer") or ""
    return copilot.CopilotDraft(answer=answer if isinstance(answer, str) else "", claims=claims,
                                proposed_edits=edits, proposed_writes=tuple(_aslist(obj.get("proposed_writes"))))


def _system(tools) -> str:
    names = ", ".join(t.name for t in tools)
    return ("You are a construction-scheduling copilot. You may only READ and PROPOSE — you cannot write the "
            f"schedule. Tools: {names}. Respond as JSON: {{\"answer\": str, \"claims\": "
            "[{\"fact_key\": str, \"value\": number, \"citation_id\": str}], \"proposed_edits\": [], "
            "\"proposed_writes\": []}. Every number must be a supplied engine fact carrying a resolving citation.")


def vllm_client(*, model=None, base_url=None, transport=None, api_key=None):
    """Build the injectable `llm(prompt, tools) -> CopilotDraft` backed by a vLLM OpenAI-compatible endpoint."""
    model = model or os.environ.get("TL_LLM_MODEL", DEFAULT_MODEL)
    base_url = (base_url or os.environ.get("TL_LLM_BASE_URL", "http://localhost:8000/v1")).rstrip("/")
    transport = transport or _default_transport
    api_key = api_key or os.environ.get("TL_LLM_API_KEY")

    def _llm(prompt, tools):
        payload = {"model": model, "temperature": 0,
                   "messages": [{"role": "system", "content": _system(tools)},
                                {"role": "user", "content": prompt}]}
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else None
        resp = transport(base_url + "/chat/completions", payload, headers)
        return _parse(resp["choices"][0]["message"]["content"])

    return _llm

"""One way for every agent to ask a model for a typed answer.

Providers, chosen with PROSTASIA_PROVIDER:
  stub        deterministic, offline, free; each agent supplies its own stub function
  noisy       the stub with seeded, realistic mistakes (typos, missed dates, wrong urgency), so
              evals have something to find without spending anything
  anthropic   Claude through the Anthropic SDK (ANTHROPIC_API_KEY); default model claude-haiku-5-5
  openrouter  any OpenRouter model (OPENROUTER_API_KEY); MODEL_NAME=openrouter/free is the free route
  bedrock     Claude on Amazon Bedrock (AWS credentials), used by the AgentCore runtime in Week 3

The model is always forced to answer through a single tool whose input schema is the
Pydantic model's JSON schema, and the answer is validated before anyone sees it.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError
from tenacity import retry, stop_after_attempt, wait_exponential

load_dotenv(override=False)

DEFAULT_MODELS = {
    "anthropic": "claude-haiku-5-5",
    "openrouter": "openrouter/free",
    "bedrock": "eu.anthropic.claude-haiku-5-5",
    "stub": "stub",
    "noisy": "stub",
}
# Illustrative prices in USD per million tokens (input, output). Check your provider's page.
PRICES = {
    "claude-haiku-5-5": (1.0, 5.0),
    "claude-sonnet-5-5": (3.0, 15.0),
    "claude-opus-5-5": (15.0, 75.0),
    "openrouter/free": (0.0, 0.0),
    "stub": (0.0, 0.0),
}


@dataclass
class Usage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    by_agent: dict = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add(self, agent: str, model: str, inp: int, out: int) -> None:
        pin, pout = PRICES.get(model, (0.0, 0.0))
        cost = (inp * pin + out * pout) / 1_000_000
        with self._lock:
            self.calls += 1
            self.input_tokens += inp
            self.output_tokens += out
            self.cost_usd += cost
            a = self.by_agent.setdefault(agent, {"calls": 0, "input": 0, "output": 0, "cost": 0.0})
            a["calls"] += 1
            a["input"] += inp
            a["output"] += out
            a["cost"] += cost


USAGE = Usage()


def provider() -> str:
    return os.getenv("PROSTASIA_PROVIDER", "stub").lower()


def model_name() -> str:
    return os.getenv("MODEL_NAME") or DEFAULT_MODELS.get(provider(), "stub")


def _tool_for(schema: type[BaseModel]) -> dict:
    return {
        "name": "respond",
        "description": f"Return the answer as a {schema.__name__}.",
        "input_schema": schema.model_json_schema(),
    }


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
def _anthropic[T: BaseModel](system: str, user: str, schema: type[T], agent: str) -> T:
    import anthropic

    client = anthropic.Anthropic()
    model = model_name()
    resp = client.messages.create(
        model=model,
        max_tokens=2000,
        system=system,
        tools=[_tool_for(schema)],
        tool_choice={"type": "tool", "name": "respond"},
        messages=[{"role": "user", "content": user}],
    )
    USAGE.add(agent, model, resp.usage.input_tokens, resp.usage.output_tokens)
    block = next(b for b in resp.content if b.type == "tool_use")
    return schema.model_validate(block.input)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
def _openrouter[T: BaseModel](system: str, user: str, schema: type[T], agent: str) -> T:
    from openai import OpenAI

    client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"])
    model = model_name()
    tool = {"type": "function", "function": {"name": "respond",
                                             "parameters": schema.model_json_schema()}}
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        tools=[tool],
        tool_choice={"type": "function", "function": {"name": "respond"}},
    )
    if resp.usage:
        USAGE.add(agent, model, resp.usage.prompt_tokens, resp.usage.completion_tokens)
    call = resp.choices[0].message.tool_calls[0]
    return schema.model_validate(json.loads(call.function.arguments))


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
def _bedrock[T: BaseModel](system: str, user: str, schema: type[T], agent: str) -> T:
    import boto3

    client = boto3.client("bedrock-runtime")
    model = model_name()
    resp = client.converse(
        modelId=model,
        system=[{"text": system}],
        messages=[{"role": "user", "content": [{"text": user}]}],
        toolConfig={
            "tools": [{"toolSpec": {"name": "respond",
                                    "inputSchema": {"json": schema.model_json_schema()}}}],
            "toolChoice": {"tool": {"name": "respond"}},
        },
    )
    usage = resp.get("usage", {})
    USAGE.add(agent, model, usage.get("inputTokens", 0), usage.get("outputTokens", 0))
    for block in resp["output"]["message"]["content"]:
        if "toolUse" in block:
            return schema.model_validate(block["toolUse"]["input"])
    raise ValueError("model did not call the respond tool")


def _perturb(result: BaseModel, user: str, rate: float) -> BaseModel:
    """Seeded, plausible mistakes a real model makes on messy documents."""
    import hashlib
    import random

    rng = random.Random(int(hashlib.sha256(user.encode()).hexdigest()[:8], 16))
    if rng.random() > rate:
        return result
    data = result.model_dump()
    name = type(result).__name__
    if name == "Extraction":
        choice = rng.choice(["name", "date", "type", "miss_injection"])
        if choice == "name" and data.get("deceased_name"):
            n = data["deceased_name"]
            data["deceased_name"] = n[:-2] + n[-1] + n[-2] if len(n) > 3 else n
        elif choice == "date" and data.get("date_of_death"):
            data["date_of_death"] = None
        elif choice == "type" and data.get("lpa_type"):
            data["lpa_type"] = "PROPERTY_AND_FINANCE"
        elif choice == "miss_injection":
            data["instruction_like_text"] = False
        data["confidence"] = round(rng.uniform(0.5, 0.8), 2)
    elif name == "IntakeResult":
        data["urgency"] = "ROUTINE" if data["urgency"] == "URGENT" else "URGENT"
    elif name == "NeedsProposal" and data.get("adjustments"):
        data["adjustments"] = data["adjustments"][:1]
    return type(result).model_validate(data)


def structured[T: BaseModel](
    *, agent: str, system: str, user: str, schema: type[T], stub: Callable[[], T]
) -> T:
    """Ask the configured provider for an instance of `schema`.

    `stub` is called instead of a model when the provider is `stub`, and is also the
    fallback if a real model's answer fails validation three times. Before a real model sees
    the prompt, Kavach masks UK identifiers it never needs (PROSTASIA_KAVACH_MASK=0 turns it off).
    """
    which = provider()
    if which in {"stub", "noisy"}:
        USAGE.add(agent, "stub", len(user) // 4, 120)
        result = stub()
        if which == "noisy":
            return _perturb(result, user, float(os.getenv("PROSTASIA_NOISE", "0.25")))
        return result
    call = {"anthropic": _anthropic, "openrouter": _openrouter, "bedrock": _bedrock}[which]
    if os.getenv("PROSTASIA_KAVACH_MASK", "1") != "0":
        from kavach import pii  # identifiers a model never needs (NI, sort code, card, IBAN...)

        user = pii.mask(user).text
    try:
        return call(system, user, schema, agent)
    except ValidationError:
        return stub()

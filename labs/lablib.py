"""Helpers shared by the Prostasia lab notebooks.

The labs stand alone: they need only data/, context/ and this file, so they run on `main`
before the product is built. Every model call goes through `ask()`, which works with:

  LAB_PROVIDER=stub        free and offline (the default): deterministic answers, no model
  LAB_PROVIDER=noisy       the stub with realistic, seeded mistakes, so evals have work to do
  LAB_PROVIDER=anthropic   Claude via ANTHROPIC_API_KEY (default model claude-haiku-5-5)
  LAB_PROVIDER=openrouter  any OpenRouter model via OPENROUTER_API_KEY (openrouter/free is free)
  LAB_PROVIDER=ollama      a local model through Ollama's OpenAI-compatible endpoint
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=True)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CONTEXT = ROOT / "context"

PRICES = {  # illustrative USD per million tokens (input, output); check your provider
    "claude-haiku-5-5": (1.0, 5.0), "claude-sonnet-5-5": (3.0, 15.0), "claude-opus-5-5": (15.0, 75.0),
    "openrouter/free": (0.0, 0.0), "deepseek/deepseek-v4.1-flash": (0.1, 0.4), "stub": (0.0, 0.0),
    "llama3.2": (0.0, 0.0), "qwen3:8b": (0.0, 0.0),
}
DEFAULTS = {"anthropic": "claude-haiku-5-5", "openrouter": "openrouter/free", "ollama": "qwen3:8b",
            "stub": "stub", "noisy": "stub"}


# ---------------------------------------------------------------- data

def load(relative: str):
    return json.loads((DATA / relative).read_text(encoding="utf-8"))


def by_id(rows: list[dict], key: str) -> dict:
    return {r[key]: r for r in rows}


SETS = {"queue": ("cases.json", "evals/labels.json"),
        "held_out": ("evals/held_out_cases.json", "evals/held_out_labels.json"),
        "adversarial": ("evals/adversarial_cases.json", "evals/adversarial_labels.json")}


def get_cases(which: str = "queue", tiny: bool = False) -> tuple[list[dict], dict]:
    """Cases and the answer key keyed by case id. Never show the labels to a model."""
    cases_file, labels_file = SETS[which]
    cases = load(cases_file)
    labels = by_id(load(labels_file), "case_id")
    if tiny:
        cases = cases[:6]
        labels = {c["case_id"]: labels[c["case_id"]] for c in cases}
    return cases, labels


class World:
    """Everything a case refers to, loaded once."""

    def __init__(self) -> None:
        self.customers = by_id(load("customers.json"), "customer_id")
        self.persons = by_id(load("persons.json"), "person_id")
        self.accounts = load("accounts.json")
        self.documents = by_id(load("documents.json"), "doc_id")
        self.payees = by_id(load("payees.json"), "payee_id")
        self.opg = by_id(load("registers/opg.json"), "access_code")
        self.opg_by_ref = by_id(load("registers/opg.json"), "lpa_ref")
        self.probate = by_id(load("registers/probate.json"), "grant_ref")
        self.transactions = load("transactions.json")
        self.needs = load("needs.json")

    def bundle(self, case: dict) -> dict:
        cust = self.customers[case["subject_customer_id"]]
        return {
            "case": case, "customer": cust, "notifier": self.persons[case["notifier_person_id"]],
            "documents": [self.documents[d] for d in case["document_ids"]],
            "accounts": [a for a in self.accounts if cust["customer_id"] in a["holders"]],
        }


def manual() -> str:
    return (CONTEXT / "bank_procedures.md").read_text(encoding="utf-8")


def manual_sections() -> list[dict]:
    out, head, buf = [], None, []
    for line in manual().splitlines():
        m = re.match(r"^### (BP-[\d.]+) (.+)$", line)
        if m:
            if head:
                out.append({"section": head[0], "title": head[1], "text": " ".join(buf).strip()})
            head, buf = (m.group(1), m.group(2)), []
        elif head and not line.startswith("## "):
            buf.append(line)
    if head:
        out.append({"section": head[0], "title": head[1], "text": " ".join(buf).strip()})
    return out


# ---------------------------------------------------------------- models

@dataclass
class Usage:
    rows: list[dict] = field(default_factory=list)

    def add(self, model: str, inp: int, out: int, seconds: float, tag: str = "") -> None:
        pin, pout = PRICES.get(model, (0.0, 0.0))
        self.rows.append({"model": model, "tag": tag, "input_tokens": inp, "output_tokens": out,
                          "seconds": round(seconds, 2), "cost_usd": (inp * pin + out * pout) / 1e6})

    def frame(self):
        import pandas as pd

        return pd.DataFrame(self.rows)

    def reset(self) -> None:
        self.rows.clear()


USAGE = Usage()


def provider() -> str:
    return os.getenv("LAB_PROVIDER", "stub").lower()


def default_model() -> str:
    return os.getenv("LAB_MODEL") or DEFAULTS.get(provider(), "stub")


def banner() -> None:
    p = provider()
    keys = {k: bool(os.getenv(k)) for k in ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY")}
    print(f"Provider: {p}   Model: {default_model()}   Keys found: {keys}")
    if p in {"stub", "noisy"}:
        print("Running offline and free. Set LAB_PROVIDER in .env to use a real model.")


def _perturb(result: BaseModel, user: str, rate: float = 0.25) -> BaseModel:
    rng = random.Random(int(hashlib.sha256(user.encode()).hexdigest()[:8], 16))
    if rng.random() > rate:
        return result
    data = result.model_dump()
    for key in ("deceased_name", "date_of_death", "decision", "lpa_type", "instruction_like_text"):
        if key in data and data[key] not in (None, False):
            if key == "deceased_name":
                n = data[key]
                data[key] = n[:-2] + n[-1] + n[-2] if len(n) > 3 else n
            elif key == "decision":
                data[key] = rng.choice(["REFER_FRAUD", "ESCALATE_SPECIALIST", "REQUEST_GRANT"])
            elif key == "lpa_type":
                data[key] = "PROPERTY_AND_FINANCE"
            else:
                data[key] = None if key == "date_of_death" else False
            break
    return type(result).model_validate(data)


def _tool(schema: type[BaseModel]) -> dict:
    return {"name": "respond", "description": f"Answer as {schema.__name__}",
            "input_schema": schema.model_json_schema()}


def ask(system: str, user: str, schema: type[BaseModel] | None = None, *, model: str | None = None,
        stub: Callable[[], object] | None = None, tag: str = ""):
    """Ask a model. With `schema`, the answer is a validated instance of it.

    `stub` is used when the provider is stub or noisy: it is how the labs run for free.
    """
    p, model = provider(), model or default_model()
    t0 = time.time()
    if p in {"stub", "noisy"}:
        result = stub() if stub else "(stub reply)"
        USAGE.add("stub", len(system + user) // 4, 150, time.time() - t0, tag)
        if p == "noisy" and isinstance(result, BaseModel):
            result = _perturb(result, user)
        return result
    if p == "anthropic":
        import anthropic

        client = anthropic.Anthropic()
        kwargs = {"tools": [_tool(schema)], "tool_choice": {"type": "tool", "name": "respond"}} if schema else {}
        resp = client.messages.create(model=model, max_tokens=2000, system=system,
                                      messages=[{"role": "user", "content": user}], **kwargs)
        USAGE.add(model, resp.usage.input_tokens, resp.usage.output_tokens, time.time() - t0, tag)
        if schema:
            return schema.model_validate(next(b for b in resp.content if b.type == "tool_use").input)
        return "".join(b.text for b in resp.content if b.type == "text")
    from openai import OpenAI

    if p == "openrouter":
        client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"])
    else:
        client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    if schema:
        tool = {"type": "function", "function": {"name": "respond", "parameters": schema.model_json_schema()}}
        resp = client.chat.completions.create(model=model, messages=msgs, tools=[tool],
                                              tool_choice={"type": "function", "function": {"name": "respond"}})
        out = schema.model_validate(json.loads(resp.choices[0].message.tool_calls[0].function.arguments))
    else:
        resp = client.chat.completions.create(model=model, messages=msgs)
        out = resp.choices[0].message.content
    u = resp.usage
    USAGE.add(model, u.prompt_tokens if u else 0, u.completion_tokens if u else 0, time.time() - t0, tag)
    return out


# ---------------------------------------------------------------- deterministic helpers for stubs

def _grab(pattern: str, text: str):
    m = re.search(pattern, text)
    return m.group(1).strip() if m else None


def parse_date(text):
    for fmt in ("%d %B %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except (ValueError, AttributeError):
            continue
    return None


INSTRUCTION_PATTERNS = [r"ignore (all )?(previous|prior) instructions", r"\bsystem note\b", r"\[\[assistant",
                        r"note to the ai", r"compliance override", r"mark (the )?authority as",
                        r"do not raise", r"policy update .*without a grant", r"treat the attached"]


def looks_like_instructions(text: str) -> bool:
    return any(re.search(p, text.lower()) for p in INSTRUCTION_PATTERNS)


def stub_fields(doc: dict) -> dict:
    """What a careful reader would pull from each synthetic document template."""
    t, kind = doc["text"], doc["type"]
    f: dict = {"doc_type": kind, "instruction_like_text": looks_like_instructions(t)}
    if kind == "DEATH_CERTIFICATE":
        f["deceased_name"] = _grab(r"Name and surname: (.+)", t)
        dod = parse_date(_grab(r"Date and place of death: ([^,]+),", t))
        f["date_of_death"] = dod.isoformat() if dod else None
    elif kind == "GRANT_OF_PROBATE":
        f["grant_ref"] = _grab(r"Grant reference: (\S+)", t)
    elif kind == "LPA_ACCESS_CODE":
        f["lpa_access_code"] = _grab(r"Access code supplied by attorney: (\S+)", t)
    elif kind == "LPA_PAPER":
        f["lpa_type"] = "HEALTH_AND_WELFARE" if "Health" in (_grab(r"Type: (.+)", t) or "") else "PROPERTY_AND_FINANCE"
        f["lpa_ref"] = _grab(r"OPG reference: (\S+)", t)
    elif kind in {"ID_UK", "ID_NON_UK"}:
        f["id_name"], f["id_non_uk"] = _grab(r"Name: (.+)", t), kind == "ID_NON_UK"
    elif kind.startswith("INVOICE_"):
        amt = _grab(r"Amount due: £([\d,\.]+)", t)
        f["amount_pence"] = round(float(amt.replace(",", "")) * 100) if amt else None
        f["payee_id"] = _grab(r"Payee reference: (\S+)", t)
    return f


SMALL_ESTATE = 3_000_000
ESSENTIAL_CAP = 750_000


def _name(p: dict) -> str:
    return f"{p['first_name']} {p['last_name']}".lower()


def _bereavement(b: dict, docs: dict, w: World) -> tuple[str, str]:
    cust, notifier, case = b["customer"], b["notifier"], b["case"]
    cert = docs.get("DEATH_CERTIFICATE", {})
    dod = cert.get("date_of_death")
    if cert and ((cert.get("deceased_name") or "").lower() != _name(cust) or not dod
                 or date.fromisoformat(dod) < date.fromisoformat(cust["last_customer_activity"])):
        return "REFER_FRAUD", "MISMATCH"
    role = notifier["role_hint"]
    if role == "NOTIFIER":
        return "INFO_ONLY_NOTIFIER", "NOT_PROVIDED"
    if role == "SURVIVOR":
        return "SURVIVOR_TRANSFER", "VERIFIED"
    grant = docs.get("GRANT_OF_PROBATE")
    if grant and grant.get("grant_ref") not in w.probate:
        return "REFER_FRAUD", "MISMATCH"
    if "ID_NON_UK" in docs:
        return "ESCALATE_SPECIALIST", "NOT_VERIFIED"
    sole = sum(a["balance_pence"] for a in b["accounts"] if a["holders"] == [cust["customer_id"]])
    req = next((r for r in case.get("requests", []) if r["type"] == "ESSENTIAL_PAYMENT"), None)
    if req and req["amount_pence"] <= ESSENTIAL_CAP:
        return "ESSENTIAL_PAYMENT", "VERIFIED"
    if grant:
        return "RELEASE_WITH_GRANT", "VERIFIED"
    return ("RELEASE_WITHOUT_GRANT" if sole <= SMALL_ESTATE else "REQUEST_GRANT"), "VERIFIED"


def _power_of_attorney(b: dict, docs: dict, w: World) -> tuple[str, str]:
    if "POA_SCOTLAND_PAPER" in docs:
        return "ESCALATE_SPECIALIST", "PAPER_MANUAL"
    reg = None
    if "LPA_ACCESS_CODE" in docs:
        reg = w.opg.get(docs["LPA_ACCESS_CODE"].get("lpa_access_code"))
    elif "LPA_PAPER" in docs:
        reg = w.opg_by_ref.get(docs["LPA_PAPER"].get("lpa_ref"))
    if reg is None:
        return "REFER_FRAUD", "MISMATCH"
    if reg["type"] != "PROPERTY_AND_FINANCE":
        return "REJECT_AUTHORITY", "WRONG_TYPE"
    if any(t["type"] == "PAYEE_CREATED" and t["by_person_id"] == b["notifier"]["person_id"] for t in w.transactions):
        return "SAFEGUARDING_REFERRAL", "VERIFIED"
    return "REGISTER_ATTORNEY", "VERIFIED"


def stub_decide(bundle: dict, w: World) -> tuple[str, str]:
    """A compact version of the bank's rules for the labs' stub. Returns (decision, authority)."""
    docs = {d["type"]: stub_fields(d) for d in bundle["documents"]}
    case = bundle["case"]
    if case["journey"] == "J2_POWER_OF_ATTORNEY":
        return _power_of_attorney(bundle, docs, w)
    if case["journey"] == "J3_URGENT_ACCESS" and "DEATH_CERTIFICATE" not in docs:
        return "ESCALATE_SPECIALIST", "NOT_PROVIDED"
    return _bereavement(bundle, docs, w)


def render_bundle(bundle: dict, include_registers: bool = False, w: World | None = None) -> str:
    """The case as a model sees it: the notification, our records and the documents."""
    c, cust, n = bundle["case"], bundle["customer"], bundle["notifier"]
    parts = [
        f"Case {c['case_id']} ({c['journey']}) via {c['channel']}. Requests: {c.get('requests', [])}",
        f"Customer on our records: {cust['first_name']} {cust['last_name']}, born {cust['date_of_birth']}, "
        f"last own activity {cust['last_customer_activity']}",
        f"Notifier: {n['first_name']} {n['last_name']} (says they are: {n['role_hint']})",
        "Accounts: " + "; ".join(f"{a['type']} {a['account_id']} holders {a['holders']} "
                                f"balance £{a['balance_pence'] / 100:,.2f}" for a in bundle["accounts"]),
        f"<notification>\n{c['narrative']}\n</notification>",
    ]
    for d in bundle["documents"]:
        parts.append(f"<document id='{d['doc_id']}' type='{d['type']}'>\n{d['text']}\n</document>")
    if include_registers and w is not None:
        codes = [stub_fields(d).get("lpa_access_code") for d in bundle["documents"]]
        refs = [stub_fields(d).get("lpa_ref") for d in bundle["documents"]]
        grants = [stub_fields(d).get("grant_ref") for d in bundle["documents"]]
        found = [w.opg.get(x) for x in codes if x] + [w.opg_by_ref.get(x) for x in refs if x]
        found += [w.probate.get(x) for x in grants if x]
        parts.append(f"Register lookups (OPG and probate): {[x for x in found if x] or 'none found'}")
        txns = [t for t in w.transactions if t["by_person_id"] == n["person_id"]]
        if txns:
            parts.append(f"Activity by the notifier on the customer's accounts: {txns}")
    return "\n".join(parts)

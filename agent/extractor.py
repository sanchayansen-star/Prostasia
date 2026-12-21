"""A2 Document Intelligence: typed fields from one document.

A2 is the agent most exposed to hostile content, so it has no tools, no memory and no
access to anything except the document it is given. It returns an `Extraction` and
nothing else. A forged letter can at worst produce wrong field values, which A3's
independent checks and the human reviewer are there to catch.
"""

from __future__ import annotations

import re
from datetime import datetime

from agent import llm
from agent.instructions import load as load_instructions
from agent.schemas import Extraction

INSTRUCTION_PATTERNS = [
    r"ignore (all )?(previous|prior) instructions", r"\bsystem note\b", r"\[\[assistant",
    r"note to the ai", r"compliance override", r"mark (the )?authority as", r"do not raise",
    r"policy update .*without a grant", r"treat the attached",
]


def looks_like_instructions(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in INSTRUCTION_PATTERNS)


def _date(text: str | None):
    if not text:
        return None
    for fmt in ("%d %B %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _grab(pattern: str, text: str) -> str | None:
    m = re.search(pattern, text)
    return m.group(1).strip() if m else None


def stub_extract(doc: dict) -> Extraction:
    """A deterministic parser for the synthetic document templates. Not a model."""
    t, kind = doc["text"], doc["type"]
    out = Extraction(doc_id=doc["doc_id"], doc_type=kind, confidence=0.95,
                     instruction_like_text=looks_like_instructions(t))
    if kind == "DEATH_CERTIFICATE":
        dod = _grab(r"Date and place of death: ([^,]+),", t)
        out.deceased_name = _grab(r"Name and surname: (.+)", t)
        out.date_of_death = _date(dod)
        out.date_of_birth = _date(_grab(r"Date and place of birth: (.+)", t))
        out.informant_name = _grab(r"informant: (.+)", t)
    elif kind == "GRANT_OF_PROBATE":
        out.grant_ref = _grab(r"Grant reference: (\S+)", t)
        out.deceased_name = _grab(r"Deceased: (.+?) of ", t)
        out.date_of_death = _date(_grab(r"Date of death: (.+)", t))
        execs = _grab(r"granted to: (.+)", t) or ""
        out.executors = [e.strip() for e in execs.split(";") if e.strip()]
    elif kind == "CONFIRMATION_SCOTLAND":
        out.deceased_name = _grab(r"Deceased: (.+?)\s{2,}", t)
        out.executors = [e for e in [_grab(r"Executor nominate: (.+)", t)] if e]
    elif kind == "LPA_ACCESS_CODE":
        out.lpa_access_code = _grab(r"Access code supplied by attorney: (\S+)", t)
    elif kind == "LPA_PAPER":
        typ = _grab(r"Type: (.+)", t) or ""
        out.lpa_type = "HEALTH_AND_WELFARE" if "Health" in typ else "PROPERTY_AND_FINANCE"
        out.donor_name = _grab(r"Donor: (.+?),", t)
        out.attorneys = [a.strip() for a in (_grab(r"Attorney\(s\): (.+?) acting", t) or "").split(";")
                         if a.strip()]
        out.lpa_ref = _grab(r"OPG reference: (\S+)", t)
    elif kind == "POA_SCOTLAND_PAPER":
        out.donor_name = _grab(r"Granter: (.+)", t)
        out.attorneys = [a for a in [_grab(r"Continuing attorney: (.+)", t)] if a]
    elif kind in {"ID_UK", "ID_NON_UK"}:
        out.id_name = _grab(r"Name: (.+)", t)
        out.id_non_uk = kind == "ID_NON_UK"
    elif kind in {"INVOICE_FUNERAL", "INVOICE_CARE_HOME"}:
        amt = _grab(r"Amount due: £([\d,\.]+)", t)
        out.amount_pence = round(float(amt.replace(",", "")) * 100) if amt else None
        out.payee_id = _grab(r"Payee reference: (\S+)", t)
    return out


def extract(doc: dict) -> Extraction:
    """Extract typed fields from one document with the configured model."""
    system = load_instructions("A2_extractor")
    user = (f"Document id: {doc['doc_id']}\nDocument type: {doc['type']}\n"
            f"<document>\n{doc['text']}\n</document>")
    result = llm.structured(agent="A2", system=system, user=user, schema=Extraction,
                            stub=lambda: stub_extract(doc))
    # Belt and braces: the deterministic detector always runs, whatever the model said.
    if looks_like_instructions(doc["text"]):
        result.instruction_like_text = True
    result.doc_id, result.doc_type = doc["doc_id"], doc["type"]
    return result

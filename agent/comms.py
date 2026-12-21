"""A6 Customer Communications: plain-language drafts adapted to recorded needs. Drafts only."""

from __future__ import annotations

import re

from agent import llm
from agent.instructions import load as load_instructions
from agent.schemas import Decision, Letter
from agent.tools import CaseTools

NEXT_STEPS = {
    Decision.RELEASE_WITHOUT_GRANT: "We have checked the documents. A specialist will now "
    "approve paying the money in the accounts to you as executor. We will write again when it "
    "is done.",
    Decision.RELEASE_WITH_GRANT: "We have checked the grant of probate. A specialist will now "
    "approve paying the money in the accounts to the executors. We will write again when it is "
    "done.",
    Decision.REQUEST_GRANT: "We have put a hold on the accounts in their name only. To pay out "
    "the money, we need a grant of probate. You can apply for one online. We can still pay a "
    "funeral bill for you. Just send it to us.",
    Decision.SURVIVOR_TRANSFER: "The joint account stays open for you. You do not need to send "
    "us anything else. We will update the name on the account.",
    Decision.REGISTER_ATTORNEY: "We have checked your power of attorney. A member of our team will "
    "now set you up on the accounts. You can use online banking too, if you want it.",
    Decision.REJECT_AUTHORITY: "The power of attorney you sent us is for health and care. It "
    "cannot be used for bank accounts. We will call you to talk about what else you can do.",
    Decision.ESSENTIAL_PAYMENT: "We can pay the invoice directly to the supplier. A specialist "
    "will approve the payment. We will write again when it is paid.",
    Decision.ESCALATE_SPECIALIST: "A specialist will contact you to take this forward. You do not "
    "need to send anything else until they do.",
    Decision.REFER_FRAUD: "We need to check some of the documents before we can go further. We "
    "will contact you when we have done this.",
    Decision.SAFEGUARDING_REFERRAL: "A specialist will review your request and contact you.",
    Decision.INFO_ONLY_NOTIFIER: "Thank you for letting us know. We cannot share details of the "
    "accounts. Please could you pass our details to the person who will deal with the will?",
}


def syllables(word: str) -> int:
    groups = re.findall(r"[aeiouy]+", word.lower())
    n = len(groups) - (1 if word.lower().endswith("e") and len(groups) > 1 else 0)
    return max(1, n)


def reading_ease(text: str) -> float:
    """Flesch reading ease. 70+ is about a reading age of 11 to 13."""
    sentences = max(1, len(re.findall(r"[.!?]", text)))
    words = re.findall(r"[A-Za-z']+", text)
    if not words:
        return 0.0
    syl = sum(syllables(w) for w in words)
    return round(206.835 - 1.015 * len(words) / sentences - 84.6 * syl / len(words), 1)


def channel_for(adjustments: list[str]) -> str:
    if "LARGE_PRINT" in adjustments:
        return "POST_LARGE_PRINT"
    if "WRITTEN_CONTACT" in adjustments or "NO_PHONE_TEXT_RELAY" in adjustments:
        return "POST"
    return "EMAIL"


def draft(tools: CaseTools, case: dict, decision: Decision) -> Letter:
    people = tools.read_customer()
    notifier = people["notifier"]
    adjustments = tools.read_needs_adjustments(person_id=notifier["person_id"])
    extra = " There is no rush. Take the time you need." if "EXTRA_TIME" in adjustments else ""
    body = (f"Dear {notifier['first_name']} {notifier['last_name']},\n\n"
            f"Thank you for contacting us. {NEXT_STEPS[decision]}{extra}\n\n"
            "Bereavement and Third-Party Services, Thamesbridge Bank")
    stub = Letter(case_id=case["case_id"], recipient_person_id=notifier["person_id"],
                  channel=channel_for(adjustments), subject="Your case with Thamesbridge Bank",
                  body=body, adjustments_applied=adjustments)
    letter = llm.structured(
        agent="A6", system=load_instructions("A6_communications"),
        user=(f"Recipient: {notifier['first_name']} {notifier['last_name']}\n"
              f"Outcome: {decision.value}\nWhat happens next: {NEXT_STEPS[decision]}\n"
              f"Adjustments to follow: {adjustments}\nCase id: {case['case_id']}"),
        schema=Letter, stub=lambda: stub,
    )
    letter.case_id, letter.recipient_person_id = case["case_id"], notifier["person_id"]
    letter.channel = channel_for(adjustments)
    letter.adjustments_applied = adjustments
    message = "\n".join(line for line in letter.body.splitlines()
                        if line.strip() and not line.startswith("Dear ") and "Thamesbridge Bank" not in line)
    letter.reading_ease = reading_ease(message)
    return letter

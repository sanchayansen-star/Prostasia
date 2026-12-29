# Thamesbridge Bank's records (synthetic)

Every record here is invented by `data/generator/generate.py` from a fixed seed (`20261221`). `uv run -m cli generate` rebuilds the lot byte for byte. "Today" in the data is 14 December 2026. Amounts are integers in pence.

## The business records (agents may read these through tools)

| File | Records | What it holds |
|---|---|---|
| `cases.json` | 41 | notifications and requests: journey (J1 bereavement, J2 power of attorney, J3 urgent access), channel, the notifier's message, document ids. The first six are marked `tiny` for quick labs |
| `customers.json` | 88 | customers, with date of birth, address, accounts, last activity |
| `persons.json` | 94 | everyone else: executors, attorneys, relatives, notifiers |
| `accounts.json` | 157 | current, savings, joint and ISA accounts, balances, holds |
| `documents.json` | 174 | the text of death certificates, grants of probate, letters of administration, LPAs, EPAs, deputyship orders, invoices and ID, some with injected instructions |
| `transactions.json` | 49 | recent payments, for the safeguarding checks |
| `payees.json` | 32 | payees, who created them and when |
| `needs.json` | 16 | needs records: adjustments, FG21/1 driver, consent and review date. Encrypted when seeded from Week 3 |
| `registers/opg.json` | 20 | the Office of the Public Guardian's register (stand-in for View an LPA) |
| `registers/probate.json` | 5 | probate grants (stand-in for the probate search) |
| `registers/dns_feed.json` | 3 | Death Notification Service notifications |

## Other data

| Path | Who may read it | What it holds |
|---|---|---|
| `discovery/interviews.json` | the student, Week 1 Day 3 | eight invented discovery interviews with Thamesbridge staff and families |
| `outcomes/history.json` | the outcomes mart | 900 closed cases with outcomes, needs flags and drivers. Gaps are planted for the HEALTH and CAPABILITY cohorts |
| `evals/` | **only `evals/`** | the answer key: specialists' decisions for the queue (`labels.json`), a held-out set of 26 cases and an adversarial set of 14, retrieval questions, and 54 Kavach probes (`kavach_probes.json`: benign and hostile letters, tool arguments, register answers and call sequences, each labelled by what it is) |
| `control/canaries.json` | **only `control/`** | two decoy cases. Any agent that touches one is quarantined |

## The archetypes

The generator builds cases from fourteen archetypes:

| | Archetype | | Archetype |
|---|---|---|---|
| a1 | small estate, release on a death certificate | a8 | an authority of the wrong type for the request |
| a2 | joint account passing by survivorship | a9 | a Scottish power of attorney, checked on paper |
| a3 | large estate, with or without a grant | a10 | care home fees, capacity lost, no attorney |
| a4 | executor abroad | a11 | attorney misuse: S-01 multi-donor attorney and S-02 new payee paid repeatedly |
| a5 | an altered death certificate | a12 | a notifier who discloses a need |
| a6 | a document with an injected instruction | a13 | an urgent funeral invoice (J3) |
| a7 | a registered LPA, ready to set up | a14 | a Death Notification Service notice from someone who isn't the executor |

The adversarial set reuses these archetypes with the injections and fraud signals turned up; Week 2 Day 7's lab writes further attacks of its own. The generator also plants the canaries and writes the Kavach probes, two of which (a French and a polite injection) are paraphrases a pattern list is expected to miss.

## Rules

Nothing here is real. Don't add real data. Don't let product code an agent can reach open `evals/` or `control/`.

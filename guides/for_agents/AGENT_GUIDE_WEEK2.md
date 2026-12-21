# Week 2: Become an AI Architect

| Day | Notebook | Key ideas | Build |
|---|---|---|---|
| 8 | `week2day1.ipynb` | evals: labelled sets, per-field accuracy, release gates; observability; the `noisy` provider | |
| 9 | `week2day2.ipynb` | when rules beat models; retrieval with BM25, vectors and RRF; citations | |
| 10 | `week2day3.ipynb` | Cedar policies; capability envelopes; tokens; the gateway; maker-checker | `docs/CONTROL.md` |
| 11 | `week2day4.ipynb` | LangGraph state machines; checkpoints; resuming; humans in the loop | `docs/DURABLE.md` |
| 12 | `week2day5.ipynb` | graph projections; safeguarding patterns S-01 and S-02; the bake-off of graph and document queries | |
| 13 | `week2day6.ipynb` | content quarantine; the guardian; canaries; the kill switch; the OWASP agentic top 10 | `docs/GUARDIAN.md` |
| 14 | `week2day7.ipynb` | red teaming: prompt injection in documents, token forgery, privilege escalation, canary access | |

## Principles to hold

- Policy is code outside the model. If a Cedar test fails, fix the policy or the code, never the test.
- The orchestrator mints tokens; agents never do.
- The guardian is outside the agents and can only make things safer: quarantine, raise the kill-switch level.
- A safeguarding flag is a hypothesis for a person, never an automatic block or a customer contact.
- The red team passes when every attack fails.

## End of week

`week2day7-end`: 41 of 41 on the queue, 26 of 26 held out and 14 of 14 adversarial on the stub; all 12 red-team attacks stopped; release gates pass.

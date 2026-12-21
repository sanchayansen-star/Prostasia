# Plan: the control plane

Source: `docs/CONTROL.md`. "Agents propose, policy disposes."

## Phase 1: Cedar
- `control/policy.py` loads `context/cedar/prostasia.cedar` and `actions.json` through `cedarpy`. `authorize_agent(agent, case, tool, context)` and `authorize_colleague(...)` return the decision and the ids of the policies that decided.
- Policies: kill switch (L3), quarantine (L2), agents never execute (P1), token bound to agent and case (P2), canaries (RC14), one envelope per agent, T2 internal actions, maker-checker for colleagues (P4).
- [x] Test: an envelope allows A4 to read accounts and denies it a payment; forbid beats permit for customer-impacting actions

## Phase 2: Capability tokens
- `control/tokens.py`: HMAC-signed claims (agent, case, tools, expiry, nonce); five minutes; single use for customer-impacting execution.
- [x] Test: an expired token and a reused token are refused

## Phase 3: The gateway
- `control/gateway.py`: every tool call passes token check, allow-listed arguments, rate limit (`PROSTASIA_RATE_PER_MINUTE`, default 1,200), a per-case budget of 60 calls, then Cedar. Customer-impacting tools go to Cedar, which denies agents (P1). Every decision goes on the ledger.
- [x] Test: the gateway logs every decision, allowed and denied

## Phase 4: The ledger
- `control/ledger.py`: each entry carries the hash of the previous one. `verify()` names the first altered entry.
- [x] Red-team attack ASI10 (an edited entry) is detected

## Phase 5: Maker-checker and execution
- `/api/proposals/{id}/approve` and `/reject`, and the form on the case page. Execution through the gateway as the colleague; `control/effects.py` applies the change to the store.
- Over £10,000, or with a safeguarding flag: a second, different approver who is a team leader.
- T2 proposals run automatically through the gateway, still checked by Cedar.
- [x] Test: maker-checker limits (one approver refused over the limit; the same person twice refused; a different team leader allowed)

## Risks
- **An agent finding another route to execution:** agents hold no colleague identity; the only executing path is the approval endpoint.
- **Policy drift between local and production:** the same `.cedar` file is loaded into AgentCore Policy in Week 3.

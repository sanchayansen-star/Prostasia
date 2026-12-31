# The control plane

From the Head of Bereavement and Third-Party Services, with Information Security and Model Risk.

## Why

From next month specialists will approve agents' proposals in the workbench, and approved actions will change accounts. Before that happens, we need certainty that no agent can take a customer-impacting action by itself, whatever it is told and however it fails. "Agents propose, policy disposes."

## What we want

1. **Every agent call goes through a gateway.** Agents reach data only through `control/gateway.py`. No agent module touches the store directly.
2. **Policy as code, outside the model.** The gateway asks Cedar (`context/cedar/prostasia.cedar`, via `cedarpy`) before every call. Deny by default; forbid beats permit. Each agent has a capability envelope: the tools it may call.
3. **No standing privileges.** Before each agent step, the orchestrator mints a capability token bound to that agent, that case and that agent's tools, valid for five minutes. A token from one case is useless on another.
4. **Arguments checked.** Unknown tools and unexpected arguments are denied. Per-agent rate limits and a per-case call budget.
5. **Maker-checker.** In the workbench a specialist approves or rejects each customer-impacting (T3) proposal. Execution goes through the gateway as the colleague, and Cedar enforces: a second, different approver who is a team leader for amounts over £10,000 or any case with a safeguarding flag; no release or attorney registration without verified authority; essential payments only to the supplier and within £7,500.
6. **Internal, reversible steps run themselves.** T2 proposals (open a specialist task, refer to fraud) run automatically through the gateway, still checked by Cedar.
7. **Everything on the record.** Every gateway decision, allowed or denied, and every approval goes on a hash-chained ledger. `ledger.verify()` finds any edit.

## What done looks like

- `uv run -m cli check` is green, with tests for: an envelope allowing and denying; forbid beating permit for a payment tool; expired and single-use tokens; a £20,000 release denied with one approver and allowed with a different team leader; the ledger detecting an edit.
- In the workbench, approving a large release with one approver shows the Cedar denial; with two, the accounts close.

> **Later in the course:** Week 3 hardens this path with action contracts (docs/ACTION_CONTRACTS.md): approvals become signatures over a sealed proposal, execution runs exactly once with its effect verified, and each action gets a signed receipt.

## Planning

Write the plan to `docs/PLAN_CONTROL.md`. Reference build: `week2day7-end`.

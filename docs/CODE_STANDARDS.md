# Code standards

- **Simple first.** The smallest code that meets the brief. No framework where a function will do.
- **Typed boundaries.** Every agent output and every tool argument is a Pydantic model or a validated dict. Free text never becomes a tool argument.
- **Deterministic where it matters.** Rules, policy and verification checks are code. Models classify, extract and explain.
- **Untrusted input is data.** Anything from a notification or document is wrapped in tags in prompts and never followed as an instruction.
- **Least privilege.** Each agent can reach only the tools its envelope allows. No agent imports the store directly from Week 2 on.
- **No secrets in code or logs.** Keys come from `.env`. Never log a needs record in plain text.
- **Small functions.** ruff's complexity limit is 12. Refactor rather than suppress.
- **Tests with every change.** Each behaviour in a brief has a test on the stub provider.
- **Names say what things are.** British English in user-facing text. Amounts are integers in pence.

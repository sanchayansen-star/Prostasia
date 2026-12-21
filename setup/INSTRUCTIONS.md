# Setting up for Prostasia

About 20 minutes. Everything below is free.

## 1. Tools

- **Git**: https://git-scm.com/downloads
- **uv**, the Python package manager:
  - macOS / Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
  - Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- **An editor**: VS Code or Cursor, with the Python and Jupyter extensions.
- **A coding agent**: Claude Code, Codex, Cursor's agent or similar. It reads `AGENTS.md` (Claude Code reads `CLAUDE.md`, which points there).

You don't need to install Python: uv installs 3.12 for you.

## 2. The repo

```bash
git clone https://github.com/sanchayansen-star/Prostasia.git
cd Prostasia
uv sync
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
```

If you plan to contribute back, fork the repo on GitHub first and clone your fork.

## 3. Choose a model provider

Open `.env`. The labs and the product run on `stub` until you change them.

| `LAB_PROVIDER` / `PROSTASIA_PROVIDER` | Cost | What you need |
|---|---|---|
| `stub` | Free | Nothing. Deterministic answers, so every test and lab runs offline. |
| `noisy` | Free | Nothing. The stub with seeded, realistic mistakes, for the evals. |
| `openrouter` | Free on `openrouter/free` | `OPENROUTER_API_KEY` from https://openrouter.ai |
| `anthropic` | A few dollars for the course on Claude Haiku | `ANTHROPIC_API_KEY` from https://console.anthropic.com |
| `ollama` (labs) | Free, local | Ollama running with a small model, e.g. `ollama pull llama3.2` |
| `bedrock` (product, Week 3) | AWS pricing | AWS credentials with Bedrock model access |

Set a spending limit with any paid provider.

## 4. Check it

Open `setup/setup.ipynb` in your editor, choose the kernel `.venv (Python 3.12)`, and run every cell. It checks Python, the packages, your `.env`, the data and your model provider.

Then:

```bash
uv run -m cli check
```

This runs ruff and the tests. On `main` the product is a skeleton, so there are only a few tests: they should pass.

## 5. Week 3 only: AWS

Week 3 Day 5 deploys to Amazon Bedrock AgentCore. You'll need an AWS account, the AWS CLI signed in (`aws configure` or `aws sso login`) and, for the AgentCore toolkit:

```bash
uv sync --extra aws
```

Everything is tagged `project=prostasia`, and each AWS lab ends with a teardown. `uv run monitor.py` shows your tagged spend.

## Troubleshooting

- **The notebook can't find the `.venv` kernel:** run `uv sync`, reload the editor window, and choose "Select Kernel", then "Python Environments", then `.venv`.
- **Windows, scripts blocked:** `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
- **Corporate proxy:** set `HTTPS_PROXY` and, if needed, `SSL_CERT_FILE` to your organisation's certificate bundle before `uv sync`.
- **Anything else:** ask your coding agent: "Please read setup/INSTRUCTIONS.md and help me with this error."

# LLM APIs, the way this course uses them

## Providers

`labs/lablib.py` (labs) and `agent/llm.py` (product) hide the differences. Each gets a prompt and a Pydantic model and returns an instance of that model.

- **stub**: deterministic, built from the case data with simple parsers. Lets you test the system without testing the model.
- **noisy**: the stub plus seeded mistakes (typos in names, a missed date, a wrong journey). Lets the evals find something.
- **anthropic** (Claude), **openrouter** (many models through one API, including free ones), **bedrock** (Claude on AWS), **ollama** (local open models).

## Structured outputs

We never parse free text. The model is given one tool whose input schema is the Pydantic model, and is required to call it. The answer is validated before anything uses it. If it fails validation, the call is retried; if it fails again, the case goes to a person.

## Cost

Every call records input and output tokens; `USAGE` totals them and the run summary prices them. Week 1 Day 6 compares cost and accuracy across models. Rules of thumb: a small model for intake and extraction, the rules engine for decisions, a model only to explain, and never a model in a test.

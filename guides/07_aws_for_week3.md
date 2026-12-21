# AWS for Week 3

## What you'll create

- An **AgentCore Runtime** running `runtime/main.py`
- Optionally, an **Amazon DocumentDB** cluster (or use mongomock and skip it)
- A **KMS key** for needs records and an **S3 bucket with Object Lock** for the ledger

All tagged `project=prostasia`.

## Before you start

1. An AWS account you control, with a budget alert (Billing, then Budgets).
2. The AWS CLI signed in: `aws sts get-caller-identity` should show your account.
3. Bedrock model access for Claude in your region (Bedrock console, then Model access).
4. `uv sync --extra aws`.

## Cost control

- DocumentDB has no free tier and bills per instance-hour: create it, run the lab, delete it the same day. The labs work without it.
- AgentCore Runtime bills for active use; an idle runtime costs very little, but delete it after the course.
- `uv run monitor.py` shows tagged spend for the last 14 days.

## Teardown

Each AWS lab ends with a teardown cell. If you're unsure what is left, look in Resource Groups for the tag `project=prostasia`.

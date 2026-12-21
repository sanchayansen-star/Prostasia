# Deploying Prostasia to AgentCore

These are the platform team's files for Week 3 Day 5. The lab (`labs/week3day5.ipynb`) walks through them step by step and ends with a teardown.

- `agentcore.json`: the AgentCore project. One runtime, built as a zip of `runtime/` with the product beside it, Python 3.12, tagged `project=prostasia`.
- `policy.json`: the extra IAM permissions the runtime's role needs: Claude on Bedrock, the KMS key for needs records, and write-once ledger export.
- `../context/cedar/prostasia.cedar`: the same Cedar policies the local gateway uses, loaded into an AgentCore Policy engine attached to the AgentCore Gateway.

The commands (AgentCore CLI, December 2026; check `agentcore --help` on your version):

```bash
agentcore dev                 # run the runtime on your laptop on port 8080
agentcore deploy              # build and deploy with CloudFormation
agentcore invoke '{"op": "health"}'
agentcore remove all --yes && agentcore deploy --yes   # teardown
```

The resources this creates cost money while they exist. `uv run monitor.py` shows spend tagged `project=prostasia`. Always run the teardown at the end of the lab.

DocumentDB authenticates the runtime's IAM role directly: the lab creates a DocumentDB user mapped to the role's ARN, so no database password exists anywhere. DocumentDB, the KMS key and the S3 ledger bucket are created by the lab with boto3 and deleted by its teardown cell. Nothing here touches real customer data.

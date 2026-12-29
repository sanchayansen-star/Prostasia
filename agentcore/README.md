# Deploying Prostasia to AgentCore

These are the platform team's files for Week 3 Day 5. The lab (`labs/week3day5.ipynb`) walks through them step by step and ends with a teardown.

- `agentcore.json`: the AgentCore project. One runtime, built as a zip of `runtime/` with the product beside it, Python 3.12, tagged `project=prostasia`.
- `policy.json`: the extra IAM permissions the runtime's role needs: Claude on Bedrock, the KMS key for needs records, and write-once ledger export.
- `../context/cedar/prostasia.cedar`: the same Cedar policies the local gateway uses, loaded into an AgentCore Policy engine attached to the AgentCore Gateway.
- `../context/kavach/prostasia.shield`: the Kavach Shield policy. It ships inside the runtime and is enforced by the gateway in-process, after AgentCore Policy has said yes: Cedar decides whether a call is in the envelope, Kavach whether it makes sense after what came before.

### Kavach on AWS

- **The gateway key lives in KMS.** Create an asymmetric KMS key with key spec `ECC_NIST_EDWARDS25519` and usage `SIGN_VERIFY`, tagged `project=prostasia` and `purpose=kavach-gateway`, with the alias `alias/prostasia-kavach-gateway`. `agentcore.json` sets `PROSTASIA_KAVACH_KMS_KEY_ID` to it, and `policy.json` lets the runtime call only `kms:Sign` and `kms:GetPublicKey` on it. Every attestation and ledger checkpoint is signed by KMS (`ED25519_SHA_512`, message type `RAW`); the private key never leaves it, so nobody with DocumentDB access can sign a checkpoint.
- **Auditors pin the public key.** Export it once with `aws kms get-public-key` and give it to the second line. They verify a write-once ledger export offline: the export carries the entries, the signed checkpoints and the gateway's key id.
- **Agent keys.** Locally each agent class gets an Ed25519 key in the runtime's memory. In production the runtime's workload identity is the anchor: each runtime session enrols a fresh key, and the registry in DocumentDB holds public keys only.

The commands (AgentCore CLI, December 2026; check `agentcore --help` on your version):

```bash
agentcore dev                 # run the runtime on your laptop on port 8080
agentcore deploy              # build and deploy with CloudFormation
agentcore invoke '{"op": "health"}'
agentcore remove all --yes && agentcore deploy --yes   # teardown
```

The resources this creates cost money while they exist. `uv run monitor.py` shows spend tagged `project=prostasia`. Always run the teardown at the end of the lab.

DocumentDB authenticates the runtime's IAM role directly: the lab creates a DocumentDB user mapped to the role's ARN, so no database password exists anywhere. DocumentDB, the KMS key and the S3 ledger bucket are created by the lab with boto3 and deleted by its teardown cell. Nothing here touches real customer data.

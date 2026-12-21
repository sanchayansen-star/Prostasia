# Week 3: Become an AI FDE

| Day | Notebook | Key ideas | Build |
|---|---|---|---|
| 15 | `week3day1.ipynb` | ADR-001: DocumentDB versus Couchbase; adapters; conformance tests; change streams | `docs/PORTABLE.md` |
| 16 | `week3day2.ipynb` | special-category data; envelope encryption with KMS; least decryption | `docs/SECURE.md` |
| 17 | `week3day3.ipynb` | evidence packets; hash chains; replay; who authorised this; S3 Object Lock | `docs/EVIDENCE.md` |
| 18 | `week3day4.ipynb` | PRIN 2A.9.10R; parity ratios; bootstrap intervals; committee commentary | `docs/OUTCOMES.md` |
| 19 | `week3day5.ipynb` | AgentCore Runtime, Gateway and Policy; deployment; cost tags; teardown | `docs/RUNTIME.md` |
| 20 | `week3day6.ipynb` | the second line's view: control testing, model risk (SS1/23), DUAA 22A to 22D, the evidence pack | |
| 21 | `week3day7.ipynb` | staged autonomy; release gates; the capstone demo and write-up | `docs/CAPSTONE.md` |

## AWS

Never create or delete AWS resources unless the student asks. When they do, tag everything `project=prostasia` and remind them of the teardown. DocumentDB bills hourly: suggest mongomock unless they want the real thing.

## End of the course

`week3day7-end`: every gate in `docs/reports/RELEASE_GATES.md` passes on the stub; replay fidelity 100%; the parity test finds the planted gaps.

The capstone asks the student to write a short case study. Help them tell it as an FDE would: the customer's problem, the decisions they made and why, the evidence, and what they would do next. Encourage them to share it in `community_contributions/`.

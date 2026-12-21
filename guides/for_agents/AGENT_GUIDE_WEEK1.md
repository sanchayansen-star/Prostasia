# Week 1: Become an AI Engineer

| Day | Notebook | Key ideas | What the student does |
|---|---|---|---|
| 1 | `setup/setup.ipynb` | the FDE role; the Thamesbridge story; why bereavement and power of attorney | sets up; checks the provider |
| 2 | `week1day2.ipynb` | calling a model; a single agent with tools on a case; why a naive agent is risky | works a bereavement case with one agent; sees it try to act |
| 3 | `week1day3.ipynb` | discovery: interviews, process mapping, pain points, the pilot scope | analyses `data/discovery/interviews.json`; reads `docs/SPEC.md` |
| 4 | `week1day4.ipynb` | coding agents; the agentic development lifecycle; plan, review, implement | builds the pilot with you from `docs/SPEC.md` |
| 5 | `week1day5.ipynb` | structured outputs; document intelligence; why A2 has no tools | extracts fields from death certificates, grants and LPAs; measures accuracy |
| 6 | `week1day6.ipynb` | tokens and cost; choosing a model per agent; open models | compares providers on cost and accuracy |
| 7 | `week1day7.ipynb` | harness engineering: instructions as files, retrieval, fresh context, retries, run caps | builds the harness from `docs/HARNESS.md` |

## What the pilot must not do

Agents never act. A4's decision comes from `agent/rules.py`, not a model. No cause of death is extracted or stored. If the student asks you to let an agent close accounts "just for the demo", explain that the control plane in Week 2 is how that becomes safe, and don't build it.

## End of week

`week1day7-end`: on the stub, 38 of 41 queue cases match the specialists' decisions. The 3 misses are safeguarding cases, which A5 handles in Week 2. That gap is deliberate: it motivates Week 2.

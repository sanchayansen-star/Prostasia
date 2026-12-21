# Thamesbridge's knowledge

| File | What it is | Who uses it |
|---|---|---|
| `bank_procedures.md` | the Bereavement and Third-Party Services manual, sections BP-1.1 to BP-6.3 | A4 retrieves and cites it; the workbench links to it |
| `servicing_rules.yaml` | the servicing rules as data: thresholds in pence, what each authority allows, safeguarding windows. Versioned (`servicing-rules@1.0.0`) | `agent/rules.py` decides from it; evidence packets record its version |
| `glossary.yaml` | terms: LPA, EPA, grant of representation, small estate, deputy, FG21/1 drivers | agents and students |
| `data_dictionary.yaml` | every field in `data/` | agents and students |
| `cedar/prostasia.cedar` | the policies: kill switch, quarantine, agents never execute, token binding, canaries, envelopes, maker-checker | `control/policy.py`, and AgentCore Policy in production |
| `cedar/actions.json` | the Cedar actions and groups | `control/policy.py` |

Change the rules by changing these files, with a new version, never by changing code. Evidence packets record which version decided.

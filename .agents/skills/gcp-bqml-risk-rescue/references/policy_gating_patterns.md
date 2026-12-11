# Policy gating patterns for agent write tools

Three independent layers, so no single failure lets an agent write something it shouldn't.

## 1. Source isolation (MCP Toolbox)
```yaml
kind: source
name: risk-bq-readonly
type: bigquery
writeMode: blocked        # every read tool + any ad-hoc SQL tool lives here
---
kind: source
name: risk-bq-action      # exactly one tool uses this source
type: bigquery
```
`writeMode: blocked` makes Toolbox refuse anything that is not a SELECT
(`write mode is 'blocked', only SELECT statements are allowed`), including from
`bigquery-execute-sql`.

## 2. Policy compiled into the write tool (BigQuery scripting)
The write tool is a multi-statement script: `DECLARE` the facts, compute a `verdict`
with `CASE`, `INSERT` only when the verdict is `LOGGED`, and always `SELECT` the
verdict back. The model can only pass parameters; it cannot change the rules.

```sql
DECLARE band STRING DEFAULT (SELECT risk_band FROM scores WHERE entity_id = @entity_id);
DECLARE verdict STRING DEFAULT (CASE
  WHEN band IS NULL THEN 'REJECTED: not in scored population'
  WHEN @action_cd = 'EXPENSIVE_ACTION' AND band != 'HIGH' THEN 'REJECTED: HIGH only'
  ELSE 'LOGGED' END);
IF verdict = 'LOGGED' THEN INSERT INTO ledger (...) VALUES (...); END IF;
SELECT verdict AS status;
```

## 3. Human confirmation (Google ADK `before_tool_callback`)
```python
def require_human_confirmation(tool, args, tool_context):
    if tool.name != "log_risk_action":
        return None
    text = " ".join(p.text for p in tool_context.user_content.parts if p.text)
    if AFFIRM.search(text) or (args["entity_id"] in text and action_word(args) in text.lower()):
        args["actor_id"] = "adk-agent"      # the model never chooses the actor
        return None                          # allow
    return {"status": "BLOCKED_AWAITING_CONFIRMATION"}   # tool is NOT executed
```
Returning a dict from `before_tool_callback` skips the real tool call, so this is
deterministic — it does not depend on the model following its instructions.

## Checklist
- [ ] Read tools annotated `readOnlyHint: true`; write tool `readOnlyHint: false`, `destructiveHint: false`.
- [ ] Ledger is append-only; no UPDATE/DELETE tool exists.
- [ ] Every row records `policy_ref` and `actor_id`.
- [ ] Smoke tests cover: allowed, wrong band, wrong segment, unknown code, cooldown repeat, unknown entity.

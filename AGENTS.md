# Agent instructions

This repository ships two Agent Skills under `.agents/skills/`:

* **`dropout-radar-lab`** — when the user says **"Start the lab"**, asks to walk through this
  repository, or asks "what can I do here?", activate this skill and guide them stage by stage.
* **`gcp-bqml-risk-rescue`** — when the user wants to build the same risk + rescue pattern on
  **their own** BigQuery table, use this skill instead.

Guardrails for any agent working here:
1. Never improvise SQL identifiers. Read `sql/`, `toolbox/tools.template.yaml` or the context set
   in `.dataplex/nimbus-dropout-context/` first, or query `INFORMATION_SCHEMA.COLUMNS`.
2. Coded columns have non-obvious meanings (`plan_cd`, `attended_flg = 'R'`, `late_flg = 'X'`,
   `acq_src_id`). Look them up before using them.
3. Never commit `.env` or real project IDs. Ask before creating or deleting cloud resources.

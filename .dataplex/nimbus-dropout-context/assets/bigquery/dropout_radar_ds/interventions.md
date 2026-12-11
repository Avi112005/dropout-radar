---
type: table-context
title: dropout_radar_ds.interventions
description: Append-only ledger of learner rescue actions logged through the gated log_rescue_action tool.
sources:
  - ../../../documents/policies/learner-rescue-playbook.md
verified: "2026-12-11"
---

# Table Context: `dropout_radar_ds.interventions`

## Grain & Primary Key
- One row per `intervention_id` (UUID). Append-only — never UPDATE or DELETE.

## Critical Column Semantics & Data Hygiene
- **`action_cd` (`STRING`):** `MENTOR_CALL`, `DEADLINE_EXTENSION`, `PAYMENT_PLAN_REVIEW`, `PEER_BUDDY`, `RECORDING_DIGEST`.
- **`policy_ref` (`STRING`):** always `NA-POL-2026-07`.
- **`actor_id` (`STRING`):** who or what logged it (for example `adk-dropout-radar`).

## Verified SQL Example
```sql
SELECT action_cd, COUNT(*) AS actions, COUNT(DISTINCT learner_id) AS learners
FROM `dropout_radar_ds.interventions`
GROUP BY action_cd ORDER BY actions DESC;
```

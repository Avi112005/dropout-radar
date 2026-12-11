---
type: context-set
title: Nimbus Academy Dropout Radar Context Set
description: Authoritative semantic context grounding AI agents on the dropout_radar_ds BigQuery tables and Nimbus Academy learner-success policies.
status: active
verified: "2026-12-11"
sources:
  - documents/policies/learner-rescue-playbook.md
  - documents/concepts/dropout-definition.md
---

# Nimbus Academy Dropout Radar — Root Router

Nimbus Academy (fictional) runs 8-week, cohort-based tech courses with two live
sessions and one graded assignment per week. This context set explains the
coded columns, KPI definitions and rescue policy an agent needs before it
writes SQL or takes an action on `dropout_radar_ds`.

## Navigation
- **[Data Assets Index](./assets.md)** — table grain, coded-column decodings, joins, verified SQL.
- **[Concepts & Policies Index](./documents.md)** — KPI definitions and the rescue playbook.

## Critical Guardrails
1. **`plan_cd` is a category, not a number.** 1 = Paid upfront, 2 = EMI installments,
   3 = Scholarship, 4 = Free audit. Never average it or compare it with `>`/`<`.
2. **`attended_flg = 'R'` counts as engagement** (the learner watched the recording).
   An *engaged session* is `attended_flg IN ('Y','R') AND watch_minutes BETWEEN 20 AND 600`.
3. **`watch_minutes = 9999` is a telemetry glitch.** Exclude values above 600.
4. **`late_flg = 'X'` is an excused extension, not late.** Late means `late_flg = 'Y'` only.
5. **`dropped_out` is NULL for ACTIVE cohorts** — the outcome is unknown until the cohort ends.
   Use `learner_risk_scores.dropout_probability` for active learners.
6. **Early-warning features may only use weeks 1-3** (see the dropout charter).
7. **Rescue actions follow policy NA-POL-2026-07** and are written only through the gated
   `log_rescue_action` tool. Free-audit learners (`plan_cd = 4`) never get human-time actions.

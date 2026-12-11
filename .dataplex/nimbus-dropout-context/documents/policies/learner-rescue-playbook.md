---
type: policy
title: Learner Rescue Playbook (NA-POL-2026-07)
description: Which rescue actions may be logged for which learners. Enforced inside the gated log_rescue_action tool.
verified: "2026-12-11"
---

# Learner Rescue Playbook — NA-POL-2026-07

Rescue actions are logged in `dropout_radar_ds.interventions` **only** through the gated MCP tool
`log_rescue_action`, after a human has confirmed the specific learner and action.

## Allowed actions

| `action_cd` | Who is eligible | Notes |
|---|---|---|
| `MENTOR_CALL` | `plan_cd` 1, 2 or 3 **and** risk band HIGH or MEDIUM | Scholarship (`plan_cd` 3) + HIGH: must happen within **48 hours** of scoring. |
| `DEADLINE_EXTENSION` | `plan_cd` 1, 2 or 3 **and** risk band HIGH or MEDIUM | Logged as an excused extension (`late_flg = 'X'`) on the next assignment. |
| `PAYMENT_PLAN_REVIEW` | `plan_cd` 2 (EMI) only | Any risk band. Use when payment tickets appear. |
| `PEER_BUDDY` | everyone in ACTIVE cohorts | Any plan, any band. |
| `RECORDING_DIGEST` | everyone in ACTIVE cohorts | Weekly summary of recordings; best for employed learners. |

## Hard rules
1. **Free-audit learners (`plan_cd` 4) never receive human-time actions** (`MENTOR_CALL`, `DEADLINE_EXTENSION`).
2. The same action is not logged twice for the same learner within **7 days**.
3. Every row carries `policy_ref = 'NA-POL-2026-07'` and the `actor_id` that logged it.
4. The agent must name the learner and the action and wait for an explicit "yes" before calling the tool.

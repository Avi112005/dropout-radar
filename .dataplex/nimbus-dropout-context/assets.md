---
type: knowledge-base-index
title: Dropout Radar Data Assets
description: Index of dropout_radar_ds tables and views with grain and purpose.
verified: "2026-12-11"
---

# Data Assets Index (`dropout_radar_ds`, location `US`)

| Asset | Grain | Context |
|---|---|---|
| `cohorts` | one row per cohort | [cohorts.md](./assets/bigquery/dropout_radar_ds/cohorts.md) |
| `learners` | one row per learner (one cohort each) | [learners.md](./assets/bigquery/dropout_radar_ds/learners.md) |
| `session_attendance` | one row per learner per live session (2 / week) | [session_attendance.md](./assets/bigquery/dropout_radar_ds/session_attendance.md) |
| `assignment_submissions` | one row per submitted weekly assignment | [assignment_submissions.md](./assets/bigquery/dropout_radar_ds/assignment_submissions.md) |
| `support_tickets` | one row per support ticket | [support_tickets.md](./assets/bigquery/dropout_radar_ds/support_tickets.md) |
| `learner_risk_scores` | one row per learner in ACTIVE cohorts (scored) | [learner_risk_scores.md](./assets/bigquery/dropout_radar_ds/learner_risk_scores.md) |
| `interventions` | one row per logged rescue action (append-only) | [interventions.md](./assets/bigquery/dropout_radar_ds/interventions.md) |

Join keys: `learners.cohort_id → cohorts.cohort_id`; every activity table joins on `learner_id`.

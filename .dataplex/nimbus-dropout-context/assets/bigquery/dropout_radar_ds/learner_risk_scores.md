---
type: table-context
title: dropout_radar_ds.learner_risk_scores
description: BigQuery ML dropout probability, risk band and top Shapley drivers for every learner in ACTIVE cohorts.
sources:
  - ../../../documents/concepts/dropout-risk-band.md
verified: "2026-12-11"
---

# Table Context: `dropout_radar_ds.learner_risk_scores`

## Grain & Primary Key
- One row per `learner_id` in ACTIVE cohorts with `weeks_completed >= 3`. Rebuilt by `infra/03_train_models.sh`.

## Critical Column Semantics & Data Hygiene
- **`dropout_probability` (`FLOAT64`, 0-1):** probability the learner drops out, from `dropout_model` (BOOSTED_TREE).
- **`risk_band` (`STRING`):** `HIGH` (>= 0.60), `MEDIUM` (0.35-0.60), `LOW` (< 0.35).
- **`top_drivers` (`ARRAY<STRUCT<feature STRING, attribution FLOAT64>>`):** the 3 features with the largest
  absolute Shapley attribution for this learner. Explain them with the learner's actual feature values.
- **`plan_cd` (`STRING` here):** same codes as `learners.plan_cd` but cast to STRING (`'1'`-`'4'`).

## Verified SQL Example
```sql
SELECT learner_id, cohort_id, dropout_probability, risk_band,
       (SELECT STRING_AGG(d.feature, ', ') FROM UNNEST(top_drivers) d) AS drivers
FROM `dropout_radar_ds.learner_risk_scores`
WHERE risk_band = 'HIGH' AND plan_cd = '3'
ORDER BY dropout_probability DESC
LIMIT 10;
```

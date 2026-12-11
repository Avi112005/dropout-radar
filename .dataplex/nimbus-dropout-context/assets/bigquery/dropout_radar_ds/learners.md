---
type: table-context
title: dropout_radar_ds.learners
description: One row per enrolled learner with plan, acquisition channel, background and (for finished cohorts) the dropout outcome.
sources:
  - ../../../documents/concepts/dropout-definition.md
verified: "2026-12-11"
---

# Table Context: `dropout_radar_ds.learners`

## Grain & Primary Key
- One row per `learner_id` (`LRN-000001`…). Each learner belongs to exactly one `cohort_id` → `cohorts.cohort_id`.

## Critical Column Semantics & Data Hygiene
- **`plan_cd` (`INT64`, coded category):** `1` = Paid upfront, `2` = EMI installments, `3` = Scholarship, `4` = Free audit.
  Higher is **not** "more". Free-audit learners drop out most; scholarship learners are protected by a 48h SLA.
- **`acq_src_id` (`INT64`, coded category):** `11` = YouTube (organic), `12` = LinkedIn ad, `13` = Referral, `14` = College partnership, `15` = Webinar.
- **`employment_stat` (`STRING`):** `STU` = Student, `EMP` = Employed, `JOB` = Job seeker, `SLF` = Self-employed.
  Employed learners often watch recordings (`attended_flg = 'R'`) instead of live sessions — that is not disengagement.
- **`prior_exp_lvl` (`INT64`, ordinal 0-3):** 0 = none, 1 = beginner, 2 = intermediate, 3 = advanced.
- **`age_band` (`STRING`):** ~4% NULL. Treat NULL as `'UNKNOWN'`; never drop the row.
- **`dropped_out` (`INT64`):** `1` = dropped out, `0` = completed engagement. **NULL for ACTIVE and UPCOMING cohorts** (outcome not known yet).

## Verified SQL Example
```sql
-- Dropout rate by payment plan for finished cohorts
SELECT
  CASE plan_cd WHEN 1 THEN 'Paid upfront' WHEN 2 THEN 'EMI' WHEN 3 THEN 'Scholarship' WHEN 4 THEN 'Free audit' END AS plan,
  COUNT(*) AS learners,
  ROUND(AVG(dropped_out), 3) AS dropout_rate
FROM `dropout_radar_ds.learners`
WHERE dropped_out IS NOT NULL
GROUP BY plan
ORDER BY dropout_rate DESC;
```

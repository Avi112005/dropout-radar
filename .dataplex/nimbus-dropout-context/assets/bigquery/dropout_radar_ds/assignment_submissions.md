---
type: table-context
title: dropout_radar_ds.assignment_submissions
description: One row per submitted weekly assignment with score and lateness flag.
sources:
  - ../../../documents/concepts/late-submission.md
verified: "2026-12-11"
---

# Table Context: `dropout_radar_ds.assignment_submissions`

## Grain & Primary Key
- One row per `submission_id`; at most one per (`learner_id`, `week_no`). A missing row = not submitted.

## Critical Column Semantics & Data Hygiene
- **`late_flg` (`STRING`, coded):** `N` = on time, `Y` = late, `X` = **excused extension (NOT late)**.
- **`score` (`FLOAT64`, 0-100):** ~5% NULL = not graded yet. Use `AVG(score)` (ignores NULL); never treat NULL as 0.

## Verified SQL Example
```sql
SELECT learner_id, COUNT(*) AS submitted, COUNTIF(late_flg = 'Y') AS late, ROUND(AVG(score), 1) AS avg_score
FROM `dropout_radar_ds.assignment_submissions`
WHERE week_no BETWEEN 1 AND 3
GROUP BY learner_id;
```

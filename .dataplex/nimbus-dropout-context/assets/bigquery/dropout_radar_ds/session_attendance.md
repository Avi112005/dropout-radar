---
type: table-context
title: dropout_radar_ds.session_attendance
description: One row per learner per live session (two per week) with attendance flag and watch time.
sources:
  - ../../../documents/concepts/engaged-session.md
verified: "2026-12-11"
---

# Table Context: `dropout_radar_ds.session_attendance`

## Grain & Primary Key
- One row per `attendance_id`; unique on (`learner_id`, `week_no`, `session_date`).

## Critical Column Semantics & Data Hygiene
- **`attended_flg` (`STRING`, coded):** `Y` = attended live, `R` = watched the **recording** later, `N` = missed.
  `R` **is engagement**. Counting only `Y` wrongly flags employed learners as disengaged.
- **`watch_minutes` (`INT64`):** minutes watched. `9999` = telemetry glitch (~0.5% of rows) — exclude values above 600.
  Under 20 minutes does not count as an engaged session.
- **`week_no` (`INT64`):** course week 1-8.

## Verified SQL Example
```sql
-- Engaged sessions per learner in the early-warning window
SELECT learner_id,
       COUNTIF(attended_flg IN ('Y','R') AND watch_minutes BETWEEN 20 AND 600) AS engaged_sessions_w1_3
FROM `dropout_radar_ds.session_attendance`
WHERE week_no BETWEEN 1 AND 3
GROUP BY learner_id;
```

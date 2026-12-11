---
type: table-context
title: dropout_radar_ds.cohorts
description: One row per 8-week course cohort with track, schedule, delivery mode, seats and lifecycle status.
verified: "2026-12-11"
---

# Table Context: `dropout_radar_ds.cohorts`

## Grain & Primary Key
- One row per `cohort_id` (format `<TRACK>-<YYMMDD start>`, e.g. `AI_ENG-261109`).

## Critical Column Semantics & Data Hygiene
- **`track` (`STRING`):** `AI_ENG` = AI Engineering, `DATA_AN` = Data Analytics, `WEB_DEV` = Web Development, `CLOUD_OPS` = Cloud Ops.
- **`delivery_mode_cd` (`INT64`, coded category):** `1` = Weekday-evening live, `2` = Weekend live, `3` = Self-paced with one weekly live.
- **`status` (`STRING`):** `COMPLETED` (all 8 weeks done), `ACTIVE` (running now), `UPCOMING` (enrolling).
- **`weeks_completed` (`INT64`):** finished weeks as of the snapshot. Only cohorts with `weeks_completed >= 3` can be scored.
- **`seats` (`INT64`):** capacity. Seat fill = learners / seats.

## Verified SQL Example
```sql
SELECT c.cohort_id, c.track, c.seats, COUNT(l.learner_id) AS enrolled,
       ROUND(COUNT(l.learner_id) / c.seats, 2) AS seat_fill
FROM `dropout_radar_ds.cohorts` c
LEFT JOIN `dropout_radar_ds.learners` l USING (cohort_id)
WHERE c.status = 'UPCOMING'
GROUP BY c.cohort_id, c.track, c.seats
ORDER BY c.cohort_id;
```

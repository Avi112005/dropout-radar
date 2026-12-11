---
type: table-context
title: dropout_radar_ds.support_tickets
description: One row per learner support ticket with category, resolution time and satisfaction.
verified: "2026-12-11"
---

# Table Context: `dropout_radar_ds.support_tickets`

## Grain & Primary Key
- One row per `ticket_id`, joined to `learners` on `learner_id`.

## Critical Column Semantics & Data Hygiene
- **`issue_category` (`STRING`):** `Payment`, `Technical`, `Content_Difficulty`, `Schedule_Conflict`, `Mentor`, `Refund_Request`.
  `Content_Difficulty` and `Refund_Request` are strong dropout signals; `Payment` matters for EMI learners.
- **`resolution_hours` (`FLOAT64`):** ~1% negative values from clock skew — exclude `< 0`.
- **`csat_score` (`FLOAT64`, 1-5):** ~6% NULL (survey not answered). Never impute as 0.

## Verified SQL Example
```sql
SELECT issue_category, COUNT(*) AS tickets,
       ROUND(AVG(IF(resolution_hours >= 0, resolution_hours, NULL)), 1) AS avg_resolution_h,
       ROUND(AVG(csat_score), 2) AS avg_csat
FROM `dropout_radar_ds.support_tickets`
GROUP BY issue_category ORDER BY tickets DESC;
```

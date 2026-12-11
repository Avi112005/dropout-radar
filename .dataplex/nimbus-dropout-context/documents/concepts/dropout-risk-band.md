---
type: concept
title: Dropout Risk Band
description: Thresholds that turn the model's dropout probability into HIGH / MEDIUM / LOW bands.
verified: "2026-12-11"
---

# Dropout Risk Band

| Band | `dropout_probability` | Meaning |
|---|---|---|
| HIGH | >= 0.60 | Act this week. Scholarship learners: mentor call within 48h. |
| MEDIUM | 0.35 - 0.60 | Light-touch nudges (peer buddy, recording digest). |
| LOW | < 0.35 | No action. |

The bands are computed in `sql/03_score_active_learners.sql` and stored in `learner_risk_scores.risk_band`.

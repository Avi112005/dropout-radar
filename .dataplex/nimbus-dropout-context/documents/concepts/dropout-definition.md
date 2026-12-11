---
type: concept
title: Dropout Definition & Early-Warning Window
description: Official Nimbus Academy definition of a dropout and the leakage-safe feature window for the dropout model.
verified: "2026-12-11"
---

# Dropout Definition & Early-Warning Window

- **Dropout (`learners.dropped_out = 1`):** a learner in a COMPLETED cohort with **no engaged session and
  no submission in the last three course weeks (weeks 6-8)**.
- **Early-warning window:** cohort **weeks 1-3**. Model features may only use activity from weeks 1-3.
  Using later weeks leaks the outcome into the features and inflates accuracy.
- **Scoring:** only ACTIVE cohorts with `weeks_completed >= 3` are scored; their outcome is still unknown.
- **Evaluation:** time-based split — train on cohorts starting before 2026-06-01, evaluate on later completed cohorts.

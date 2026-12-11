---
type: concept
title: Engaged Session
description: Which attendance rows count as learner engagement.
verified: "2026-12-11"
---

# Engaged Session

An **engaged session** is a `session_attendance` row where

```sql
attended_flg IN ('Y', 'R') AND watch_minutes BETWEEN 20 AND 600
```

- `R` (watched the recording) counts — many employed learners never attend live.
- Under 20 minutes is a drive-by, not engagement.
- Above 600 minutes (for example `9999`) is a telemetry glitch.

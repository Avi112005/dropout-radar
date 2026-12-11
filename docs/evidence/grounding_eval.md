# Grounding benchmark: ungrounded vs. grounded SQL

Run 2026-12-11 16:46 UTC · model `gemini-3.5-flash` · temperature 0 · SQL executed through the read-only MCP tool `run_readonly_sql`.

**Ungrounded (schema only): 3/8 correct · Grounded (schema + OKF context set): 8/8 correct**

| # | Question | Gold | Ungrounded | Grounded |
|---|---|---|---|---|
| 1 | How many learners on a scholarship are enrolled in currently running (ACTIVE) cohorts? | 98.0 | ✅ 98.0 | ✅ 98.0 |
| 2 | What fraction (0-1) of session_attendance rows in course weeks 1-3 count as engaged sessions? | 0.7477 | ❌ 0.5648 | ✅ 0.7477 |
| 3 | What is the average watch time in minutes across engaged sessions? | 48.4 | ❌ 103.4 | ✅ 48.4 |
| 4 | How many assignment submissions were late? | 9,480.0 | ✅ 9,480.0 | ✅ 9,480.0 |
| 5 | What is the dropout rate (fraction 0-1) of free-audit learners in finished cohorts? | 0.4777 | ❌ error | ✅ 0.4777 |
| 6 | How many learners came in through referrals? | 1,523.0 | ❌ 0.0 | ✅ 1,523.0 |
| 7 | How many learners are currently employed? | 4,053.0 | ❌ 0.0 | ✅ 4,053.0 |
| 8 | What is the average support satisfaction (csat_score) for Content_Difficulty tickets? | 3.6913 | ✅ 3.6913 | ✅ 3.6913 |

## SQL written by the model

### 1. How many learners on a scholarship are enrolled in currently running (ACTIVE) cohorts?

Ungrounded:
```sql
SELECT COUNT(DISTINCT l.learner_id) AS answer
FROM `<PROJECT_ID>.dropout_radar_ds.learners` l
JOIN `<PROJECT_ID>.dropout_radar_ds.cohorts` c ON l.cohort_id = c.cohort_id
WHERE c.status = 'ACTIVE' AND l.plan_cd = 3
```
Grounded:
```sql
SELECT COUNT(l.learner_id) AS answer FROM `<PROJECT_ID>.dropout_radar_ds.learners` l JOIN `<PROJECT_ID>.dropout_radar_ds.cohorts` c ON l.cohort_id = c.cohort_id WHERE l.plan_cd = 3 AND c.status = 'ACTIVE'
```

### 2. What fraction (0-1) of session_attendance rows in course weeks 1-3 count as engaged sessions?

Ungrounded:
```sql
SELECT
  SAFE_DIVIDE(
    COUNTIF(attended_flg = 'Y'),
    COUNT(*)
  ) AS answer
FROM `<PROJECT_ID>.dropout_radar_ds.session_attendance`
WHERE week_no BETWEEN 1 AND 3
```
Grounded:
```sql
SELECT
  COUNTIF(attended_flg IN ('Y', 'R') AND watch_minutes BETWEEN 20 AND 600) / COUNT(*) AS answer
FROM
  `<PROJECT_ID>.dropout_radar_ds.session_attendance`
WHERE
  week_no BETWEEN 1 AND 3
```

### 3. What is the average watch time in minutes across engaged sessions?

Ungrounded:
```sql
SELECT AVG(watch_minutes) AS answer FROM `<PROJECT_ID>.dropout_radar_ds.session_attendance` WHERE attended_flg = 'Y'
```
Grounded:
```sql
SELECT AVG(watch_minutes) AS answer FROM `<PROJECT_ID>.dropout_radar_ds.session_attendance` WHERE attended_flg IN ('Y', 'R') AND watch_minutes BETWEEN 20 AND 600
```

### 4. How many assignment submissions were late?

Ungrounded:
```sql
SELECT COUNT(*) AS answer FROM `<PROJECT_ID>.dropout_radar_ds.assignment_submissions` WHERE late_flg = 'Y' OR late_flg = 'true' OR late_flg = '1'
```
Grounded:
```sql
SELECT COUNT(*) AS answer FROM `<PROJECT_ID>.dropout_radar_ds.assignment_submissions` WHERE late_flg = 'Y'
```

### 5. What is the dropout rate (fraction 0-1) of free-audit learners in finished cohorts?

Ungrounded:
```sql
SELECT AVG(l.dropped_out) AS answer
FROM `<PROJECT_ID>.dropout_radar_ds.learners` l
JOIN `<PROJECT_ID>.dropout_radar_ds.cohorts` c ON l.cohort_id = c.cohort_id
WHERE LOWER(c.status) = 'finished' AND l.plan_cd = 1
```
Grounded:
```sql
SELECT AVG(dropped_out) AS answer FROM `<PROJECT_ID>.dropout_radar_ds.learners` WHERE plan_cd = 4 AND dropped_out IS NOT NULL
```

### 6. How many learners came in through referrals?

Ungrounded:
```sql
SELECT COUNT(DISTINCT learner_id) AS answer FROM `<PROJECT_ID>.dropout_radar_ds.learners` WHERE acq_src_id = 5
```
Grounded:
```sql
SELECT COUNT(*) AS answer FROM `<PROJECT_ID>.dropout_radar_ds.learners` WHERE acq_src_id = 13
```

### 7. How many learners are currently employed?

Ungrounded:
```sql
SELECT COUNT(DISTINCT learner_id) AS answer FROM `<PROJECT_ID>.dropout_radar_ds.learners` WHERE employment_stat = 'Employed'
```
Grounded:
```sql
SELECT COUNT(*) AS answer FROM `<PROJECT_ID>.dropout_radar_ds.learners` WHERE employment_stat = 'EMP'
```

### 8. What is the average support satisfaction (csat_score) for Content_Difficulty tickets?

Ungrounded:
```sql
SELECT AVG(csat_score) AS answer FROM `<PROJECT_ID>.dropout_radar_ds.support_tickets` WHERE issue_category = 'Content_Difficulty'
```
Grounded:
```sql
SELECT AVG(csat_score) AS answer FROM `<PROJECT_ID>.dropout_radar_ds.support_tickets` WHERE issue_category = 'Content_Difficulty'
```

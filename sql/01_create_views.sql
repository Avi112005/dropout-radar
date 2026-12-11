-- Dropout Radar: analytics views for Nimbus Academy.
-- Placeholders {{PROJECT_ID}} / {{BQ_DATASET}} are substituted by infra/02_load_dataset.sh.
--
-- Business rules applied here are documented in context/ (OKF v0.2 bundle):
--   * Engaged session  = attended_flg IN ('Y','R') AND watch_minutes BETWEEN 20 AND 600
--                        ('R' = watched the recording; 9999 minutes = telemetry glitch)
--   * Late submission  = late_flg = 'Y' only ('X' = excused extension, NOT late)
--   * Early-warning window = cohort weeks 1-3 (features may ONLY use weeks 1-3,
--     otherwise the model leaks the outcome)
--   * Coded columns (plan_cd, acq_src_id, delivery_mode_cd, prior_exp_lvl) are
--     categories, so they are cast to STRING for BigQuery ML.

CREATE OR REPLACE VIEW `{{PROJECT_ID}}.{{BQ_DATASET}}.v_learner_features`
OPTIONS (description = 'One row per learner in cohorts with >= 3 finished weeks. Early-warning features from weeks 1-3 only, plus the dropped_out label (NULL for ACTIVE cohorts).')
AS
WITH att AS (
  SELECT
    learner_id,
    COUNTIF(attended_flg = 'Y') AS live_sessions_w1_3,
    COUNTIF(attended_flg = 'R' AND watch_minutes BETWEEN 20 AND 600) AS recording_views_w1_3,
    COUNTIF(attended_flg IN ('Y', 'R') AND watch_minutes BETWEEN 20 AND 600) AS engaged_sessions_w1_3,
    COUNTIF(attended_flg = 'N') AS missed_sessions_w1_3,
    AVG(IF(attended_flg IN ('Y', 'R') AND watch_minutes <= 600, watch_minutes, NULL)) AS avg_watch_minutes,
    COUNTIF(week_no = 3 AND attended_flg IN ('Y', 'R') AND watch_minutes BETWEEN 20 AND 600)
      - COUNTIF(week_no = 1 AND attended_flg IN ('Y', 'R') AND watch_minutes BETWEEN 20 AND 600) AS engagement_trend
  FROM `{{PROJECT_ID}}.{{BQ_DATASET}}.session_attendance`
  WHERE week_no BETWEEN 1 AND 3
  GROUP BY learner_id
),
sub AS (
  SELECT
    learner_id,
    COUNT(*) AS submissions_w1_3,
    AVG(score) AS avg_score_w1_3,
    COUNTIF(late_flg = 'Y') AS late_submissions_w1_3,
    COUNTIF(score IS NULL) AS ungraded_w1_3
  FROM `{{PROJECT_ID}}.{{BQ_DATASET}}.assignment_submissions`
  WHERE week_no BETWEEN 1 AND 3
  GROUP BY learner_id
),
tkt AS (
  SELECT
    t.learner_id,
    COUNT(*) AS tickets_w1_3,
    COUNTIF(t.issue_category = 'Payment') AS payment_tickets_w1_3,
    COUNTIF(t.issue_category = 'Content_Difficulty') AS difficulty_tickets_w1_3,
    COUNTIF(t.issue_category = 'Schedule_Conflict') AS schedule_tickets_w1_3,
    COUNTIF(t.issue_category = 'Refund_Request') AS refund_requests_w1_3,
    AVG(t.csat_score) AS avg_csat_w1_3
  FROM `{{PROJECT_ID}}.{{BQ_DATASET}}.support_tickets` t
  JOIN `{{PROJECT_ID}}.{{BQ_DATASET}}.learners` l USING (learner_id)
  JOIN `{{PROJECT_ID}}.{{BQ_DATASET}}.cohorts` c USING (cohort_id)
  WHERE t.created_date BETWEEN c.start_date AND DATE_ADD(c.start_date, INTERVAL 20 DAY)
  GROUP BY t.learner_id
)
SELECT
  l.learner_id,
  l.cohort_id,
  c.track,
  c.status AS cohort_status,
  c.weeks_completed,
  CAST(c.delivery_mode_cd AS STRING) AS delivery_mode_cd,
  CAST(l.plan_cd AS STRING) AS plan_cd,
  CAST(l.acq_src_id AS STRING) AS acq_src_id,
  l.employment_stat,
  CAST(l.prior_exp_lvl AS STRING) AS prior_exp_lvl,
  l.region,
  COALESCE(l.age_band, 'UNKNOWN') AS age_band,
  l.email_opt_in,
  DATE_DIFF(c.start_date, l.signup_date, DAY) AS signup_lead_days,
  COALESCE(att.live_sessions_w1_3, 0) AS live_sessions_w1_3,
  COALESCE(att.recording_views_w1_3, 0) AS recording_views_w1_3,
  COALESCE(att.engaged_sessions_w1_3, 0) AS engaged_sessions_w1_3,
  COALESCE(att.missed_sessions_w1_3, 0) AS missed_sessions_w1_3,
  att.avg_watch_minutes,
  COALESCE(att.engagement_trend, 0) AS engagement_trend,
  COALESCE(sub.submissions_w1_3, 0) AS submissions_w1_3,
  sub.avg_score_w1_3,
  COALESCE(sub.late_submissions_w1_3, 0) AS late_submissions_w1_3,
  COALESCE(tkt.tickets_w1_3, 0) AS tickets_w1_3,
  COALESCE(tkt.payment_tickets_w1_3, 0) AS payment_tickets_w1_3,
  COALESCE(tkt.difficulty_tickets_w1_3, 0) AS difficulty_tickets_w1_3,
  COALESCE(tkt.schedule_tickets_w1_3, 0) AS schedule_tickets_w1_3,
  COALESCE(tkt.refund_requests_w1_3, 0) AS refund_requests_w1_3,
  tkt.avg_csat_w1_3,
  l.dropped_out
FROM `{{PROJECT_ID}}.{{BQ_DATASET}}.learners` l
JOIN `{{PROJECT_ID}}.{{BQ_DATASET}}.cohorts` c USING (cohort_id)
LEFT JOIN att USING (learner_id)
LEFT JOIN sub USING (learner_id)
LEFT JOIN tkt USING (learner_id)
WHERE c.weeks_completed >= 3;

-- Weekly signups per track (zero-filled) for ARIMA_PLUS demand forecasting.
CREATE OR REPLACE VIEW `{{PROJECT_ID}}.{{BQ_DATASET}}.v_weekly_signups`
OPTIONS (description = 'Signups per track per ISO week (Monday), zero-filled, for enrollment forecasting.')
AS
WITH weeks AS (
  SELECT week_start
  FROM UNNEST(GENERATE_DATE_ARRAY(
    DATE_TRUNC((SELECT MIN(signup_date) FROM `{{PROJECT_ID}}.{{BQ_DATASET}}.learners`), WEEK(MONDAY)),
    DATE_TRUNC(DATE_SUB((SELECT MAX(signup_date) FROM `{{PROJECT_ID}}.{{BQ_DATASET}}.learners`), INTERVAL 7 DAY), WEEK(MONDAY)),
    INTERVAL 1 WEEK)) AS week_start
),
tracks AS (SELECT DISTINCT track FROM `{{PROJECT_ID}}.{{BQ_DATASET}}.cohorts`),
counts AS (
  SELECT c.track, DATE_TRUNC(l.signup_date, WEEK(MONDAY)) AS week_start, COUNT(*) AS signups
  FROM `{{PROJECT_ID}}.{{BQ_DATASET}}.learners` l
  JOIN `{{PROJECT_ID}}.{{BQ_DATASET}}.cohorts` c USING (cohort_id)
  GROUP BY 1, 2
)
SELECT t.track, w.week_start, COALESCE(n.signups, 0) AS signups
FROM weeks w
CROSS JOIN tracks t
LEFT JOIN counts n USING (track, week_start);

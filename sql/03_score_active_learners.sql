-- Dropout Radar: score every learner in ACTIVE cohorts (>= 3 finished weeks)
-- with per-learner Shapley explanations, and materialize the result so the
-- agents read a cheap, stable table instead of re-running ML.EXPLAIN_PREDICT.
--
-- Risk bands (documented in context/documents/concepts/dropout-risk-band.md):
--   HIGH   >= 0.60   MEDIUM 0.35 - 0.60   LOW < 0.35

CREATE OR REPLACE TABLE `{{PROJECT_ID}}.{{BQ_DATASET}}.learner_risk_scores`
OPTIONS (description = 'Dropout probability + top Shapley drivers for learners in ACTIVE cohorts. Rebuilt by infra/03_train_models.sh.')
AS
WITH scored AS (
  SELECT *
  FROM ML.EXPLAIN_PREDICT(
    MODEL `{{PROJECT_ID}}.{{BQ_DATASET}}.dropout_model`,
    (
      -- Explicit projection (gcp-bq-ds-workflow cost_hygiene): identifiers pass through,
      -- every other column is a model feature from weeks 1-3.
      SELECT
        learner_id, cohort_id, track, delivery_mode_cd, plan_cd, acq_src_id, employment_stat,
        prior_exp_lvl, region, age_band, email_opt_in, signup_lead_days,
        live_sessions_w1_3, recording_views_w1_3, engaged_sessions_w1_3, missed_sessions_w1_3,
        avg_watch_minutes, engagement_trend, submissions_w1_3, avg_score_w1_3,
        late_submissions_w1_3, tickets_w1_3, payment_tickets_w1_3, difficulty_tickets_w1_3,
        schedule_tickets_w1_3, refund_requests_w1_3, avg_csat_w1_3
      FROM `{{PROJECT_ID}}.{{BQ_DATASET}}.v_learner_features`
      WHERE cohort_status = 'ACTIVE'
    ),
    STRUCT(5 AS top_k_features)
  )
)
SELECT
  s.learner_id,
  s.cohort_id,
  s.track,
  s.plan_cd,
  s.employment_stat,
  s.engaged_sessions_w1_3,
  s.recording_views_w1_3,
  s.submissions_w1_3,
  ROUND(s.avg_score_w1_3, 1) AS avg_score_w1_3,
  s.late_submissions_w1_3,
  s.tickets_w1_3,
  s.payment_tickets_w1_3,
  s.difficulty_tickets_w1_3,
  ROUND(
    IF(s.predicted_dropped_out = 1, s.probability, 1 - s.probability), 4
  ) AS dropout_probability,
  CASE
    WHEN IF(s.predicted_dropped_out = 1, s.probability, 1 - s.probability) >= 0.60 THEN 'HIGH'
    WHEN IF(s.predicted_dropped_out = 1, s.probability, 1 - s.probability) >= 0.35 THEN 'MEDIUM'
    ELSE 'LOW'
  END AS risk_band,
  ARRAY(
    SELECT AS STRUCT a.feature, ROUND(a.attribution, 4) AS attribution
    FROM UNNEST(s.top_feature_attributions) a
    ORDER BY ABS(a.attribution) DESC
    LIMIT 3
  ) AS top_drivers,
  CURRENT_TIMESTAMP() AS scored_at
FROM scored s;

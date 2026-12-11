-- Dropout Radar: explainable early-warning dropout classifier (BigQuery ML).
--
-- Guardrails (from the gcp-bq-ds-workflow skill):
--   * ENABLE_GLOBAL_EXPLAIN = TRUE  -> Shapley-based global + per-learner explanations
--   * AUTO_CLASS_WEIGHTS   = TRUE  -> ~29% positive class, avoid majority-class bias
--   * Time-based split (CUSTOM)     -> train on older cohorts, evaluate on the most
--                                      recent completed cohorts (no future leakage)
--   * Features come from v_learner_features, which only uses weeks 1-3.
--   * Identifiers and lifecycle columns are excluded from training.

CREATE OR REPLACE MODEL `{{PROJECT_ID}}.{{BQ_DATASET}}.dropout_model`
OPTIONS (
  model_type = 'BOOSTED_TREE_CLASSIFIER',
  input_label_cols = ['dropped_out'],
  enable_global_explain = TRUE,
  auto_class_weights = TRUE,
  data_split_method = 'CUSTOM',
  data_split_col = 'is_eval',
  max_iterations = 60,
  early_stop = TRUE,
  learn_rate = 0.1,
  max_tree_depth = 6,
  subsample = 0.85
) AS
SELECT
  f.* EXCEPT (learner_id, cohort_id, cohort_status, weeks_completed),
  c.start_date >= DATE '2026-06-01' AS is_eval
FROM `{{PROJECT_ID}}.{{BQ_DATASET}}.v_learner_features` f
JOIN `{{PROJECT_ID}}.{{BQ_DATASET}}.cohorts` c USING (cohort_id)
WHERE f.cohort_status = 'COMPLETED';

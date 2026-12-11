#!/usr/bin/env bash
# Stage 3: train the dropout classifier + signup forecast, score active learners.
# Every statement is dry-run first (zero cost) before it runs for real.
source "$(dirname "$0")/_common.sh"
BQ=(bq --project_id="${PROJECT_ID}" query --quiet --use_legacy_sql=false)

run_sql() { # file label
  echo "==> $2"
  local rendered; rendered="$(render_sql "$1")"
  if [[ "${SKIP_DRY_RUN:-0}" != "1" ]] && ! grep -q "CREATE OR REPLACE MODEL" <<<"${rendered}"; then
    "${BQ[@]}" --dry_run <<<"${rendered}" >/dev/null && echo "    dry run OK"
  fi
  "${BQ[@]}" <<<"${rendered}" >/dev/null
  echo "    done"
}

run_sql sql/02_train_dropout_model.sql "[1/3] Training BOOSTED_TREE dropout_model (~3-6 min)..."
echo "    Evaluation on held-out recent cohorts:"
"${BQ[@]}" --format=pretty "
SELECT ROUND(precision,3) AS precision, ROUND(recall,3) AS recall, ROUND(f1_score,3) AS f1,
       ROUND(accuracy,3) AS accuracy, ROUND(roc_auc,3) AS roc_auc
FROM ML.EVALUATE(MODEL \`${PROJECT_ID}.${BQ_DATASET}.dropout_model\`)"
echo "    Top global drivers:"
"${BQ[@]}" --format=pretty "
SELECT feature, ROUND(attribution,4) AS attribution
FROM ML.GLOBAL_EXPLAIN(MODEL \`${PROJECT_ID}.${BQ_DATASET}.dropout_model\`)
ORDER BY attribution DESC LIMIT 8"

run_sql sql/03_score_active_learners.sql "[2/3] Scoring ACTIVE cohorts with ML.EXPLAIN_PREDICT..."
"${BQ[@]}" --format=pretty "
SELECT risk_band, COUNT(*) AS learners, ROUND(AVG(dropout_probability),3) AS avg_prob
FROM \`${PROJECT_ID}.${BQ_DATASET}.learner_risk_scores\` GROUP BY risk_band ORDER BY avg_prob DESC"

run_sql sql/04_train_signup_forecast.sql "[3/3] Training ARIMA_PLUS signup forecast..."
"${BQ[@]}" --format=pretty "
SELECT track, ROUND(SUM(forecast_signups)) AS next_12w_signups
FROM \`${PROJECT_ID}.${BQ_DATASET}.signup_forecast\` GROUP BY track ORDER BY track"

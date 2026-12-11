#!/usr/bin/env bash
# Stage 2: generate the Nimbus Academy dataset and load it into BigQuery.
# Safe to re-run (tables use --replace; interventions table is kept).
source "$(dirname "$0")/_common.sh"
SEED="${SEED:-42}"
AS_OF="${AS_OF:-2026-12-11}"

echo "==> [1/4] Generating deterministic dataset (seed=${SEED}, as-of=${AS_OF})..."
"${PYTHON}" data/generate_learner_data.py --seed "${SEED}" --as-of "${AS_OF}"

echo "==> [2/4] Creating dataset ${PROJECT_ID}:${BQ_DATASET} (${BQ_LOCATION})..."
bq --project_id="${PROJECT_ID}" show "${PROJECT_ID}:${BQ_DATASET}" >/dev/null 2>&1 || \
bq --project_id="${PROJECT_ID}" mk --dataset --location="${BQ_LOCATION}" \
  --description="Dropout Radar: Nimbus Academy learner analytics (synthetic)" \
  "${PROJECT_ID}:${BQ_DATASET}"

load() { # table schema
  echo "    loading $1"
  bq --project_id="${PROJECT_ID}" load --quiet --source_format=CSV --skip_leading_rows=1 --replace \
    "${BQ_DATASET}.$1" "data/generated/$1.csv" "$2"
}
echo "==> [3/4] Loading tables..."
load cohorts "cohort_id:STRING,track:STRING,start_date:DATE,end_date:DATE,delivery_mode_cd:INT64,mentor_id:STRING,seats:INT64,status:STRING,weeks_completed:INT64"
load learners "learner_id:STRING,cohort_id:STRING,signup_date:DATE,region:STRING,age_band:STRING,plan_cd:INT64,acq_src_id:INT64,employment_stat:STRING,prior_exp_lvl:INT64,email_opt_in:INT64,dropped_out:INT64"
load session_attendance "attendance_id:STRING,learner_id:STRING,cohort_id:STRING,week_no:INT64,session_date:DATE,attended_flg:STRING,watch_minutes:INT64"
load assignment_submissions "submission_id:STRING,learner_id:STRING,cohort_id:STRING,week_no:INT64,due_ts:TIMESTAMP,submitted_ts:TIMESTAMP,score:FLOAT64,late_flg:STRING"
load support_tickets "ticket_id:STRING,learner_id:STRING,created_date:DATE,issue_category:STRING,resolution_hours:FLOAT64,csat_score:FLOAT64"

echo "==> [4/4] Creating views + interventions ledger..."
render_sql sql/01_create_views.sql | bq --project_id="${PROJECT_ID}" query --quiet --use_legacy_sql=false >/dev/null
bq --project_id="${PROJECT_ID}" query --quiet --use_legacy_sql=false "
CREATE TABLE IF NOT EXISTS \`${PROJECT_ID}.${BQ_DATASET}.interventions\` (
  intervention_id STRING NOT NULL,
  learner_id STRING NOT NULL,
  action_cd STRING NOT NULL,
  reason STRING,
  policy_ref STRING,
  actor_id STRING NOT NULL,
  created_at TIMESTAMP NOT NULL
) OPTIONS (description = 'Append-only ledger of learner rescue actions. Written ONLY by the gated MCP tool log_rescue_action.');" >/dev/null

echo "==> Row counts:"
bq --project_id="${PROJECT_ID}" query --use_legacy_sql=false --format=pretty "
SELECT 'cohorts' AS tbl, COUNT(*) AS row_count FROM \`${PROJECT_ID}.${BQ_DATASET}.cohorts\`
UNION ALL SELECT 'learners', COUNT(*) FROM \`${PROJECT_ID}.${BQ_DATASET}.learners\`
UNION ALL SELECT 'session_attendance', COUNT(*) FROM \`${PROJECT_ID}.${BQ_DATASET}.session_attendance\`
UNION ALL SELECT 'assignment_submissions', COUNT(*) FROM \`${PROJECT_ID}.${BQ_DATASET}.assignment_submissions\`
UNION ALL SELECT 'support_tickets', COUNT(*) FROM \`${PROJECT_ID}.${BQ_DATASET}.support_tickets\`
UNION ALL SELECT 'v_learner_features', COUNT(*) FROM \`${PROJECT_ID}.${BQ_DATASET}.v_learner_features\`
ORDER BY tbl"

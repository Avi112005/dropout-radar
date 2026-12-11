#!/usr/bin/env bash
# Deletes everything Dropout Radar created: the BigQuery dataset (tables, views, models)
# and the optional Cloud Run service + service account. Asks before deleting.
source "$(dirname "$0")/_common.sh"
SERVICE="${CLOUD_RUN_SERVICE:-dropout-radar}"
SA="${CLOUD_RUN_SA_NAME:-dropout-radar-sa}@${PROJECT_ID}.iam.gserviceaccount.com"
read -r -p "Delete dataset ${PROJECT_ID}:${BQ_DATASET} and Cloud Run service ${SERVICE}? [y/N] " ok
[[ "${ok}" =~ ^[Yy]$ ]] || { echo "Cancelled."; exit 0; }
bq --project_id="${PROJECT_ID}" rm -r -f -d "${PROJECT_ID}:${BQ_DATASET}" && echo "    dataset deleted"
gcloud run services delete "${SERVICE}" --project "${PROJECT_ID}" --region "${REGION}" --quiet 2>/dev/null && echo "    service deleted" || true
gcloud iam service-accounts delete "${SA}" --project "${PROJECT_ID}" --quiet 2>/dev/null && echo "    service account deleted" || true
echo "==> Clean."

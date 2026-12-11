#!/usr/bin/env bash
# Stage 5 (optional): deploy Dropout Radar to Cloud Run with a least-privilege service account.
# PRIVATE by default (requires IAM auth). Set ALLOW_PUBLIC=1 only if you accept that anyone
# with the URL can chat with the agents (Gemini cost) and request rescue actions.
source "$(dirname "$0")/_common.sh"
SERVICE="${CLOUD_RUN_SERVICE:-dropout-radar}"
SA_NAME="${CLOUD_RUN_SA_NAME:-dropout-radar-sa}"
SA="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

echo "==> Service account ${SA}"
gcloud iam service-accounts describe "${SA}" --project "${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "${SA_NAME}" --project "${PROJECT_ID}" --display-name "Dropout Radar runtime"
for ROLE in roles/bigquery.jobUser roles/bigquery.dataEditor roles/aiplatform.user roles/serviceusage.serviceUsageConsumer; do
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" --member "serviceAccount:${SA}" \
    --role "${ROLE}" --condition=None --quiet >/dev/null
done

AUTH_FLAG="--no-allow-unauthenticated"
[[ "${ALLOW_PUBLIC:-0}" == "1" ]] && AUTH_FLAG="--allow-unauthenticated"

echo "==> Building and deploying ${SERVICE} (${AUTH_FLAG})..."
gcloud run deploy "${SERVICE}" --source . --project "${PROJECT_ID}" --region "${REGION}" \
  --service-account "${SA}" ${AUTH_FLAG} --memory 2Gi --cpu 2 --timeout 300 --max-instances 2 \
  --set-env-vars "PROJECT_ID=${PROJECT_ID},BQ_DATASET=${BQ_DATASET},BQ_LOCATION=${BQ_LOCATION},GOOGLE_CLOUD_PROJECT=${PROJECT_ID},GOOGLE_CLOUD_LOCATION=global,GOOGLE_GENAI_USE_VERTEXAI=TRUE,GEMINI_MODEL=${GEMINI_MODEL:-gemini-3.5-flash}"

URL="$(gcloud run services describe "${SERVICE}" --project "${PROJECT_ID}" --region "${REGION}" --format='value(status.url)')"
echo "==> Deployed: ${URL}"
[[ "${AUTH_FLAG}" == "--no-allow-unauthenticated" ]] && \
  echo "    Private service. Open it with: gcloud run services proxy ${SERVICE} --region ${REGION} --port 8080"

#!/usr/bin/env bash
# Stage 1: enable APIs and grant least-privilege roles to the person running the lab.
source "$(dirname "$0")/_common.sh"
PRINCIPAL_EMAIL="${PRINCIPAL_EMAIL:?Set PRINCIPAL_EMAIL (user:you@example.com) in .env}"

echo "==> Active project: ${PROJECT_ID}"
gcloud config set project "${PROJECT_ID}" >/dev/null

echo "==> Enabling APIs (BigQuery, Gemini Enterprise Agent Platform, Knowledge Catalog, Cloud Run)..."
gcloud services enable \
  bigquery.googleapis.com \
  bigqueryconnection.googleapis.com \
  aiplatform.googleapis.com \
  cloudaicompanion.googleapis.com \
  dataplex.googleapis.com \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  --project "${PROJECT_ID}"

echo "==> Granting roles to ${PRINCIPAL_EMAIL} (--condition=None)..."
for ROLE in roles/bigquery.user roles/bigquery.dataEditor roles/aiplatform.user roles/serviceusage.serviceUsageConsumer; do
  echo "    ${ROLE}"
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="${PRINCIPAL_EMAIL}" --role="${ROLE}" --condition=None --quiet >/dev/null
done

echo "==> Pointing Application Default Credentials quota at ${PROJECT_ID} (used by ADK + MCP Toolbox)..."
gcloud auth application-default set-quota-project "${PROJECT_ID}" >/dev/null 2>&1 || \
  echo "    (skip) run 'gcloud auth application-default login' first if ADC is not set up"

echo "==> Done. IAM changes can take ~60s to propagate."

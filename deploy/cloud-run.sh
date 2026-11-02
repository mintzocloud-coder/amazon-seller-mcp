#!/usr/bin/env bash
set -euo pipefail
: "${GCP_PROJECT_ID:?Set GCP_PROJECT_ID}"
: "${GCP_REGION:?Set GCP_REGION}"
: "${GCP_SERVICE_ACCOUNT:?Set dedicated runtime service-account email}"
: "${GCP_SQL_INSTANCE:?Set project:region:instance for Cloud SQL}"
: "${BACKEND_IMAGE:?Set immutable Artifact Registry image reference}"
: "${RUNTIME_ENV_FILE:?Set path to reviewed nonsecret JSON (YAML subset) env config}"
# App must accept public HTTPS transport to support non-Google MCP clients;
# SDK validates OAuth bearer tokens on every MCP request. Worker is not exposed.
export DEPLOY_HOSTED_OAUTH=true
source "$(dirname "${BASH_SOURCE[0]}")/runtime-secrets.sh"

gcloud run deploy amazon-seller \
  --project "$GCP_PROJECT_ID" --region "$GCP_REGION" \
  --image "$BACKEND_IMAGE" --service-account "$GCP_SERVICE_ACCOUNT" \
  --add-cloudsql-instances "$GCP_SQL_INSTANCE" \
  --env-vars-file "$RUNTIME_ENV_FILE" \
  --set-secrets "$SECRET_BINDINGS" \
  --allow-unauthenticated --port 8080 --timeout 60 --concurrency 5 --memory 1Gi --max-instances 3

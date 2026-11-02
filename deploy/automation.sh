#!/usr/bin/env bash
set -euo pipefail
: "${GCP_PROJECT_ID:?Set GCP_PROJECT_ID}"
: "${GCP_REGION:?Set GCP_REGION}"
: "${GCP_SERVICE_ACCOUNT:?Set dedicated backend/worker runtime service-account email}"
: "${GCP_SQL_INSTANCE:?Set project:region:instance}"
: "${BACKEND_IMAGE:?Set immutable built image reference}"
: "${RUNTIME_ENV_FILE:?Set reviewed nonsecret worker YAML env file}"
: "${TASK_SERVICE_ACCOUNT:?Set task and scheduler caller service-account email}"
: "${TASK_QUEUE:?Set Cloud Tasks queue name}"
: "${WORKER_BASE_URL:?Set actual stable private Cloud Run service base URL}"

# Run only after resource names, IAM and worker environment have been reviewed.
# RUNTIME_ENV_FILE must include WORKER_BASE_URL, TASK_SERVICE_ACCOUNT, TASK_QUEUE,
# GCP_PROJECT_ID, GCP_REGION and the application/identity settings from .env.example.
export DEPLOY_HOSTED_OAUTH=false
source "$(dirname "${BASH_SOURCE[0]}")/runtime-secrets.sh"

gcloud run deploy amazon-seller-worker \
  --project "$GCP_PROJECT_ID" --region "$GCP_REGION" --image "$BACKEND_IMAGE" \
  --service-account "$GCP_SERVICE_ACCOUNT" --add-cloudsql-instances "$GCP_SQL_INSTANCE" \
  --env-vars-file "$RUNTIME_ENV_FILE" \
  --set-secrets "$SECRET_BINDINGS" \
  --no-allow-unauthenticated --port 8080 --timeout 90 --concurrency 5 --memory 1Gi --max-instances 3 \
  --command uvicorn \
  --args "seller_backend.worker_app:create_app,--factory,--host,0.0.0.0,--port,8080,--no-access-log,--log-config,deploy/security/logging.json"

gcloud run services add-iam-policy-binding amazon-seller-worker \
  --project "$GCP_PROJECT_ID" --region "$GCP_REGION" \
  --member "serviceAccount:${TASK_SERVICE_ACCOUNT}" --role roles/run.invoker

if gcloud tasks queues describe "$TASK_QUEUE" --project "$GCP_PROJECT_ID" --location "$GCP_REGION" >/dev/null 2>&1; then
  gcloud tasks queues update "$TASK_QUEUE" --project "$GCP_PROJECT_ID" --location "$GCP_REGION" \
    --max-concurrent-dispatches 5 --max-attempts 10
else
  gcloud tasks queues create "$TASK_QUEUE" --project "$GCP_PROJECT_ID" --location "$GCP_REGION" \
    --max-concurrent-dispatches 5 --max-attempts 10
fi

# The runtime principal needs roles/cloudtasks.enqueuer on this queue and
# iam.serviceAccounts.actAs on TASK_SERVICE_ACCOUNT. Provision those explicitly.
if gcloud scheduler jobs describe amazon-seller-tick --project "$GCP_PROJECT_ID" --location "$GCP_REGION" >/dev/null 2>&1; then
  gcloud scheduler jobs update http amazon-seller-tick \
    --project "$GCP_PROJECT_ID" --location "$GCP_REGION" --schedule '* * * * *' --time-zone Etc/UTC \
    --uri "${WORKER_BASE_URL}/scheduler/tick" --http-method POST \
    --oidc-service-account-email "$TASK_SERVICE_ACCOUNT" --oidc-token-audience "$WORKER_BASE_URL"
else
  gcloud scheduler jobs create http amazon-seller-tick \
    --project "$GCP_PROJECT_ID" --location "$GCP_REGION" --schedule '* * * * *' --time-zone Etc/UTC \
    --uri "${WORKER_BASE_URL}/scheduler/tick" --http-method POST \
    --oidc-service-account-email "$TASK_SERVICE_ACCOUNT" --oidc-token-audience "$WORKER_BASE_URL"
fi

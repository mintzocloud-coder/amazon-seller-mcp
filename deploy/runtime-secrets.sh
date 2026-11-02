#!/usr/bin/env bash
# Sourced by rollout scripts. Numeric versions keep revisions reproducible.
set -euo pipefail
require_version() {
  local version="$1"
  [[ "$version" =~ ^[1-9][0-9]*$ ]] || { echo 'Secret versions must be positive numeric versions, never latest.' >&2; exit 2; }
}
secret_binding() {
  local target="$1" secret_name="$2" version="$3"
  require_version "$version"
  [[ "$secret_name" =~ ^[a-zA-Z0-9_-]+$ ]] || { echo 'Invalid Secret Manager name.' >&2; exit 2; }
  SECRET_BINDINGS+="${SECRET_BINDINGS:+,}${target}=${secret_name}:${version}"
}
# Read the effective mode from the reviewed runtime config; reject disagreement.
TOKEN_VAULT_MODE="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../scripts/deploy_config.py")"
SECRET_BINDINGS=''
secret_binding DATABASE_URL "${DATABASE_SECRET:?Set database secret name}" "${DATABASE_SECRET_VERSION:?Set database secret version}"
secret_binding SP_CLIENT_ID "${SP_ID_SECRET:?Set seller client ID secret}" "${SP_ID_SECRET_VERSION:?Set seller client ID version}"
secret_binding SP_CLIENT_SECRET "${SP_KEY_SECRET:?Set seller client secret}" "${SP_KEY_SECRET_VERSION:?Set seller client secret version}"
# JSON array contains encrypting key first and all retained decrypting keys.
# KMS mode instead uses workload identity plus nonsecret key/context settings.
if [[ "${TOKEN_VAULT_MODE:-fernet}" == fernet ]]; then
  secret_binding TOKEN_ENCRYPTION_KEYS "${TOKEN_KEYS_SECRET:?Set ordered token keys JSON secret}" "${TOKEN_KEYS_SECRET_VERSION:?Set token keys secret version}"
elif [[ "${TOKEN_VAULT_MODE}" != kms ]]; then
  echo 'TOKEN_VAULT_MODE must be fernet or kms.' >&2; exit 2
fi
if [[ "${DEPLOY_HOSTED_OAUTH:-false}" == true ]]; then
  secret_binding OIDC_CLIENT_SECRET "${OIDC_KEY_SECRET:?Set upstream OIDC secret}" "${OIDC_KEY_SECRET_VERSION:?Set upstream OIDC secret version}"
fi
if [[ -n "${ADS_ID_SECRET:-}${ADS_KEY_SECRET:-}" ]]; then
  secret_binding ADS_CLIENT_ID "${ADS_ID_SECRET:?Set Ads client ID secret}" "${ADS_ID_SECRET_VERSION:?Set Ads client ID version}"
  secret_binding ADS_CLIENT_SECRET "${ADS_KEY_SECRET:?Set Ads client secret}" "${ADS_KEY_SECRET_VERSION:?Set Ads client secret version}"
fi

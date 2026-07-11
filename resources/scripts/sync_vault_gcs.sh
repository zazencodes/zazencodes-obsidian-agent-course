#!/usr/bin/env bash
set -euo pipefail

VAULT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DEFAULT_BUCKET="gs://your-vault-bucket"
DEFAULT_PROJECT="your-gcp-project-id"

usage() {
  cat <<'EOF'
Usage:
  Agents/scripts/sync_vault_gcs.sh push [options]
  Agents/scripts/sync_vault_gcs.sh pull [options]

Sync the entire YourVault vault, including dotfiles and git metadata, with GCS.

Commands:
  push    Sync the local vault to GCS
  pull    Sync GCS into the local vault

Options:
  --dry-run          Show planned operations without copying data
  --delete           Delete destination files missing from source
  --yes              Required with --delete
  --bucket URI       GCS bucket or prefix (default: gs://your-vault-bucket)
  --project ID       Google Cloud project (default: your-gcp-project-id)
  --vault-dir DIR    Local vault directory (default: repository root)
  -h, --help         Show this help

By default, sync is additive/update-only: destination-only files are preserved.
Use --delete --yes only when intentionally making the destination exactly match
the source. Always run with --dry-run first when using --delete.
EOF
}

if [[ $# -lt 1 ]]; then
  usage >&2
  exit 2
fi

if [[ "$1" == "-h" || "$1" == "--help" ]]; then
  usage
  exit 0
fi

COMMAND="$1"
shift

DRY_RUN=0
DELETE=0
YES=0
BUCKET="${DEFAULT_BUCKET}"
PROJECT="${DEFAULT_PROJECT}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --delete)
      DELETE=1
      shift
      ;;
    --yes)
      YES=1
      shift
      ;;
    --bucket)
      [[ $# -ge 2 ]] || { echo "Missing value for --bucket" >&2; exit 2; }
      BUCKET="${2%/}"
      shift 2
      ;;
    --project)
      [[ $# -ge 2 ]] || { echo "Missing value for --project" >&2; exit 2; }
      PROJECT="$2"
      shift 2
      ;;
    --vault-dir)
      [[ $# -ge 2 ]] || { echo "Missing value for --vault-dir" >&2; exit 2; }
      VAULT_ROOT="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

case "${COMMAND}" in
  push|pull) ;;
  *)
    echo "Unknown command: ${COMMAND}" >&2
    usage >&2
    exit 2
    ;;
esac

command -v gcloud >/dev/null || { echo "gcloud not found in PATH" >&2; exit 1; }

if [[ "${DELETE}" -eq 1 && "${YES}" -ne 1 ]]; then
  echo "--delete can remove destination files. Re-run with --yes if intended." >&2
  exit 2
fi

if [[ ! -d "${VAULT_ROOT}" ]]; then
  echo "Vault directory does not exist: ${VAULT_ROOT}" >&2
  exit 1
fi

ACTIVE_ACCOUNT="$(gcloud auth list --filter=status:ACTIVE --format='value(account)' 2>/dev/null | head -n 1 || true)"
if [[ -z "${ACTIVE_ACCOUNT}" ]]; then
  echo "No active gcloud account. Run: gcloud auth login" >&2
  exit 1
fi

if ! gcloud storage ls "${BUCKET}" --project="${PROJECT}" >/dev/null 2>&1; then
  echo "Cannot access backup destination: ${BUCKET} (project: ${PROJECT})" >&2
  exit 1
fi

# Never copy local Python virtualenvs / caches, or the .env secret, to GCS. The
# transcription venv (Agents/scripts/.venv) is large, machine-specific, and
# recreated with `uv sync`; .env holds the HuggingFace token. Neither belongs in
# the vault backup. Regex matches the path relative to the sync root, so this
# catches them at any depth. Keep in sync with .gitignore.
EXCLUDE_REGEX='(^|.*/)(\.venv|__pycache__)/.*|.*\.pyc$|(^|.*/)\.env$'

RSYNC_ARGS=(storage rsync --recursive --project="${PROJECT}" --exclude="${EXCLUDE_REGEX}")
[[ "${DRY_RUN}" -eq 1 ]] && RSYNC_ARGS+=(--dry-run)
[[ "${DELETE}" -eq 1 ]] && RSYNC_ARGS+=(--delete-unmatched-destination-objects)

if [[ "${COMMAND}" == "push" ]]; then
  SOURCE="${VAULT_ROOT}"
  DESTINATION="${BUCKET}"
else
  SOURCE="${BUCKET}"
  DESTINATION="${VAULT_ROOT}"
fi

echo "gcloud account: ${ACTIVE_ACCOUNT}"
echo "gcloud project: ${PROJECT}"
echo "Sync direction: ${COMMAND}"
echo "Source: ${SOURCE}"
echo "Destination: ${DESTINATION}"

if [[ "${DRY_RUN}" -eq 1 ]]; then
  echo "Mode: dry run"
elif [[ "${DELETE}" -eq 1 ]]; then
  echo "Mode: mirror with deletes"
else
  echo "Mode: additive/update-only"
fi

gcloud "${RSYNC_ARGS[@]}" "${SOURCE}" "${DESTINATION}"

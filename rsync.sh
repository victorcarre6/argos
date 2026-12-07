#!/usr/bin/env bash

set -euo pipefail

readonly PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly TARGET_FILE="$PROJECT_DIR/rsync.local.env"

# Cible propre à une installation : REMOTE (user@hôte) et DESTINATION (dossier
# distant terminé par /), dans un fichier ignoré par git.
if [[ ! -f "$TARGET_FILE" ]]; then
  echo "rsync.local.env absent : copier rsync.local.env.example et le renseigner" >&2
  exit 1
fi
# shellcheck source=/dev/null
source "$TARGET_FILE"
: "${REMOTE:?REMOTE manquant dans rsync.local.env}"
: "${DESTINATION:?DESTINATION manquant dans rsync.local.env}"

ssh "$REMOTE" mkdir -p "$DESTINATION" "${DESTINATION}config/"

# Synchronise le code et les fichiers .example, sans toucher aux données ni aux
# configurations opérationnelles propres à l'hôte. Le suivi local, les fichiers
# *.local.* et les consignes d'agent locales ne quittent pas la machine.
rsync -az --delete \
  --filter 'protect /.env' \
  --exclude '.git/' \
  --exclude 'lab/' \
  --exclude '*.local.*' \
  --exclude 'IDEAS.md' \
  --exclude '.claude/' \
  --exclude '/.env' \
  --exclude 'web/node_modules/' \
  --exclude 'web/dist/' \
  --exclude 'data/' \
  --exclude 'data-cyber/' \
  --exclude 'config/*.yaml' \
  --exclude 'config/*.yml' \
  --exclude 'config/*.md' \
  --exclude 'config/cyber/*.yaml' \
  --exclude 'config/cyber/*.yml' \
  --exclude 'config/cyber/*.md' \
  "$PROJECT_DIR/" "$REMOTE:$DESTINATION"

# Amorce uniquement les configurations absentes. Les fichiers .example ont déjà
# été mis à jour par la première passe et ne sont pas des réglages opérationnels.
rsync -az --ignore-existing \
  --exclude '*.example' \
  "$PROJECT_DIR/config/" "$REMOTE:${DESTINATION}config/"

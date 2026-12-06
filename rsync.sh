#!/usr/bin/env bash

set -euo pipefail

readonly PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly REMOTE="user@docker-host"
readonly DESTINATION="/home/user/~/argos/"

ssh "$REMOTE" mkdir -p "$DESTINATION" "${DESTINATION}config/"

# Synchronise le code et les fichiers .example, sans toucher aux données ni aux
# configurations opérationnelles propres à docker-host.
rsync -az --delete \
  --filter 'protect /.env' \
  --exclude '.git/' \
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

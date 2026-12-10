#!/usr/bin/env bash
# Cria (uma vez) um clone bare dedicado aos reviews, para nunca mexer nos seus clones de trabalho.
set -euo pipefail
MIRROR="${REVIEW_MIRROR:-$HOME/reviews/vulcano.git}"
SRC="${VULCANO_LOCAL_CLONE:-$HOME/code/vulcano}"
REMOTE="$(git -C "$SRC" remote get-url origin)"
if [ -d "$MIRROR" ]; then echo "mirror já existe: $MIRROR"; exit 0; fi
mkdir -p "$(dirname "$MIRROR")"
git clone --bare --reference "$SRC" --dissociate "$REMOTE" "$MIRROR"
git -C "$MIRROR" config remote.origin.fetch '+refs/heads/*:refs/remotes/origin/*'
echo "ok: $MIRROR"

#!/usr/bin/env bash
# Cria (uma vez) o clone bare dedicado aos reviews dos PRs do Bitbucket, sem mexer nos seus clones de trabalho.
# Usa a sua chave SSH do Bitbucket. Se existir um clone local, ele serve de referência para baixar mais rápido.
set -euo pipefail
CONF="$HOME/.config/ftd-automacoes/.env"
[ -f "$CONF" ] && { set -a; . "$CONF"; set +a; }
MIRROR="${REVIEW_MIRROR_BB:-$HOME/reviews/vulcano-bb.git}"
REMOTE="git@ssh.bitbucket.org:${BB_WORKSPACE:?configure o Bitbucket}/${BB_REPO:?}.git"
REF="${VULCANO_BB_LOCAL_CLONE:-$HOME/code/vulcano-bb}"
if [ -d "$MIRROR" ]; then echo "mirror já existe: $MIRROR"; exit 0; fi
mkdir -p "$(dirname "$MIRROR")"
if [ -d "$REF/.git" ]; then git clone --bare --reference "$REF" --dissociate "$REMOTE" "$MIRROR"; else git clone --bare "$REMOTE" "$MIRROR"; fi
git -C "$MIRROR" config remote.origin.fetch '+refs/heads/*:refs/remotes/origin/*'
echo "ok: $MIRROR"

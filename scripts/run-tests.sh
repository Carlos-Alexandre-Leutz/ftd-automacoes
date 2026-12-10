#!/usr/bin/env bash
# Uso: scripts/run-tests.sh <pr-id> <branch-do-pr> [--filter=Classe]
# Roda os testes de backend de uma branch num container descartável, com MariaDB próprio.
# Não toca nos seus clones de trabalho, nas suas portas nem no seu banco.
set -euo pipefail
PR="$1"; BRANCH="$2"; shift 2
MIRROR="${REVIEW_MIRROR:-$HOME/reviews/vulcano.git}"
WORK="$HOME/reviews/work/vulcano-pr-$PR"
OUT="$(dirname "$0")/../runs/pr-$PR"; mkdir -p "$OUT"

git -C "$MIRROR" fetch origin "+refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
# O container roda como root, então os arquivos gerados (vendor etc.) são do root: limpa de dentro de um container.
clean() {
  [ -d "$WORK" ] && docker run --rm -v "$(dirname "$WORK")":/w alpine rm -rf "/w/$(basename "$WORK")"
  git -C "$MIRROR" worktree prune
}
clean
git -C "$MIRROR" worktree add --detach "$WORK" "origin/$BRANCH"
trap clean EXIT

# A imagem vem do próprio Dockerfile-dev do PR; só reconstrói se ele mudar.
HASH="$(sha256sum "$WORK/Dockerfile-dev" | cut -c1-12)"
IMAGE="vulcano-review:$HASH"
docker image inspect "$IMAGE" >/dev/null 2>&1 || docker build -f "$WORK/Dockerfile-dev" -t "$IMAGE" "$WORK"

docker volume create vulcano-review-composer >/dev/null
docker volume create vulcano-review-npm >/dev/null
docker run --rm --name "vulcano-review-$PR" -u 0 \
  -v "$WORK":/var/www -v vulcano-review-composer:/root/.composer/cache -v vulcano-review-npm:/root/.npm -w /var/www \
  -e XDEBUG_MODE=off -e APP_ENV=testing -e DB_HOST=127.0.0.1 -e DB_PORT=3306 \
  -e DB_DATABASE=vulcano_test -e DB_USERNAME=vulcano -e DB_PASSWORD='#Vulcano123' \
  "$IMAGE" bash -c '
    set -e
    /etc/init.d/mariadb start >/dev/null
    [ -f .env ] || cp .env.example .env
    composer install --prefer-dist --no-progress --no-interaction -q
    # os testes de backend leem public/mix-manifest.json, então os assets precisam estar construídos (igual ao run_tests.sh)
    (cd plugins && npm i --legacy-peer-deps --no-audit --no-fund -s && npm run build)
    (cd controle-de-projetos && npm i --no-audit --no-fund -s && npm run build)
    npm i --no-audit --no-fund -s && npm run prod
    php -d memory_limit=-1 artisan key:generate --force >/dev/null
    php -d memory_limit=-1 artisan migrate:refresh --force
    php -d memory_limit=-1 artisan db:seed --force
    php -d memory_limit=-1 vendor/bin/phpunit --configuration phpunit.xml --exclude-group ignore '"$*"'
  ' 2>&1 | tee "$OUT/backend.log"
echo "log: $OUT/backend.log"

#!/usr/bin/env bash
# Ambiente de depuração dos testes (fica de pé até você derrubar).
#   dev-env.sh up <branch>      worktree + cópia do banco + container PHP com assets construídos
#   dev-env.sh exec <comando>   roda um comando dentro do container (em /var/www)
#   dev-env.sh down             apaga tudo
set -euo pipefail
CONF="$HOME/.config/ftd-automacoes/.env"; set -a; . "$CONF"; set +a
MIRROR="$HOME/reviews/vulcano.git"; WORK="$HOME/reviews/work/vulcano-dev"
NET=ftd-review-net; DBC=ftd-db-dev; PHPC=vulcano-dev
cmd="${1:-}"; shift || true
case "$cmd" in
  up)
    BRANCH="$1"
    "$(dirname "$0")/make-test-env.sh" >/dev/null
    "$0" down >/dev/null 2>&1 || true
    git -C "$MIRROR" fetch origin "+refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
    git -C "$MIRROR" worktree add --detach "$WORK" "origin/$BRANCH"
    IMAGE="vulcano-review:$(sha256sum "$WORK/Dockerfile-dev" | cut -c1-12)"
    docker image inspect "$IMAGE" >/dev/null 2>&1 || docker build -f "$WORK/Dockerfile-dev" -t "$IMAGE" "$WORK"
    docker network create "$NET" >/dev/null 2>&1 || true
    docker volume create "$DBC" >/dev/null
    docker run --rm -v ftd-db-base:/from:ro -v "$DBC":/to alpine sh -c 'cp -a /from/. /to/'
    docker run -d --name "$DBC" --network "$NET" -v "$DBC":/var/lib/mysql mysql:8.0 --skip-log-bin >/dev/null
    until docker exec -e MYSQL_PWD="$BASE_DB_PASSWORD" "$DBC" mysql -uroot -e "SELECT 1" >/dev/null 2>&1; do sleep 2; done
    docker run -d --name "$PHPC" --network "$NET" -u 0 -v "$WORK":/var/www \
      -v vulcano-review-composer:/root/.composer/cache -v vulcano-review-npm:/root/.npm -w /var/www \
      -e XDEBUG_MODE=off -e APP_ENV=testing -v "$HOME/.config/ftd-automacoes/vulcano-test.env":/var/www/.env:ro -e DB_HOST_TEST="$DBC" -e DB_DATABASE_TEST="$SNAPSHOT_SOURCE_DB" -e DB_PASSWORD_TEST="$BASE_DB_PASSWORD" -e DB_HOST="$DBC" -e DB_PORT=3306 -e DB_DATABASE="$SNAPSHOT_SOURCE_DB" \
      -e DB_USERNAME=root -e DB_PASSWORD="$BASE_DB_PASSWORD" "$IMAGE" sleep infinity >/dev/null
    docker exec "$PHPC" bash -c '
        composer install --prefer-dist --no-progress --no-interaction -q
      (cd plugins && npm i --legacy-peer-deps --no-audit --no-fund -s && npm run build) >/dev/null 2>&1
      (cd controle-de-projetos && npm i --no-audit --no-fund -s && npm run build) >/dev/null 2>&1
      npm i --no-audit --no-fund -s && npm run prod >/dev/null 2>&1
      true'
    echo "pronto: $0 exec <comando>" ;;
  exec) docker exec -w /var/www "$PHPC" bash -c "$*" ;;
  down)
    docker rm -f "$PHPC" "$DBC" >/dev/null 2>&1 || true
    docker volume rm "$DBC" >/dev/null 2>&1 || true
    [ -d "$WORK" ] && docker run --rm -v "$(dirname "$WORK")":/w alpine rm -rf "/w/$(basename "$WORK")"
    git -C "$MIRROR" worktree prune; echo "derrubado" ;;
  *) sed -n 2,6p "$0"; exit 1 ;;
esac

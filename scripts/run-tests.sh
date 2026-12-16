#!/usr/bin/env bash
# Uso: scripts/run-tests.sh <pr-id> <branch-do-pr> [--filter=Classe]   (LOCAL_REF=refs/heads/x testa uma branch local, sem baixar)
# Roda os testes de backend de uma branch num container descartável, com uma CÓPIA do banco
# (volume ftd-db-base, criado por snapshot-db.sh). O banco original nunca é tocado e a cópia é apagada no fim.
set -euo pipefail
PR="$1"; BRANCH="$2"; shift 2
HERE="$(cd "$(dirname "$0")" && pwd)"
CONF="$HOME/.config/ftd-automacoes/.env"
set -a; . "$CONF"; set +a
: "${BASE_DB_PASSWORD:?}"; : "${SNAPSHOT_SOURCE_DB:?}"
MIRROR="${REVIEW_MIRROR:-$HOME/reviews/vulcano.git}"
WORK="$HOME/reviews/work/vulcano-pr-$PR"
OUT="$HERE/../runs/pr-$PR"; mkdir -p "$OUT"
NET=ftd-review-net; DBC="ftd-db-pr-$PR"; DBV="ftd-db-pr-$PR"; MYSQL_IMG=mysql:8.0
ev() { python3 -I "$HERE/events.py" emit "$@" || true; }

docker volume inspect ftd-db-base >/dev/null 2>&1 || { echo "volume ftd-db-base não existe: rode scripts/snapshot-db.sh"; exit 4; }

# Um review por vez.
exec 9>/tmp/ftd-review.lock
flock 9

# O container roda como root, então os arquivos gerados (vendor etc.) são do root: limpa de dentro de um container.
clean() {
  docker rm -f "$DBC" >/dev/null 2>&1 || true
  docker volume rm "$DBV" >/dev/null 2>&1 || true
  [ -d "$WORK" ] && docker run --rm -v "$(dirname "$WORK")":/w alpine rm -rf "/w/$(basename "$WORK")"
  git -C "$MIRROR" worktree prune
}
clean
trap 'ev error "$PR" "Review interrompido por erro (veja runs/pr-$PR/backend.log)"; clean' ERR
trap clean EXIT
"$HERE/make-test-env.sh" >/dev/null

# LOCAL_REF: branch que ainda não foi enviada ao Bitbucket (correção de bug); senão baixa a do PR
if [ -n "${LOCAL_REF:-}" ]; then
  git -C "$MIRROR" worktree add --detach "$WORK" "$LOCAL_REF"
else
  git -C "$MIRROR" fetch origin "+refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
  git -C "$MIRROR" worktree add --detach "$WORK" "origin/$BRANCH"
fi
ev ok "$PR" "Branch baixada ($BRANCH)"

# A imagem vem do próprio Dockerfile-dev do PR; só reconstrói se ele mudar.
HASH="$(sha256sum "$WORK/Dockerfile-dev" | cut -c1-12)"
IMAGE="vulcano-review:$HASH"
docker image inspect "$IMAGE" >/dev/null 2>&1 || docker build -f "$WORK/Dockerfile-dev" -t "$IMAGE" "$WORK"

# Cópia descartável do banco.
docker network create "$NET" >/dev/null 2>&1 || true
docker volume create "$DBV" >/dev/null
docker run --rm -v ftd-db-base:/from:ro -v "$DBV":/to alpine sh -c 'cp -a /from/. /to/'
docker run -d --name "$DBC" --network "$NET" -v "$DBV":/var/lib/mysql "$MYSQL_IMG" \
  --skip-log-bin --innodb-doublewrite=0 --innodb-flush-log-at-trx-commit=0 >/dev/null
until docker exec -e MYSQL_PWD="$BASE_DB_PASSWORD" "$DBC" mysql -uroot -e "SELECT 1" >/dev/null 2>&1; do sleep 2; done

docker volume create vulcano-review-composer >/dev/null
docker volume create vulcano-review-npm >/dev/null
ev ok "$PR" "Container de teste ligado, banco copiado"
ev step "$PR" "Preparando dependências e rodando os testes (alguns minutos)"
docker run --rm --name "vulcano-review-$PR" --network "$NET" -u 0 \
  -v "$WORK":/var/www -v vulcano-review-composer:/root/.composer/cache -v vulcano-review-npm:/root/.npm -w /var/www \
  -e TEST_FILTER="${TEST_FILTER:-}" -e XDEBUG_MODE=off -e APP_ENV=testing -v "$HOME/.config/ftd-automacoes/vulcano-test.env":/var/www/.env:ro \
  -e DB_HOST_TEST="$DBC" -e DB_DATABASE_TEST="$SNAPSHOT_SOURCE_DB" -e DB_PASSWORD_TEST="$BASE_DB_PASSWORD" \
  -e DB_HOST="$DBC" -e DB_PORT=3306 -e DB_DATABASE="$SNAPSHOT_SOURCE_DB" \
  -e DB_USERNAME=root -e DB_PASSWORD="$BASE_DB_PASSWORD" -e DB_DATABASE_NAME="$SNAPSHOT_SOURCE_DB" \
  "$IMAGE" bash -c '
    set -e
    composer install --prefer-dist --no-progress --no-interaction -q
    # os testes de backend leem public/mix-manifest.json, então os assets precisam estar construídos (igual ao run_tests.sh)
    (cd plugins && npm i --legacy-peer-deps --no-audit --no-fund -s && npm run build)
    (cd controle-de-projetos && npm i --no-audit --no-fund -s && npm run build)
    npm i --no-audit --no-fund -s && npm run prod
    echo "== migrations do PR aplicadas na cópia =="
    php -d memory_limit=-1 artisan migrate --force
    # o phpunit.xml do projeto fixa DB_DATABASE=vulcano_test; na cópia o banco se chama como o de origem
    sed "s#value=\"vulcano_test\"#value=\"$DB_DATABASE_NAME\"#" phpunit.xml > phpunit.review.xml
    php -d memory_limit=-1 vendor/bin/phpunit --configuration phpunit.review.xml --exclude-group ignore ${TEST_FILTER:+--filter "$TEST_FILTER"}
  ' 2>&1 | tee "$OUT/backend.log" || true

SUMMARY="$(grep -E '^(Tests:|OK \()' "$OUT/backend.log" | tail -1 || true)"
echo "log: $OUT/backend.log"

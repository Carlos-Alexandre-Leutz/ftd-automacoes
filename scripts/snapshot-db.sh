#!/usr/bin/env bash
# Cria (ou recria) o volume base com uma cópia do banco de origem (SNAPSHOT_SOURCE_DB).
# Só LÊ do banco de origem (mysqldump --single-transaction). Cada review depois copia este volume.
set -euo pipefail
CONF="$HOME/.config/ftd-automacoes/.env"
set -a; . "$CONF"; set +a
: "${BASE_DB_PASSWORD:?}"; : "${SNAPSHOT_SOURCE_DB:?}"
HERE="$(dirname "$0")"
VOL=ftd-db-base; NET=ftd-review-net; NAME=ftd-base-db; IMG=mysql:8.0
python3 -I "$HERE/events.py" emit start "" "Copiando $SNAPSHOT_SOURCE_DB para o volume base"
trap 'python3 -I "$HERE/events.py" emit error "" "Falha ao copiar o banco (veja runs/snapshot.log)"' ERR

docker network create "$NET" >/dev/null 2>&1 || true
docker rm -f "$NAME" >/dev/null 2>&1 || true
docker volume rm "$VOL" >/dev/null 2>&1 || true
docker volume create "$VOL" >/dev/null
docker run -d --name "$NAME" --network "$NET" -e MYSQL_ROOT_PASSWORD="$BASE_DB_PASSWORD" \
  -v "$VOL":/var/lib/mysql "$IMG" --skip-log-bin --innodb-doublewrite=0 --innodb-flush-log-at-trx-commit=0 \
  --max-allowed-packet=1G >/dev/null
until docker exec -e MYSQL_PWD="$BASE_DB_PASSWORD" "$NAME" mysql -uroot -e "SELECT 1" >/dev/null 2>&1; do sleep 3; done
docker exec -e MYSQL_PWD="$BASE_DB_PASSWORD" "$NAME" mysql -uroot -e "CREATE DATABASE \`$SNAPSHOT_SOURCE_DB\`"

docker run --rm -e MYSQL_PWD="$TEST_DB_PASSWORD" "$IMG" mysqldump -h "$TEST_DB_HOST" -P "${TEST_DB_PORT:-3306}" \
    -u "$TEST_DB_USERNAME" --single-transaction --quick --routines --triggers --events --no-tablespaces \
    --set-gtid-purged=OFF "$SNAPSHOT_SOURCE_DB" \
  | sed -E 's/DEFINER=`[^`]+`@`[^`]+`//g' \
  | docker exec -i -e MYSQL_PWD="$BASE_DB_PASSWORD" "$NAME" mysql -uroot --max-allowed-packet=1G "$SNAPSHOT_SOURCE_DB"

docker exec -e MYSQL_PWD="$BASE_DB_PASSWORD" "$NAME" mysql -uroot -N -e \
  "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$SNAPSHOT_SOURCE_DB'"
docker stop -t 120 "$NAME" >/dev/null   # desliga limpo para o volume ficar consistente
printf '{"source":"%s","at":"%s"}\n' "$SNAPSHOT_SOURCE_DB" "$(date -Is)" > "$HERE/../runs/snapshot.json"
python3 -I "$HERE/events.py" emit done "" "Volume base pronto"

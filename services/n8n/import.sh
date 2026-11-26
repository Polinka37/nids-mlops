#!/bin/sh
# Импорт учётных данных и рабочего процесса в n8n (выполняется контейнером n8n-import перед запуском n8n).
# Пароль Postgres подставляется из переменной окружения, поэтому в репозитории его нет.
set -e
cat > /tmp/credentials.json <<EOF
[
  {"id": "kafkaNidsCred001", "name": "Kafka (nids)", "type": "kafka",
   "data": {"clientId": "n8n-nids", "brokers": "kafka:9092", "ssl": false, "authentication": false}},
  {"id": "pgNidsCred000001", "name": "Postgres (nids)", "type": "postgres",
   "data": {"host": "postgres", "port": 5432, "database": "nids", "user": "nids",
            "password": "${POSTGRES_PASSWORD}", "ssl": "disable"}}
]
EOF
n8n import:credentials --input=/tmp/credentials.json
rm /tmp/credentials.json
n8n import:workflow --input=/import/workflow.json
# Активация выполняется после запуска n8n скриптом tools/n8n_bootstrap.py (через REST API)

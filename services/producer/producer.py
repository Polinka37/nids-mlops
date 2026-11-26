"""Источник трафика: отправляет записи о сетевых соединениях в Kafka (топик network.traffic).

Сценарии:
    normal - трафик того же вида, что при обучении (data/stream/normal.csv);
    drift  - профиль трафика меняется: появляются новые типы атак (data/stream/drift.csv).

Пример: docker compose run --rm producer --scenario drift --rate 10 --limit 1500
"""
import argparse
import json
import os
import time
import uuid
from datetime import datetime, timezone

import pandas as pd
from kafka import KafkaProducer

TOPIC = "network.traffic"
LABEL_COLS = ["labels", "category", "is_attack"]


def connect(bootstrap):
    for _ in range(30):
        try:
            return KafkaProducer(bootstrap_servers=bootstrap,
                                 value_serializer=lambda v: json.dumps(v).encode("utf-8"))
        except Exception:  # noqa: BLE001 - брокер ещё не готов (тип ошибки зависит от версии kafka-python)
            print("Kafka недоступна, повтор через 2 с")
            time.sleep(2)
    raise SystemExit("Не удалось подключиться к Kafka")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", choices=["normal", "drift"], default="normal")
    ap.add_argument("--rate", type=float, default=10, help="сообщений в секунду")
    ap.add_argument("--limit", type=int, default=0, help="сколько записей отправить (0 - все)")
    args = ap.parse_args()

    df = pd.read_csv(f"/data/{args.scenario}.csv")
    if args.limit:
        df = df.head(args.limit)
    producer = connect(os.environ.get("KAFKA_BOOTSTRAP", "kafka:9092"))
    print(f"Сценарий {args.scenario}: {len(df)} записей, {args.rate}/с, доля атак {df['is_attack'].mean():.1%}")

    for i, rec in enumerate(df.to_dict("records"), 1):
        msg = {
            "event_id": str(uuid.uuid4()),
            "ts": datetime.now(timezone.utc).isoformat(),
            "scenario": args.scenario,
            "features": {k: v for k, v in rec.items() if k not in LABEL_COLS},
            # истинная метка в реальной системе приходит позже (разметка аналитиком);
            # в демонстрации передаётся сразу, чтобы мониторинг мог считать качество
            "true_label": int(rec["is_attack"]),
            "category": rec["category"],
        }
        producer.send(TOPIC, msg)
        if i % 100 == 0:
            print(f"  отправлено {i}")
        time.sleep(1 / args.rate)
    producer.flush()
    print("Готово")


if __name__ == "__main__":
    main()

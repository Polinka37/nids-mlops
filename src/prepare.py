"""Этап prepare: очистка данных и формирование выборок.

Выходы:
    data/processed/train.csv, test.csv - обучение и проверка модели («известный» трафик);
    data/processed/reference.csv       - эталон для мониторинга дрейфа (часть train);
    data/stream/normal.csv             - поток в обычном режиме (трафик того же вида, что при обучении);
    data/stream/drift.csv              - поток со сдвигом: новые типы атак, которых не было в обучении.
"""
import json

import pandas as pd
from sklearn.model_selection import train_test_split

from common import ATTACK_CATEGORY, FEATURES, METRICS, NUMERIC, PROCESSED, RAW_CSV, STREAM, load_params


def main():
    p = load_params("prepare")
    df = pd.read_csv(RAW_CSV)
    n_raw = len(df)
    # В KDD Cup 99 очень много полных дубликатов (особенно атак smurf/neptune) - убираем их
    df = df.drop_duplicates().reset_index(drop=True)
    df[NUMERIC] = df[NUMERIC].astype(float)
    df["category"] = df["labels"].map(ATTACK_CATEGORY)
    df["is_attack"] = (df["category"] != "normal").astype(int)

    holdout = df["category"].isin(p["holdout_categories"])
    known, novel = df[~holdout], df[holdout]

    train, test = train_test_split(known, test_size=p["test_size"], random_state=p["seed"],
                                   stratify=known["labels"])
    reference = train.sample(p["reference_size"], random_state=p["seed"])

    n = p["stream_size"]
    stream_normal = test.sample(n, random_state=p["seed"])
    # Сценарий дрейфа: все новые атаки + обычный трафик из test до нужного объёма
    n_novel = min(len(novel), int(n * 0.8))
    stream_drift = pd.concat([
        novel.sample(n_novel, random_state=p["seed"]),
        test.drop(stream_normal.index).sample(n - n_novel, random_state=p["seed"]),
    ]).sample(frac=1, random_state=p["seed"])

    PROCESSED.mkdir(parents=True, exist_ok=True)
    STREAM.mkdir(parents=True, exist_ok=True)
    cols = FEATURES + ["labels", "category", "is_attack"]
    for name, part, folder in [("train", train, PROCESSED), ("test", test, PROCESSED),
                               ("reference", reference, PROCESSED),
                               ("normal", stream_normal, STREAM), ("drift", stream_drift, STREAM)]:
        part[cols].to_csv(folder / f"{name}.csv", index=False)

    stats = {
        "raw_rows": n_raw, "unique_rows": len(df),
        "train_rows": len(train), "test_rows": len(test),
        "train_attack_share": round(train["is_attack"].mean(), 4),
        "novel_attack_rows": len(novel),
        "stream_normal_attack_share": round(stream_normal["is_attack"].mean(), 4),
        "stream_drift_attack_share": round(stream_drift["is_attack"].mean(), 4),
        "train_categories": train["category"].value_counts().to_dict(),
        "drift_categories": stream_drift["category"].value_counts().to_dict(),
    }
    METRICS.mkdir(exist_ok=True)
    (METRICS / "data.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

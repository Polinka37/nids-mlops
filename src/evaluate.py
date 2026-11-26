"""Этап evaluate: качество модели на тестовой выборке и на потоке с новыми атаками.

Метрики записываются в metrics/eval.json (для dvc metrics) и в запуск MLflow лучшей модели.
Оценка на data/stream/drift.csv показывает, что модель, обученная без атак типов
probe/r2l/u2r, пропускает часть из них, - поэтому дрейф входных данных нужно отслеживать.
"""
import json
import os

import joblib
import mlflow
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score

from common import FEATURES, METRICS, MODELS, PROCESSED, STREAM


def evaluate(model, df):
    proba = model.predict_proba(df[FEATURES])[:, 1]
    pred = (proba >= 0.5).astype(int)
    y = df["is_attack"]
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    m = {"f1": f1_score(y, pred), "precision": precision_score(y, pred), "recall": recall_score(y, pred),
         "roc_auc": roc_auc_score(y, proba), "accuracy": (tp + tn) / len(y),
         "tp": int(tp), "fp": int(fp), "tn": int(tn), "fn": int(fn)}
    by_cat = df.assign(pred=pred).groupby("category").apply(
        lambda g: (g["pred"] == g["is_attack"]).mean(), include_groups=False)
    return m, {k: round(v, 4) for k, v in by_cat.items()}, pred


def main():
    model = joblib.load(MODELS / "model.joblib")
    run = json.loads((MODELS / "run.json").read_text(encoding="utf-8"))
    test = pd.read_csv(PROCESSED / "test.csv")
    drift = pd.read_csv(STREAM / "drift.csv")

    m_test, cat_test, pred = evaluate(model, test)
    m_drift, cat_drift, _ = evaluate(model, drift)
    out = {"test": {k: round(float(v), 5) for k, v in m_test.items()},
           "test_by_category": cat_test,
           "drift_stream": {k: round(float(v), 5) for k, v in m_drift.items()},
           "drift_by_category": cat_drift}
    (METRICS / "eval.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    pd.DataFrame({"actual": test["category"], "predicted": pd.Series(pred).map({0: "normal", 1: "attack"})}) \
        .to_csv(METRICS / "confusion.csv", index=False)

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    with mlflow.start_run(run_id=run["run_id"]):
        mlflow.log_metrics({f"test_{k}": float(v) for k, v in m_test.items()})
        mlflow.log_metrics({f"drift_{k}": float(v) for k, v in m_drift.items()})
        mlflow.log_dict(out, "eval.json")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

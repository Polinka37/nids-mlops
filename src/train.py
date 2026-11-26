"""Этап train: подбор модели с фиксацией экспериментов в MLflow.

Для каждой модели из params.yaml перебирается сетка гиперпараметров; каждый вариант -
вложенный запуск MLflow (параметры, метрики на валидации, время обучения).
Лучший вариант по F1 переобучается на всей обучающей выборке и сохраняется
в models/model.joblib, а в MLflow - как артефакт-модель запуска best-<модель>.
"""
import itertools
import json
import os
import time

import joblib
import mlflow
import mlflow.sklearn
import pandas as pd
from mlflow.models import infer_signature
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from common import CATEGORICAL, FEATURES, METRICS, MODELS, NUMERIC, PROCESSED, load_params

EXPERIMENT = "nids-kddcup99"


def build(name, hp, seed):
    if name == "logreg":
        clf = LogisticRegression(C=hp["C"], max_iter=2000, random_state=seed)
        num = StandardScaler()
    elif name == "random_forest":
        clf = RandomForestClassifier(n_estimators=hp["n_estimators"], max_depth=hp["max_depth"],
                                     n_jobs=-1, random_state=seed)
        num = "passthrough"
    elif name == "hist_gb":
        clf = HistGradientBoostingClassifier(learning_rate=hp["learning_rate"], max_iter=hp["max_iter"],
                                             random_state=seed)
        num = "passthrough"
    else:
        raise ValueError(name)
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL),
        ("num", num, NUMERIC),
    ])
    return Pipeline([("pre", pre), ("clf", clf)])


def scores(model, X, y):
    proba = model.predict_proba(X)[:, 1]
    pred = (proba >= 0.5).astype(int)
    return {"f1": f1_score(y, pred), "precision": precision_score(y, pred),
            "recall": recall_score(y, pred), "roc_auc": roc_auc_score(y, proba)}


def main():
    p = load_params("train")
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    mlflow.set_experiment(EXPERIMENT)

    train = pd.read_csv(PROCESSED / "train.csv")
    X, y = train[FEATURES], train["is_attack"]
    X_tr, X_val, y_tr, y_val = train_test_split(X, y, test_size=p["val_size"], random_state=p["seed"], stratify=y)

    results = []
    with mlflow.start_run(run_name="model-selection") as parent:
        mlflow.set_tag("stage", "selection")
        mlflow.log_params({"train_rows": len(X_tr), "val_rows": len(X_val), "features": len(FEATURES)})
        for name, grid in p["models"].items():
            keys = list(grid)
            for values in itertools.product(*grid.values()):
                hp = dict(zip(keys, values))
                with mlflow.start_run(run_name=f"{name}-" + "-".join(f"{k}{v}" for k, v in hp.items()),
                                      nested=True):
                    t0 = time.time()
                    model = build(name, hp, p["seed"]).fit(X_tr, y_tr)
                    fit_s = time.time() - t0
                    s = scores(model, X_val, y_val)
                    mlflow.log_param("model", name)
                    mlflow.log_params(hp)
                    mlflow.log_metrics({f"val_{k}": v for k, v in s.items()} | {"fit_seconds": fit_s})
                    results.append({"model": name, **hp, **s, "fit_seconds": round(fit_s, 2)})
                    print(f"{name:14s} {hp}  F1={s['f1']:.4f}  AUC={s['roc_auc']:.4f}  ({fit_s:.1f} c)")

        best = max(results, key=lambda r: (r["f1"], -r["fit_seconds"]))
        mlflow.log_metric("best_val_f1", best["f1"])
        mlflow.set_tag("best_model", best["model"])
        pd.DataFrame(results).to_csv(METRICS / "selection.csv", index=False)

    # Переобучение лучшего варианта на всей обучающей выборке
    hp = {k: best[k] for k in p["models"][best["model"]]}
    with mlflow.start_run(run_name=f"best-{best['model']}") as run:
        mlflow.set_tag("stage", "final")
        mlflow.set_tag("selection_run_id", parent.info.run_id)
        model = build(best["model"], hp, p["seed"]).fit(X, y)
        mlflow.log_param("model", best["model"])
        mlflow.log_params(hp)
        mlflow.log_metrics({f"val_{k}": best[k] for k in ("f1", "precision", "recall", "roc_auc")})
        mlflow.log_artifact(str(MODELS.parent / "params.yaml"))
        # cloudpickle: формат skops (по умолчанию в MLflow 3) не принимает деревья HistGradientBoosting
        mlflow.sklearn.log_model(model, name="model", input_example=X.head(5), serialization_format="cloudpickle",
                                 signature=infer_signature(X.head(100), model.predict(X.head(100))))
        run_id = run.info.run_id

    MODELS.mkdir(exist_ok=True)
    joblib.dump(model, MODELS / "model.joblib")
    (MODELS / "run.json").write_text(json.dumps({"run_id": run_id, "model": best["model"], "params": hp},
                                                indent=2), encoding="utf-8")
    (METRICS / "train.json").write_text(json.dumps(
        {"best_model": best["model"], **{f"val_{k}": round(best[k], 5) for k in ("f1", "precision", "recall", "roc_auc")}},
        indent=2), encoding="utf-8")
    print(f"Лучшая модель: {best['model']} {hp}, F1 на валидации {best['f1']:.4f}; запуск MLflow {run_id}")


if __name__ == "__main__":
    main()

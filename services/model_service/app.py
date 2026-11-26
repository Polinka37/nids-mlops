"""Сервис предсказаний: загружает модель из реестра MLflow и классифицирует соединения.

POST /predict  {"features": {...41 признак...}}  -> {"is_attack", "attack_probability", "model_version", "latency_ms"}
POST /reload   - перезагрузить модель по псевдониму (после регистрации новой версии)
GET  /health   - состояние и версия модели
"""
import logging
import os
import time

import mlflow
import mlflow.sklearn
import pandas as pd
from fastapi import FastAPI, HTTPException
from mlflow import MlflowClient
from pydantic import BaseModel

CATEGORICAL = ["protocol_type", "service", "flag"]
MODEL_URI = os.environ.get("MODEL_URI", "models:/nids-classifier@champion")
log = logging.getLogger("uvicorn.error")

app = FastAPI(title="NIDS model service")
state = {"model": None, "version": None, "features": None, "loaded_at": None}


def load_model():
    name, alias = MODEL_URI.removeprefix("models:/").split("@")
    version = MlflowClient().get_model_version_by_alias(name, alias).version
    model = mlflow.sklearn.load_model(MODEL_URI)
    clf = model.steps[-1][1]
    if hasattr(clf, "n_jobs"):
        clf.n_jobs = 1          # для одной записи пул потоков только добавляет задержку
    state.update(model=model, version=f"{name} v{version}", features=list(model.feature_names_in_),
                 loaded_at=time.strftime("%Y-%m-%d %H:%M:%S"))
    log.info("Загружена модель %s", state["version"])


@app.on_event("startup")
def startup():
    for attempt in range(30):          # реестр может быть ещё пуст при первом запуске
        try:
            load_model()
            return
        except Exception as e:  # noqa: BLE001
            log.warning("Модель недоступна (%s), повтор через 10 с", e)
            time.sleep(10)


class Request(BaseModel):
    features: dict


@app.get("/health")
def health():
    return {"status": "ok" if state["model"] else "no_model", "model_version": state["version"],
            "loaded_at": state["loaded_at"]}


@app.post("/reload")
def reload():
    load_model()
    return health()


@app.post("/predict")
def predict(req: Request):
    if state["model"] is None:
        raise HTTPException(503, "Модель ещё не загружена")
    t0 = time.perf_counter()
    missing = [f for f in state["features"] if f not in req.features]
    if missing:
        raise HTTPException(422, f"Нет признаков: {missing}")
    row = pd.DataFrame([{f: req.features[f] for f in state["features"]}])
    num = [c for c in row.columns if c not in CATEGORICAL]
    row[num] = row[num].astype(float)
    proba = float(state["model"].predict_proba(row)[0, 1])
    return {"is_attack": int(proba >= 0.5), "attack_probability": round(proba, 5),
            "model_version": state["version"], "latency_ms": round((time.perf_counter() - t0) * 1000, 2)}

"""Этап register: регистрация лучшей модели в реестре MLflow Model Registry.

Новая версия модели nids-classifier получает псевдоним champion - по нему сервис
предсказаний загружает актуальную модель (models:/nids-classifier@champion).
"""
import json
import os

import mlflow
from mlflow import MlflowClient

from common import METRICS, MODELS, load_params


def main():
    p = load_params("register")
    run = json.loads((MODELS / "run.json").read_text(encoding="utf-8"))
    ev = json.loads((METRICS / "eval.json").read_text(encoding="utf-8"))
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    client = MlflowClient()

    mv = mlflow.register_model(f"runs:/{run['run_id']}/model", p["model_name"],
                               tags={"algorithm": run["model"], "test_f1": str(ev["test"]["f1"])})
    client.update_model_version(p["model_name"], mv.version,
                                description=f"{run['model']} {run['params']}; F1 на тесте {ev['test']['f1']:.4f}")
    client.set_registered_model_alias(p["model_name"], p["alias"], mv.version)
    client.update_registered_model(p["model_name"], description="Бинарный классификатор сетевых соединений "
                                   "(normal / attack), набор KDD Cup 99")
    info = {"model_name": p["model_name"], "version": int(mv.version), "alias": p["alias"],
            "run_id": run["run_id"], "uri": f"models:/{p['model_name']}@{p['alias']}"}
    (METRICS / "registry.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()

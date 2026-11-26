"""Мониторинг дрейфа данных на основе Evidently AI.

Каждые CHECK_INTERVAL секунд берёт последние WINDOW_SIZE записей журнала predictions,
сравнивает распределения признаков с эталонной выборкой (часть обучающих данных)
и записывает результат в таблицы drift_reports / drift_features (их показывает Grafana).
HTML-отчёт Evidently последней проверки доступен на http://localhost:8085/.
"""
import http.server
import os
import shutil
import threading
import time
import warnings
from datetime import datetime
from functools import partial

import pandas as pd
import psycopg2
from evidently import DataDefinition, Dataset, Report
from evidently.metrics import ValueDrift
from evidently.presets import DataDriftPreset

warnings.filterwarnings("ignore")

DSN = os.environ["PG_DSN"]
WINDOW = int(os.environ.get("WINDOW_SIZE", 500))
INTERVAL = int(os.environ.get("CHECK_INTERVAL", 20))
REPORTS = "/reports"
CAT = ["protocol_type", "service", "flag"]
LABELS = ["labels", "category", "is_attack"]

reference = pd.read_csv(os.environ.get("REFERENCE_CSV", "/reference/reference.csv"))
NUM = [c for c in reference.columns if c not in CAT + LABELS]
ref = reference[NUM + CAT].assign(prediction=reference["is_attack"].astype(str))
definition = DataDefinition(numerical_columns=NUM, categorical_columns=CAT + ["prediction"])
ref_ds = Dataset.from_pandas(ref, data_definition=definition)
last_checked = {"to": None}   # время последней записи в прошлой проверке


def serve_reports():
    os.makedirs(REPORTS, exist_ok=True)
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=REPORTS)
    http.server.ThreadingHTTPServer(("0.0.0.0", 8085), handler).serve_forever()


def is_drifted(metric):
    """ValueDrift: для p-value дрейф - значение ниже порога, для расстояний - не ниже порога."""
    cfg = metric["config"]
    method = cfg.get("method", "").lower()
    if "p_value" in method or "test" in method:
        return metric["value"] < cfg["threshold"]
    return metric["value"] >= cfg["threshold"]


def check(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT features, prediction, processed_at FROM predictions "
                    "ORDER BY id DESC LIMIT %s", (WINDOW,))
        rows = cur.fetchall()
    if len(rows) < WINDOW:
        print(f"В журнале {len(rows)} записей из {WINDOW} - проверка отложена")
        return
    current = pd.DataFrame([r[0] for r in rows])[NUM + CAT]
    current[NUM] = current[NUM].astype(float)
    current["prediction"] = [str(r[1]) for r in rows]
    t_from, t_to = rows[-1][2], rows[0][2]
    if t_to == last_checked["to"]:
        return                      # новых записей нет - окно не изменилось
    last_checked["to"] = t_to

    snap = Report([DataDriftPreset(columns=NUM + CAT), ValueDrift(column="prediction")]).run(
        Dataset.from_pandas(current, data_definition=definition), ref_ds)
    metrics = snap.dict()["metrics"]
    summary = next(m for m in metrics if m["metric_name"].startswith("DriftedColumnsCount"))
    per_col = [m for m in metrics if m["metric_name"].startswith("ValueDrift")]
    features = [(m["config"]["column"], float(m["value"]), bool(is_drifted(m)))
                for m in per_col if m["config"]["column"] != "prediction"]
    pred = next(m for m in per_col if m["config"]["column"] == "prediction")
    share = summary["value"]["share"]
    dataset_drift = share >= summary["config"]["drift_share"]

    name = f"drift_{datetime.now():%Y%m%d_%H%M%S}.html"
    snap.save_html(f"{REPORTS}/{name}")
    shutil.copy(f"{REPORTS}/{name}", f"{REPORTS}/index.html")

    with conn.cursor() as cur:
        cur.execute("INSERT INTO drift_reports (window_size, window_from, window_to, drifted_columns, "
                    "total_columns, drift_share, dataset_drift, prediction_drift, report_file) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                    (WINDOW, t_from, t_to, int(summary["value"]["count"]), len(features), share,
                     bool(dataset_drift), float(pred["value"]), name))
        rid = cur.fetchone()[0]
        cur.executemany("INSERT INTO drift_features (report_id, feature, drift_score, drifted) VALUES (%s,%s,%s,%s)",
                        [(rid, f, s, d) for f, s, d in features])
    conn.commit()
    print(f"{datetime.now():%H:%M:%S} дрейф: {int(summary['value']['count'])}/{len(features)} признаков "
          f"({share:.0%}), dataset_drift={dataset_drift}, prediction_drift={pred['value']:.3f}")


def main():
    threading.Thread(target=serve_reports, daemon=True).start()
    print(f"Эталон: {len(reference)} записей; окно {WINDOW}, проверка каждые {INTERVAL} с")
    conn = None
    while True:
        try:
            if conn is None or conn.closed:
                conn = psycopg2.connect(DSN)
                conn.autocommit = True   # чтение журнала не должно держать транзакцию (блокирует TRUNCATE)
            check(conn)
        except Exception as e:  # noqa: BLE001 - мониторинг не должен падать из-за одной ошибки
            print("Ошибка проверки:", e)
            if conn is not None:
                conn.close()
            conn = None
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()

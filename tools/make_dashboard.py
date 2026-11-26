"""Генерирует дашборд Grafana services/grafana/dashboards/nids.json (запускать после изменения панелей)."""
import json
from pathlib import Path

DS = {"type": "grafana-postgresql-datasource", "uid": "nids-pg"}
OUT = Path(__file__).resolve().parent.parent / "services" / "grafana" / "dashboards" / "nids.json"
panels = []


def target(sql, fmt="table", ref="A"):
    return {"refId": ref, "datasource": DS, "rawQuery": True, "editorMode": "code", "format": fmt, "rawSql": sql}


def add(kind, title, grid, sqls, fmt="table", unit=None, thresholds=None, options=None, field=None, desc=""):
    defaults = {"unit": unit} if unit else {}
    if thresholds:
        defaults["thresholds"] = {"mode": "absolute",
                                  "steps": [{"color": c, "value": v} for v, c in thresholds]}
        defaults["color"] = {"mode": "thresholds"}
    defaults.update(field or {})
    panels.append({
        "id": len(panels) + 1, "type": kind, "title": title, "description": desc, "datasource": DS,
        "gridPos": dict(zip("xywh", grid)),
        "targets": [target(s, fmt, chr(65 + i)) for i, s in enumerate(sqls)],
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "options": options or {},
    })


LAST = "(SELECT * FROM predictions ORDER BY id DESC LIMIT 500) w"
stat_opts = {"colorMode": "background", "graphMode": "none", "textMode": "value_and_name",
             "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}}
# для текстовых значений (статус, версия модели) нужно явно разрешить строковые поля
text_opts = stat_opts | {"textMode": "value", "reduceOptions": {"calcs": ["lastNotNull"], "fields": "/.*/", "values": False}}

# --- верхний ряд: ключевые показатели
add("stat", "Обработано событий", [0, 0, 4, 4], ["SELECT count(*) AS \"Всего\" FROM predictions"],
    options=stat_opts, thresholds=[(None, "blue")])
add("stat", "Доля атак (500 последних)", [4, 0, 4, 4], [f"SELECT avg(prediction) AS \"Атаки\" FROM {LAST}"],
    unit="percentunit", options=stat_opts, thresholds=[(None, "green"), (0.5, "orange"), (0.7, "red")])
add("stat", "Точность модели (500 последних)", [8, 0, 4, 4],
    [f"SELECT avg((prediction = true_label)::int) AS \"Accuracy\" FROM {LAST}"],
    unit="percentunit", options=stat_opts | {"textMode": "value"}, thresholds=[(None, "red"), (0.9, "orange"), (0.97, "green")],
    desc="Доля совпадений предсказания с истинной меткой (в демонстрации метка приходит вместе с событием)")
add("stat", "Дрейф признаков (последняя проверка)", [12, 0, 4, 4],
    ["SELECT drift_share AS \"Доля признаков с дрейфом\" FROM drift_reports ORDER BY id DESC LIMIT 1"],
    unit="percentunit", options=stat_opts | {"textMode": "value"}, thresholds=[(None, "green"), (0.3, "orange"), (0.5, "red")],
    desc="Evidently DataDriftPreset: доля признаков, распределение которых отличается от эталона")
add("stat", "Статус данных", [16, 0, 4, 4],
    ["SELECT CASE WHEN dataset_drift THEN 'ДРЕЙФ' ELSE 'Норма' END AS \"Статус\" FROM drift_reports ORDER BY id DESC LIMIT 1"],
    options=text_opts,
    field={"mappings": [{"type": "value", "options": {"ДРЕЙФ": {"color": "red", "index": 0},
                                                      "Норма": {"color": "green", "index": 1}}}],
           "color": {"mode": "thresholds"}, "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}]}})
add("stat", "Версия модели", [20, 0, 4, 4],
    ["SELECT model_version AS \"Модель\" FROM predictions ORDER BY id DESC LIMIT 1"],
    options=text_opts, thresholds=[(None, "purple")])

# --- графики
ts_opts = {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
           "tooltip": {"mode": "multi"}}
add("timeseries", "Поток событий (за 10 с)", [0, 4, 12, 8],
    ["SELECT to_timestamp(floor(extract(epoch FROM processed_at)/10)*10) AS time, "
     "count(*) AS \"Всего\", sum(prediction) AS \"Атаки\" FROM predictions "
     "WHERE $__timeFilter(processed_at) GROUP BY 1 ORDER BY 1"],
    fmt="time_series", options=ts_opts, field={"custom": {"drawStyle": "bars", "fillOpacity": 60}})
add("timeseries", "Доля признаков с дрейфом (Evidently)", [12, 4, 12, 8],
    ["SELECT checked_at AS time, drift_share AS \"Доля признаков с дрейфом\" "
     "FROM drift_reports WHERE $__timeFilter(checked_at) ORDER BY 1"],
    fmt="time_series", unit="percentunit", options=ts_opts,
    field={"min": 0, "max": 1, "custom": {"thresholdsStyle": {"mode": "line+area"}, "lineWidth": 2, "pointSize": 6, "showPoints": "always"},
           "color": {"mode": "fixed", "fixedColor": "blue"},
           "thresholds": {"mode": "absolute", "steps": [{"color": "transparent", "value": None}, {"color": "red", "value": 0.5}]}},
    desc="Порог 0,5: если дрейф у половины признаков и более, Evidently фиксирует дрейф набора данных")
add("timeseries", "Точность модели по истинным меткам (за 10 с)", [0, 12, 12, 8],
    ["SELECT to_timestamp(floor(extract(epoch FROM processed_at)/10)*10) AS time, "
     "avg((prediction = true_label)::int) AS \"Accuracy\", "
     "avg(CASE WHEN true_label = 1 THEN prediction END) AS \"Recall (атаки)\" FROM predictions "
     "WHERE $__timeFilter(processed_at) GROUP BY 1 ORDER BY 1"],
    fmt="time_series", unit="percentunit", options=ts_opts, field={"min": 0, "max": 1})
add("bargauge", "Признаки с наибольшим дрейфом (последняя проверка)", [12, 12, 12, 8],
    ["SELECT feature AS \"Признак\", drift_score AS \"Оценка дрейфа\" FROM drift_features "
     "WHERE report_id = (SELECT max(id) FROM drift_reports) ORDER BY drift_score DESC LIMIT 10"],
    options={"orientation": "horizontal", "displayMode": "gradient", "showUnfilled": True,
             "reduceOptions": {"calcs": [], "fields": "", "values": True}},
    thresholds=[(None, "green"), (0.1, "orange"), (0.5, "red")])
add("timeseries", "Задержка ответа модели, мс", [0, 20, 12, 7],
    ["SELECT to_timestamp(floor(extract(epoch FROM processed_at)/10)*10) AS time, "
     "avg(latency_ms) AS \"Среднее\", max(latency_ms) AS \"Максимум\" FROM predictions "
     "WHERE $__timeFilter(processed_at) GROUP BY 1 ORDER BY 1"],
    fmt="time_series", unit="ms", options=ts_opts)
add("table", "Журнал предсказаний (последние записи)", [12, 20, 12, 7],
    ["SELECT to_char(processed_at AT TIME ZONE 'Europe/Moscow', 'HH24:MI:SS') AS \"Время\", scenario AS \"Сценарий\", "
     "features->>'service' AS \"Сервис\", category AS \"Истинный класс\", "
     "CASE WHEN prediction = 1 THEN 'ATTACK' ELSE 'normal' END AS \"Решение\", "
     "round(probability::numeric, 3) AS \"P(атака)\" FROM predictions ORDER BY id DESC LIMIT 20"],
    options={"showHeader": True, "cellHeight": "sm"})

dashboard = {
    "uid": "nids-monitoring", "title": "NIDS — мониторинг модели и дрейфа данных", "tags": ["mlops", "nids"],
    "timezone": "browser", "schemaVersion": 39, "refresh": "5s", "editable": True,
    "time": {"from": "now-30m", "to": "now"}, "panels": panels,
}
OUT.write_text(json.dumps(dashboard, ensure_ascii=False, indent=2), encoding="utf-8")
print("записан", OUT)

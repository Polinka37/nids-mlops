-- Журнал предсказаний (записывает рабочий процесс n8n)
CREATE TABLE predictions (
    id            BIGSERIAL PRIMARY KEY,
    event_id      TEXT        NOT NULL,
    event_ts      TIMESTAMPTZ NOT NULL,
    scenario      TEXT,
    features      JSONB       NOT NULL,
    true_label    SMALLINT,               -- истинная метка (известна в демонстрации, для оценки качества)
    category      TEXT,
    prediction    SMALLINT    NOT NULL,   -- 1 - атака, 0 - нормальное соединение
    probability   REAL        NOT NULL,
    model_version TEXT,
    latency_ms    REAL,
    processed_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ON predictions (processed_at);

-- Результаты проверок дрейфа (записывает drift-monitor на основе Evidently)
CREATE TABLE drift_reports (
    id               BIGSERIAL PRIMARY KEY,
    checked_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    window_size      INT,
    window_from      TIMESTAMPTZ,
    window_to        TIMESTAMPTZ,
    drifted_columns  INT,
    total_columns    INT,
    drift_share      REAL,
    dataset_drift    BOOLEAN,
    prediction_drift REAL,               -- p-value / расстояние для доли атак в предсказаниях
    report_file      TEXT
);

CREATE TABLE drift_features (
    report_id   BIGINT REFERENCES drift_reports(id) ON DELETE CASCADE,
    feature     TEXT,
    drift_score REAL,
    drifted     BOOLEAN
);

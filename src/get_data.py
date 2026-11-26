"""Выгрузка набора KDD Cup 99 (10 %) в data/raw/kddcup99_10.csv.

Набор загружается через sklearn.datasets.fetch_kddcup99 (источник - UCI KDD Archive).
Полученный CSV ставится под контроль DVC командой `dvc add data/raw/kddcup99_10.csv`,
поэтому скрипт нужен только один раз - при создании проекта.
"""
from sklearn.datasets import fetch_kddcup99

from common import RAW_CSV


def main():
    df = fetch_kddcup99(percent10=True, as_frame=True).frame
    df["labels"] = df["labels"].map(lambda v: (v.decode() if isinstance(v, bytes) else v).rstrip("."))
    RAW_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(RAW_CSV, index=False)
    print(f"{RAW_CSV.name}: {len(df)} записей, {df.shape[1] - 1} признаков")


if __name__ == "__main__":
    main()

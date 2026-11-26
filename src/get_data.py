"""Выгрузка набора KDD Cup 99 (10 %) в data/raw/kddcup99_10.csv.

Набор загружается через sklearn.datasets.fetch_kddcup99 (источник - UCI KDD Archive).
Полученный CSV ставится под контроль DVC командой `dvc add data/raw/kddcup99_10.csv`,
поэтому скрипт нужен только один раз - при создании проекта.
"""
from sklearn.datasets import fetch_kddcup99

from common import RAW_CSV


def main():
    df = fetch_kddcup99(percent10=True, as_frame=True).frame
    # sklearn отдаёт строковые признаки как bytes - декодируем, иначе в CSV попадёт "b'tcp'"
    for col in ["protocol_type", "service", "flag", "labels"]:
        df[col] = df[col].map(lambda v: v.decode() if isinstance(v, bytes) else v)
    df["labels"] = df["labels"].str.rstrip(".")
    RAW_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(RAW_CSV, index=False)
    print(f"{RAW_CSV.name}: {len(df)} записей, {df.shape[1] - 1} признаков")


if __name__ == "__main__":
    main()

"""Stage 2: load the hourly series into a GridDB TIME_SERIES container.

Creating the container is idempotent (skipped if it already exists), and because
the timestamp is the rowkey, re-running simply upserts the same rows.
"""
from pathlib import Path

import pandas as pd

from griddb import GridDBClient

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "household_power_hourly.csv"
CONTAINER = "home_power_hourly"
COLUMNS = [
    ("ts", "TIMESTAMP"),
    ("active_power_kw", "DOUBLE"),
    ("voltage_v", "DOUBLE"),
    ("intensity_a", "DOUBLE"),
    ("sub_kitchen_wh", "DOUBLE"),
    ("sub_laundry_wh", "DOUBLE"),
    ("sub_climate_wh", "DOUBLE"),
]


def main() -> None:
    df = pd.read_csv(CSV, parse_dates=["dt"])
    ts = df["dt"].dt.strftime("%Y-%m-%dT%H:%M:%S.000Z").tolist()
    metrics = [name for name, _ in COLUMNS[1:]]
    values = df[metrics].astype(float).values.tolist()
    rows = [[t] + v for t, v in zip(ts, values)]

    client = GridDBClient()
    created = client.create_timeseries(CONTAINER, COLUMNS)
    print(f"Container '{CONTAINER}': {'created' if created else 'already exists'}")
    client.put_rows(CONTAINER, rows, batch=2000)
    print(f"Loaded {len(rows):,} rows into '{CONTAINER}'")


if __name__ == "__main__":
    main()

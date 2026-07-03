"""Stage 1 (ETL): turn the raw UCI minute-level readings into a clean hourly CSV.

The raw file is ~2.08M rows of one-minute measurements. We parse the timestamps,
coerce the '?' missing markers to NaN, then resample to hourly: mean for the
instantaneous quantities (power, voltage, current) and sum for the sub-metering
energy counters. The result (~34k rows) is committed as
data/household_power_hourly.csv so the analysis is reproducible without the 127MB
raw file.
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "household_power_consumption.txt"
OUT = ROOT / "data" / "household_power_hourly.csv"


def main() -> None:
    raw = pd.read_csv(
        RAW,
        sep=";",
        na_values="?",
        dtype={"Date": "string", "Time": "string"},
        low_memory=False,
    )
    dt = pd.to_datetime(raw["Date"] + " " + raw["Time"], format="%d/%m/%Y %H:%M:%S")
    raw = raw.drop(columns=["Date", "Time"]).set_index(dt).sort_index()
    raw.index.name = "dt"

    hourly = pd.DataFrame(
        {
            "active_power_kw": raw["Global_active_power"].resample("h").mean(),
            "voltage_v": raw["Voltage"].resample("h").mean(),
            "intensity_a": raw["Global_intensity"].resample("h").mean(),
            "sub_kitchen_wh": raw["Sub_metering_1"].resample("h").sum(min_count=1),
            "sub_laundry_wh": raw["Sub_metering_2"].resample("h").sum(min_count=1),
            "sub_climate_wh": raw["Sub_metering_3"].resample("h").sum(min_count=1),
        }
    ).dropna().round(3)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    hourly.to_csv(OUT)
    print(f"Wrote {len(hourly):,} hourly rows to {OUT}")
    print(f"Range: {hourly.index.min()}  ->  {hourly.index.max()}")
    print(hourly.head(3).to_string())


if __name__ == "__main__":
    main()

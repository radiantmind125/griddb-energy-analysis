# Home Electricity Time-Series Analysis with GridDB and Python

Companion code for the blog post *What Four Years of a Home's Electricity Use Reveals*.
It loads the UCI *Individual Household Electric Power Consumption* dataset into GridDB
(free Cloud tier, Web API) and analyses four years of hourly demand: daily load curves,
weekday vs weekend, seasonality, and sub-metering.

## Pipeline

| Stage | Script | What it does |
|------|--------|--------------|
| 1 | `src/prepare_data.py` | Resample ~2.08M raw minute rows to 34,168 hourly rows (`data/household_power_hourly.csv`). |
| 2 | `src/load_griddb.py`  | Create a TIME_SERIES container and bulk-load the hourly series. |
| 3 | `src/analyze.py`      | Read the series back from GridDB into pandas and write five charts to `images/`. |

## Prerequisites

- Python 3.10+
- A free [GridDB Cloud](https://www.griddb.net/) account (Web API)

## Setup

```bash
git clone https://github.com/radiantmind125/griddb-energy-analysis.git
cd griddb-energy-analysis
pip install -r requirements.txt
cp .env.example .env      # then fill in GRIDDB_WEBAPI_URL / GRIDDB_USER / GRIDDB_PASSWORD
```

## Get the raw data (optional)

The resampled `data/household_power_hourly.csv` is committed, so you can skip straight to
loading. To regenerate it from the 127 MB raw file:

```bash
mkdir -p data/raw
curl -L -o data/raw/household.zip \
  "https://archive.ics.uci.edu/static/public/235/individual+household+electric+power+consumption.zip"
unzip data/raw/household.zip -d data/raw
python src/prepare_data.py
```

## Run

```bash
python src/load_griddb.py    # hourly CSV -> GridDB
python src/analyze.py        # GridDB -> pandas -> charts in images/
```

## Notes

- **Free tier uses the Web API.** Every call is HTTPS + JSON via `requests`; no GridDB driver needed.
- **User-Agent.** GridDB Cloud's gateway blocks the default `python-requests` User-Agent on writes, so the client sets a plain one.
- **Timestamps** are stored as the meter's local clock time (marked UTC) so hour-of-day analysis stays meaningful.
- **Data**: [UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption).

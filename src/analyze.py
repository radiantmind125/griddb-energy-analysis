"""Stage 3: pull the series back out of GridDB and analyse it.

The data lives in GridDB now, not in the CSV: a single SQL SELECT streams all
34k hourly rows into a pandas DataFrame, and one TQL TIME_AVG shows GridDB doing
a time-weighted aggregation server-side. Everything else is pandas + matplotlib,
writing five charts into images/.
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from griddb import GridDBClient  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "images"
IMG.mkdir(exist_ok=True)
CONTAINER = "home_power_hourly"


def load_from_griddb() -> pd.DataFrame:
    client = GridDBClient()
    resp = client.sql_select(f"SELECT * FROM {CONTAINER} ORDER BY ts")
    cols = [c["name"] for c in resp[0]["columns"]]
    df = pd.DataFrame(resp[0]["results"], columns=cols)
    df["ts"] = pd.to_datetime(df["ts"])
    df = df.set_index("ts").astype(float)
    df.attrs["time_avg_kw"] = client.tql(
        CONTAINER, "select TIME_AVG(active_power_kw)"
    )[0]["results"][0][0]
    return df


def main() -> None:
    df = load_from_griddb()
    print(f"Loaded {len(df):,} hourly rows from GridDB "
          f"({df.index.min()} -> {df.index.max()})")
    print(f"GridDB TIME_AVG(active_power_kw) = {df.attrs['time_avg_kw']:.3f} kW")

    hour = df.index.hour
    is_weekend = df.index.dayofweek >= 5
    month = df.index.month

    # 1. Average daily load curve
    by_hour = df.groupby(hour)["active_power_kw"].mean()
    peak_hour, trough_hour = int(by_hour.idxmax()), int(by_hour.idxmin())
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(by_hour.index, by_hour.values, marker="o", color="#c0392b")
    ax.set(title="Average electricity demand by hour of day",
           xlabel="Hour of day", ylabel="Mean active power (kW)", xticks=range(0, 24, 2))
    ax.grid(alpha=0.3)
    fig.savefig(IMG / "daily_load_curve.png", dpi=110, bbox_inches="tight")
    plt.close(fig)

    # 2. Weekday vs weekend
    wd = df[~is_weekend].groupby(df[~is_weekend].index.hour)["active_power_kw"].mean()
    we = df[is_weekend].groupby(df[is_weekend].index.hour)["active_power_kw"].mean()
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(wd.index, wd.values, marker="o", label="Weekday", color="#2c3e50")
    ax.plot(we.index, we.values, marker="s", label="Weekend", color="#e67e22")
    ax.set(title="Weekday vs weekend demand", xlabel="Hour of day",
           ylabel="Mean active power (kW)", xticks=range(0, 24, 2))
    ax.legend()
    ax.grid(alpha=0.3)
    fig.savefig(IMG / "weekday_vs_weekend.png", dpi=110, bbox_inches="tight")
    plt.close(fig)

    # 3. Monthly average (seasonality)
    monthly = df["active_power_kw"].resample("MS").mean()
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(monthly.index, monthly.values, color="#2980b9")
    ax.set(title="Monthly average demand (seasonality)", xlabel="Month",
           ylabel="Mean active power (kW)")
    ax.grid(alpha=0.3)
    fig.savefig(IMG / "monthly_trend.png", dpi=110, bbox_inches="tight")
    plt.close(fig)

    # 4. Hour x month heatmap
    pivot = df.groupby([month, hour])["active_power_kw"].mean().unstack(0)
    fig, ax = plt.subplots(figsize=(9, 5))
    im = ax.imshow(pivot.values, aspect="auto", origin="lower", cmap="inferno",
                   extent=[0.5, 12.5, -0.5, 23.5])
    ax.set(title="Mean active power (kW) by hour and month",
           xlabel="Month", ylabel="Hour of day", xticks=range(1, 13))
    fig.colorbar(im, ax=ax, label="kW")
    fig.savefig(IMG / "hour_month_heatmap.png", dpi=110, bbox_inches="tight")
    plt.close(fig)

    # 5. Sub-metering by hour
    subs = df.groupby(hour)[["sub_kitchen_wh", "sub_laundry_wh", "sub_climate_wh"]].mean()
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.stackplot(subs.index, subs["sub_kitchen_wh"], subs["sub_laundry_wh"],
                 subs["sub_climate_wh"], labels=["Kitchen", "Laundry", "Water-heater / AC"],
                 colors=["#16a085", "#8e44ad", "#d35400"], alpha=0.85)
    ax.set(title="Average sub-metered energy by hour of day", xlabel="Hour of day",
           ylabel="Mean energy per hour (Wh)", xticks=range(0, 24, 2))
    ax.legend(loc="upper left")
    ax.grid(alpha=0.3)
    fig.savefig(IMG / "submetering_by_hour.png", dpi=110, bbox_inches="tight")
    plt.close(fig)

    # Key figures for the article
    total_global_wh = (df["active_power_kw"] * 1000).sum()
    total_sub_wh = df[["sub_kitchen_wh", "sub_laundry_wh", "sub_climate_wh"]].values.sum()
    metered_share = total_sub_wh / total_global_wh
    winter = monthly[monthly.index.month.isin([12, 1, 2])].mean()
    summer = monthly[monthly.index.month.isin([6, 7, 8])].mean()
    sub_totals = df[["sub_kitchen_wh", "sub_laundry_wh", "sub_climate_wh"]].sum()
    print("\n--- key figures ---")
    print(f"peak hour {peak_hour}:00 = {by_hour.max():.2f} kW; "
          f"trough hour {trough_hour}:00 = {by_hour.min():.2f} kW")
    print(f"weekday peak {wd.max():.2f} kW @ {int(wd.idxmax())}:00; "
          f"weekend peak {we.max():.2f} kW @ {int(we.idxmax())}:00")
    print(f"winter avg {winter:.2f} kW vs summer avg {summer:.2f} kW ({winter / summer:.2f}x)")
    print(f"sub-meters cover {metered_share:.1%} of total energy; "
          f"'other' = {1 - metered_share:.1%}")
    print("sub totals (kWh):", {k: round(v / 1000) for k, v in sub_totals.items()})
    print("charts written to", IMG)


if __name__ == "__main__":
    main()

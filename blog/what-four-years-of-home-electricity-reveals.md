# What Four Years of a Home's Electricity Use Reveals: A Time-Series Analysis with GridDB and Python

A household electricity meter, read once a minute, turns out to be a surprisingly candid sensor. Over four years it records when people wake up, when they cook, when they travel, and how hard the winter bites. The only real requirement is somewhere to keep two million timestamped readings and a quick way to ask questions of them.

This post takes the UCI *Individual Household Electric Power Consumption* dataset, loads it into GridDB as a time-series store, and then digs into what it actually says about how one household near Paris ran its home between December 2006 and November 2010. The analysis is Python and pandas; GridDB is the database behind it, holding the series and doing the time-based aggregation. Everything is reproducible, and the code is on GitHub (link at the end).

## The dataset

The data is a public release from the UCI Machine Learning Repository: 2,075,259 one-minute measurements from a single home. Each row carries the whole-house active power draw in kilowatts, plus voltage, current, and three sub-meters:

- **Sub-meter 1, kitchen:** dishwasher, oven, microwave
- **Sub-meter 2, laundry:** washing machine, tumble dryer, fridge, a light
- **Sub-meter 3, climate:** an electric water heater and an air conditioner

Missing readings are marked with a `?`, and there are a few stretches where the meter dropped out entirely. It is real data, gaps and all.

Two million minute-level rows is finer resolution than we need to see daily and seasonal behaviour, so the first step is to resample to hourly: the mean for the instantaneous quantities (power, voltage, current) and the sum for the sub-meter energy counters. A few seconds of pandas leaves 34,168 clean hourly rows.

```python
raw = pd.read_csv(RAW, sep=";", na_values="?", low_memory=False,
                  dtype={"Date": "string", "Time": "string"})
dt = pd.to_datetime(raw["Date"] + " " + raw["Time"], format="%d/%m/%Y %H:%M:%S")
raw = raw.drop(columns=["Date", "Time"]).set_index(dt).sort_index()

hourly = pd.DataFrame({
    "active_power_kw": raw["Global_active_power"].resample("h").mean(),
    "sub_kitchen_wh":  raw["Sub_metering_1"].resample("h").sum(min_count=1),
    "sub_laundry_wh":  raw["Sub_metering_2"].resample("h").sum(min_count=1),
    "sub_climate_wh":  raw["Sub_metering_3"].resample("h").sum(min_count=1),
    # ...voltage and current too
}).dropna().round(3)
```

About 1.25% of the minutes are missing, in a handful of contiguous stretches where the meter went offline. Resampling absorbs that without any fuss: an hour with some readings is averaged over whatever it has, and the roughly 430 hours with no readings at all are dropped, which is why 34,168 hourly rows come out of a possible 34,600 or so. Nothing is imputed; the gaps are simply not counted.

## Why put it in a database at all?

You could run all of this straight off the CSV, so it is fair to ask what a database actually buys you. The answer shows up when the dataset stops being one home. A TIME_SERIES container keeps rows ordered by their timestamp, so a query for "every reading in March 2008" or "the hourly average for this meter" reads only the slice it needs instead of scanning a flat file end to end, and an aggregate like the average below is computed inside the database rather than in my Python process. This one home is two million raw readings over four years; a thousand of them reporting every minute would add more than a million rows a day. That is the scale where flat files stop being an option, and the code you write against one home is the code you run against a thousand.

## Getting the data in

Loading is two calls: create the container with a schema, then PUT the rows in batches.

```python
client.create_timeseries("home_power_hourly", [
    ("ts", "TIMESTAMP"),          ("active_power_kw", "DOUBLE"),
    ("voltage_v", "DOUBLE"),      ("intensity_a", "DOUBLE"),
    ("sub_kitchen_wh", "DOUBLE"), ("sub_laundry_wh", "DOUBLE"),
    ("sub_climate_wh", "DOUBLE")])

client.put_rows("home_power_hourly", rows, batch=2000)   # 34k rows, ~18 requests
```

One practical gotcha, because it cost me a puzzling few minutes: GridDB Cloud sits behind an Azure gateway whose default rules block the `python-requests` User-Agent outright. The identical call works from curl and comes back a bare `403` from Python. Setting a plain User-Agent on the session clears it:

```python
session.headers["User-Agent"] = "griddb-energy-analysis/1.0"
```

## Pulling it back out for analysis

With the data in GridDB, the analysis reads from the database rather than the CSV. A single SQL `SELECT` streams all 34k rows into a pandas DataFrame, and while we are connected, GridDB will compute a time-weighted average server-side with TQL:

```python
resp = client.sql_select("SELECT * FROM home_power_hourly ORDER BY ts")
df = pd.DataFrame(resp[0]["results"],
                  columns=[c["name"] for c in resp[0]["columns"]])

client.tql("home_power_hourly", "select TIME_AVG(active_power_kw)")
# -> 1.092   (kW, time-weighted across the full four years)
```

So over four years this home pulled about **1.1 kW** on average. That single number hides everything interesting, though, and the hourly detail is where the story lives.

## The daily rhythm

![Average electricity demand by hour of day](../images/daily_load_curve.png)

Group every hour by its position in the day and you get the household's average load curve, and it reads like a daily routine. Demand bottoms out at **0.44 kW around 4 AM**, when little more than the fridge and standby loads are running. It climbs through a morning bump just after 7 AM (about 1.5 kW), eases off through the working day, then builds to a hard evening peak of **1.90 kW at 8 PM**: dinner, appliances, lights, everyone home. That is a **4.3x swing** between the quietest and busiest hours of an average day, and it is exactly the kind of peak that utilities build their pricing around.

## Weekdays versus weekends

![Weekday vs weekend demand](../images/weekday_vs_weekend.png)

Splitting the week apart separates two routines. Weekdays show the sharper, later evening spike you would expect from people arriving home from work, at **1.85 kW around 9 PM**. Weekends run higher overall and peak earlier, at **2.05 kW near 7 PM**, and they never sink into the flat mid-day lull that weekdays have, because someone is home using the house all afternoon.

## The seasons

![Monthly average demand](../images/monthly_trend.png)

Zoom out to a monthly average and the seasons take over. Winter months average **1.44 kW against 0.73 kW in summer**, very nearly double. In a home whose largest metered load is an electric water heater, that fits: cold incoming water takes far more energy to bring up to temperature, and the darker months add lighting on top.

![Mean active power by hour and month](../images/hour_month_heatmap.png)

The hour-by-month heatmap is my favourite view of the whole dataset. Each column is a calendar month, each row an hour of the day, and colour is average power. The bright evening band across hours 19 to 21 is present all year but blazes from November through March. Then look at month 8: **August is dark at every single hour.** This household effectively switched off for the month, the classic summer holiday written straight into the electricity.

## Where the power actually goes

![Average sub-metered energy by hour of day](../images/submetering_by_hour.png)

Stacking the three sub-meters by hour shows which circuits drive the day. The climate circuit (water heater and AC) dominates, with a big morning surge as the tank reheats after overnight use. The kitchen spikes at the obvious moments, a small bump at lunch and a larger one at dinner. Laundry rides mostly in the evening.

The most revealing figure, though, is the one that is not on any chart. Add up all three sub-meters across four years and they account for only **48.8% of the home's total energy**. The other **51.2%**, which is lighting, wall sockets, electronics, and everything not on a named circuit, is simply invisible to the sub-meters. If you are building anything that reasons about home energy, that number is worth remembering: the circuits you can see may be the minority of what you are trying to explain. Of the metered half, the climate circuit alone is roughly **13,200 kWh**, against about 2,700 for laundry and 2,300 for the kitchen.

## Wrapping up

None of this analysis is exotic; it is `groupby` and `resample`. It works cleanly only because the data sits somewhere that makes time-slicing cheap. GridDB held the four-year series as one TIME_SERIES container, handed the whole thing back in a single query, and computed the time-weighted average without shipping a row to the client. From here the same container feeds the obvious next steps, none of which need the raw file again: a short-term load forecast, an anomaly detector that flags an hour drawing far more than its usual for that time of day and season, or a live dashboard that reads the most recent hours straight from GridDB.

The complete pipeline, from download and resample to load and analyse, is on GitHub. Point it at your own free GridDB Cloud instance, set three environment variables, and you will get the same charts.

**Full source and data:** [github.com/radiantmind125/griddb-energy-analysis](https://github.com/radiantmind125/griddb-energy-analysis)

*Dataset: [Individual Household Electric Power Consumption](https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption), UCI Machine Learning Repository.*

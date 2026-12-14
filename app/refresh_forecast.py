"""Bring AQI Watch up to today: fetch new hours, rebuild features, forecast 24/48/72 h ahead.

Reuses the cleaning and feature rules of AQI_Watch_Ortigas_EDA_Merge.ipynb and the
Logistic Regression search of AQI_Watch_Evaluation.ipynb, then writes:
  data/recorded_hourly.csv          every hour's PM2.5 and trailing 24-h average, through the latest reading
  evaluation/latest_forecasts.csv   Logistic Regression forecasts for every issue hour after replay_forecasts.csv

Run from the repository root (needs OPENAQ_API_KEY in the environment or notebooks/.env):
    python app/refresh_forecast.py .
"""
import json
import os
import sys
import time
from pathlib import Path

import holidays
import numpy as np
import pandas as pd
import requests
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, make_scorer
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

TZ = "Asia/Manila"
SENSOR_ID = 10253230  # Ortigas PM2.5 sensor (run_metadata.json)
LAT, LON = 14.58853, 121.05822
HORIZONS = (24, 48, 72)
RISK_BINS, RISK_LABELS = [-np.inf, 25, 35, np.inf], ["Good", "Fair", "Unhealthy or worse"]
# Same thresholds as the merge notebook
MIN_HOUR_COVERAGE, FLATLINE_HOURS, PM25_MAX_VALID, MINMAX_TOLERANCE = 25, 6, 1000, 0.06
MAX_INTERP_GAP_H, ROLLING_MIN_HOURS = 3, 18
WEATHER = ["temp_c", "humidity_pct", "wind_speed_kmh", "wind_dir_deg", "rain_mm"]


def api_key(root):
    key = os.environ.get("OPENAQ_API_KEY")
    env = root / "notebooks" / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "OPENAQ_API_KEY":
                key = value.strip().strip("\"'")
    if not key:
        raise SystemExit("Set OPENAQ_API_KEY (environment or notebooks/.env).")
    return key


def fetch_pm25(key, date_from, date_to):
    rows, page = [], 1
    while True:
        for _ in range(4):
            r = requests.get(f"https://api.openaq.org/v3/sensors/{SENSOR_ID}/hours", timeout=60,
                             headers={"X-API-Key": key},
                             params={"datetime_from": f"{date_from}T00:00:00Z", "datetime_to": f"{date_to}T23:59:59Z",
                                     "limit": 1000, "page": page})
            if r.status_code != 429:
                break
            time.sleep(int(r.headers.get("x-ratelimit-reset", 60) or 60))
        r.raise_for_status()
        results = r.json().get("results", [])
        for x in results:
            s, c = x.get("summary") or {}, x.get("coverage") or {}
            rows.append({"datetime_utc": x["period"]["datetimeFrom"]["utc"], "pm25": x["value"],
                         "pm25_min": s.get("min"), "pm25_max": s.get("max"),
                         "observed_count": c.get("observedCount"), "percent_coverage": c.get("percentComplete")})
        if len(results) < 1000:
            return pd.DataFrame(rows)
        page += 1
        time.sleep(1.1)


def clean_pm25(raw, index):
    """Notebook section 3.1 rules: dedupe, range, own min/max, coverage, stuck sensor."""
    if raw.empty:
        return pd.Series(np.nan, index=index)
    raw["datetime_utc"] = pd.to_datetime(raw["datetime_utc"], utc=True)
    raw = (raw.reset_index(names="api_order")
              .sort_values(["datetime_utc", "observed_count", "api_order"], na_position="first", kind="stable")
              .drop_duplicates("datetime_utc", keep="last"))
    raw.index = raw["datetime_utc"].dt.tz_convert(TZ)
    a = raw.reindex(index)
    pm = a["pm25"].astype(float)
    bad = ((pm < 0) | (pm > PM25_MAX_VALID)
           | (pm < a["pm25_min"] - MINMAX_TOLERANCE) | (pm > a["pm25_max"] + MINMAX_TOLERANCE)
           | (a["percent_coverage"] < MIN_HOUR_COVERAGE))
    pm = pm.mask(bad.fillna(False))
    # shortcut: a stuck run that started before the fetched range is counted from the range start only
    run_len = pm.groupby(pm.ne(pm.shift()).cumsum()).transform("size").where(pm.notna())
    return pm.mask(run_len >= FLATLINE_HOURS)


def fetch_weather(start, end):
    # The archive API lags ~5 days, so new hours come from the forecast API's recent-past data.
    r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=120, params={
        "latitude": LAT, "longitude": LON, "start_date": start, "end_date": end,
        "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,rain",
        "wind_speed_unit": "kmh", "timezone": TZ})
    r.raise_for_status()
    w = pd.DataFrame(r.json()["hourly"]).rename(columns={
        "time": "datetime_local", "temperature_2m": "temp_c", "relative_humidity_2m": "humidity_pct",
        "wind_speed_10m": "wind_speed_kmh", "wind_direction_10m": "wind_dir_deg", "rain": "rain_mm"})
    w["datetime_local"] = pd.to_datetime(w["datetime_local"]).dt.tz_localize(TZ)
    return w.set_index("datetime_local")


def interpolate_short_gaps(s, max_gap):
    miss = s.isna()
    run_len = miss.groupby(miss.ne(miss.shift()).cumsum()).transform("size")
    fillable = miss & (run_len <= max_gap)
    filled = s.where(~fillable, s.interpolate(method="time", limit_area="inside"))
    return filled, (fillable & filled.notna()).astype(int)


def day_period(h):
    if 6 <= h <= 9:
        return "morning_rush"
    if 10 <= h <= 16:
        return "midday"
    if 17 <= h <= 20:
        return "evening_rush"
    return "night"


def add_features(m):
    """Notebook sections 1.6 and 4.4 to 4.6 features, on an hourly frame indexed by local time."""
    t = m.index
    m["hour"], m["day_of_week"], m["month"] = t.hour, t.dayofweek, t.month
    m["is_weekend"] = (t.dayofweek >= 5).astype(int)
    ph = holidays.Philippines(years=range(t.year.min(), t.year.max() + 1))
    m["is_holiday"] = [int(d in ph) for d in t.date]
    for p in ("evening_rush", "midday", "morning_rush", "night"):
        m[f"period_{p}"] = (m["hour"].map(day_period) == p).astype(int)
    wet = t.month.isin([6, 7, 8, 9, 10, 11])
    m["season_dry"], m["season_wet"] = (~wet).astype(int), wet.astype(int)
    pm = m["pm25"]
    m["pm25_24h"] = pm.rolling(24, min_periods=ROLLING_MIN_HOURS).mean()
    m["risk_class"] = pd.cut(m["pm25_24h"], bins=RISK_BINS, labels=RISK_LABELS, right=True).astype(object)
    m["pm25_lag1"], m["pm25_lag24"] = pm.shift(1), pm.shift(24)
    m["rain_24h_mm"] = m["rain_mm"].rolling(24, min_periods=ROLLING_MIN_HOURS).sum()
    m["wind_24h_kmh"] = m["wind_speed_kmh"].rolling(24, min_periods=ROLLING_MIN_HOURS).mean()
    m["wind_dir_sin"], m["wind_dir_cos"] = np.sin(np.radians(m["wind_dir_deg"])), np.cos(np.radians(m["wind_dir_deg"]))
    return m


def train_models(ready, features, info):
    """AQI_Watch_Evaluation.ipynb: the same folds, grid and scorer, Logistic Regression only."""
    train = ready[ready["split"] == "train"].reset_index(drop=True)
    gap = pd.Timedelta(hours=info["split_gap_hours"])
    folds = []
    for earlier, later in TimeSeriesSplit(n_splits=3).split(train):
        keep = (train["ts"].iloc[earlier] + gap < train["ts"].iloc[later[0]]).to_numpy()
        folds.append((earlier[keep], later))
    scorer = make_scorer(f1_score, labels=RISK_LABELS, average="macro", zero_division=0)
    models = {}
    for h in HORIZONS:
        pipe = Pipeline([("scale", StandardScaler()), ("model", LogisticRegression(solver="lbfgs", max_iter=2000))])
        grid = {"model__C": [0.1, 1.0], "model__class_weight": [None, "balanced"]}
        models[h] = GridSearchCV(pipe, grid, scoring=scorer, cv=folds, refit=True).fit(
            train[features], train[f"target_{h}h"]).best_estimator_
    return models


def main(root, key=None):
    """Refresh both output files; returns a one-line summary. key overrides OPENAQ_API_KEY."""
    info = json.loads((root / "notebooks/data/model_features.json").read_text(encoding="utf-8"))
    features = info["inputs"]

    # 1. History already cleaned by the merge notebook, then the new hours since its END_DATE.
    hist = pd.read_csv(root / "notebooks/data/merged_hourly_full.csv",
                       usecols=["datetime_local", "pm25", "pm25_interpolated", *WEATHER])
    hist.index = pd.to_datetime(hist.pop("datetime_local"), utc=True).dt.tz_convert(TZ)
    now = pd.Timestamp.now(tz=TZ).floor("h")
    new_index = pd.date_range(hist.index[-1] + pd.Timedelta(hours=1), now, freq="h", tz=TZ)
    new = pd.DataFrame(index=new_index)
    if len(new_index):
        print(f"Fetching {len(new_index)} new hours: {new_index[0]:%Y-%m-%d %H:%M} to {now:%Y-%m-%d %H:%M}")
        raw = fetch_pm25(key or api_key(root), new_index[0].tz_convert("UTC").date(), now.tz_convert("UTC").date())
        new["pm25"] = clean_pm25(raw, new_index)
        new = new.join(fetch_weather(str(new_index[0].date()), str(now.date()))[WEATHER])
    merged = pd.concat([hist, new])
    merged.index.name = "datetime_local"
    assert merged.index.is_unique and merged.index.is_monotonic_increasing

    # 2. Same short-gap rule (≤3 h); hours already interpolated keep their flag, longer gaps stay empty.
    merged["pm25"], filled = interpolate_short_gaps(merged["pm25"], MAX_INTERP_GAP_H)
    merged["pm25_interpolated"] = (merged["pm25_interpolated"].fillna(0).astype(int) | filled)
    for col in WEATHER:
        merged[col], _ = interpolate_short_gaps(merged[col], MAX_INTERP_GAP_H)
    merged = add_features(merged)

    # 3. Retrain the evaluated models and confirm they reproduce the saved test forecasts.
    ready = pd.read_csv(root / "data/model_ready_hourly.csv")
    ready["ts"] = pd.to_datetime(ready["datetime_local"], utc=True).dt.tz_convert(TZ)
    models = train_models(ready, features, info)
    replay = pd.read_csv(root / "evaluation/replay_forecasts.csv")
    replay_ts = pd.to_datetime(replay["datetime_local"], utc=True).dt.tz_convert(TZ)
    test = ready[ready["split"] == "test"].set_index("ts").loc[replay_ts]
    for h in HORIZONS:
        match = (models[h].predict(test[features]) == replay[f"Logistic Regression {h}h"].to_numpy()).mean()
        print(f"{h}h model reproduces saved test forecasts: {match:.2%}")
        if match < 0.99:
            raise SystemExit("Retrained model differs from replay_forecasts.csv. Check scikit-learn version and data.")

    # 4. Forecast every issue hour after the saved replay that has all 23 inputs.
    issue = merged.loc[merged.index > replay_ts.max()].dropna(subset=features)
    if issue.empty:
        raise SystemExit("No new hour has all inputs (check the station's latest readings).")
    out = pd.DataFrame({"datetime_local": issue.index.astype(str)})
    for h in HORIZONS:
        out[f"Logistic Regression {h}h"] = models[h].predict(issue[features])
    out.to_csv(root / "evaluation/latest_forecasts.csv", index=False)

    rec = merged.loc[merged["pm25_24h"].notna(), ["pm25", "pm25_24h", "risk_class", "pm25_interpolated"]]
    rec.reset_index().assign(datetime_local=lambda d: d["datetime_local"].astype(str)).to_csv(
        root / "data/recorded_hourly.csv", index=False)

    last = issue.index[-1]
    print(f"Latest recorded hour: {rec.index[-1]:%Y-%m-%d %H:%M}. Latest forecast issued {last:%Y-%m-%d %H:%M}:")
    for h in HORIZONS:
        print(f"  {h}h -> {last + pd.Timedelta(hours=h):%a %b %d %H:%M}: {out[f'Logistic Regression {h}h'].iloc[-1]}")
    return f"recorded to {rec.index[-1]:%b %d %H:%M}, forecast issued {last:%b %d %H:%M}"


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve())

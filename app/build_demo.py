"""Build the December 2026 classroom replay using exported predictions."""
import csv
import json
import sys
from pathlib import Path


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def by_time(rows, key):
    result = {r[key]: r for r in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate timestamps in " + key)
    return result


def build(folder):
    names = ["Good", "Fair", "Unhealthy or worse"]
    data = read(folder / "data/model_ready_hourly.csv")
    test = by_time([r for r in data if r["split"] == "test"], "datetime_local")
    lr = by_time(read(folder / "evaluation/replay_forecasts.csv"), "datetime_local")
    alerts = read(folder / "ensemble_binary/alert_predictions.csv")
    votes = by_time([r for r in alerts if r["period"] == "Test" and r["horizon"] == "24"], "issue_hour")
    if len(test) != 2167 or test.keys() != lr.keys() or test.keys() != votes.keys():
        raise ValueError("Replay inputs must cover the same 2,167 test hours.")
    records = []
    for t in sorted(test):
        row, vote = test[t], votes[t]
        actual = [names.index(row[f"target_{h}h"]) for h in (24, 48, 72)]
        prediction = [names.index(lr[t][f"Logistic Regression {h}h"]) for h in (24, 48, 72)]
        flags = [int(vote[k]) for k in ("Linear SVM", "Nearest centroid", "LightGBM")]
        if int(vote["unhealthy"]) != (actual[0] == 2) or int(vote["Majority vote"]) != (sum(flags) >= 2):
            raise ValueError(f"Check vote and target at {t}")
        records.append([t[:13], round(float(row["pm25_24h"]), 2), names.index(row["risk_class"]),
                        prediction, actual, flags, int(row["pm25_interpolated"])])
    correct = [sum(r[3][i] == r[4][i] for r in records) for i in range(3)]
    flagged = [r for r in records if sum(r[5]) >= 2]
    if correct != [2047,2069,2052] or len(flagged) != 27 or sum(r[4][0]==2 for r in flagged) != 12:
        raise ValueError("Results differ from the presentation snapshot. Review model outputs first.")
    template = Path(__file__).with_name("replay.template").read_text(encoding="utf-8")
    output = folder / "AQI-Watch.html"
    output.write_text(template.replace("DATASET", json.dumps(records,separators=(",",":"))), encoding="utf-8")
    print(output)


if __name__ == "__main__":
    build(Path(sys.argv[1]))

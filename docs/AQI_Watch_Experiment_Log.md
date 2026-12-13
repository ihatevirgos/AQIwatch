# AQI Watch | Ensemble and binary warning experiments

**Change log · 13 December 2026 · Ortigas station · Historical evaluation**

The 24-hour majority vote is the strongest candidate from this experiment for a prototype. It detected 12 of 12 unhealthy test targets and generated 15 false-alert hours. All 12 hits came from a single episode. Across three earlier validation periods, only 21 of its 271 flags were correct. Treat the rule as exploratory.

## What changed

| Component | Implementation | Reason |
|---|---|---|
| Three-model vote | Convert each three-class prediction from Linear SVM, Nearest Centroid and LightGBM to 1 for Unhealthy or worse and 0 for Good or Fair. Raise an alert when at least two vote 1. | Measure whether agreement reduces false alarms. A Good/Fair/Unhealthy split gives one warning vote. |
| Binary training | For each horizon, combine Good and Fair into class 0 and encode Unhealthy or worse as 1 before fitting a new linear SVM and a new nearest-centroid classifier. | Test whether focusing the training objective on unhealthy conditions improves detection. |
| Binary agreement | Issue a flag only when both binary classifiers predict 1. | Measure the cost of requiring confirmation. |
| Reporting | Add warning precision, recall, false-positive rate, warning F1, false hours per 168 scored hours, per-hour votes and episode lead times. | Distinguish repeated hourly hits from independent episodes and quantify the cost of false alarms. |

The experiment adds a separate warning flag to the research workflow. The three-class forecasts still describe conditions exactly 24, 48 and 72 hours ahead. A positive flag refers to that specific future hour. The six-hour watch uses a different target and is evaluated separately. The deliverable is a Colab experiment and its outputs. Streamlit deployment and live data ingestion are outside this run.

## Evidence and reproducibility

1. Put the shared AQI_Watch folder in My Drive. The notebook reads `data/model_ready_hourly.csv`, `data/model_features.json` and the previous boosting run's `four_models/four_models_predictions.csv`. Use the hourly prediction file, which contains the timestamps needed for voting.
2. Open the supplied notebook in Colab and select **Runtime → Run all**. Allow Drive access. The notebook uses Python 3.10+ and the standard library for model fitting. The results tables use pandas in Colab.
3. The notebook builds the comparison in memory and writes three CSVs to `AQI_Watch/ensemble_binary`. Each rerun replaces those experiment CSVs. The saved tables in this report refer to the December 13 snapshot.
4. The original sample has 8,634 training rows, 33 gap rows and 2,167 test rows. The three expanding validation windows each use 2,158 rows. Training rows must precede validation by more than 72 clock hours. Estimate feature means and standard deviations on each training subset. Refit on all eligible training rows for the test. Each horizon uses all 23 original inputs.
5. Match LightGBM forecasts by period, horizon and timezone-aware issue hour. Check target time and actual class, reject duplicate or unmatched keys. The local run used the corresponding columns from the team's Colab export. Linear SVM and Nearest Centroid were refitted using the same Python routines as the previous comparison. Their unhealthy flags matched the earlier export across all 25,923 forecast rows.
6. The SVM uses inverse-frequency class weights, hinge loss, a regularized intercept, C = 0.01, 15 shuffled dual-coordinate passes and seed 42. The three-class version chooses the highest one-versus-rest score. The binary version fits one decision boundary and flags scores above zero. Nearest Centroid uses Euclidean distance in standardized feature space. The binary version computes one shared centroid for Good and Fair. The experiment uses fixed settings. LightGBM votes come from the prior 150-round model.

## 24-hour results

| Method | Validation hits / 45 | Validation false hours | Test hits / 12 | Test false hours | Test precision |
|---|---:|---:|---:|---:|---:|
| Linear SVM | 23 | 830 | 12 | 49 | 19.67% |
| Nearest Centroid | 20 | 423 | 12 | 73 | 14.12% |
| LightGBM | 19 | 123 | 0 | 39 | 0.00% |
| **Majority vote** | **21** | **250** | **12** | **15** | **44.44%** |
| Binary SVM | 24 | 2,541 | 12 | 280 | 4.11% |
| Binary centroid | 24 | 1,281 | 12 | 202 | 5.61% |
| Binary agreement | 24 | 1,178 | 12 | 144 | 7.69% |

Compared with Linear SVM, the vote removed 34 of 49 false-alert hours in testing (69.4%). In validation it removed 580 of 830 false hours while missing two additional unhealthy targets. Binary agreement gained three validation hits over majority voting at a cost of 928 additional false hours.

### Majority vote by period

| Period | Scored hours | Hits / unhealthy targets | False hours | First matching signal → observed onset, Manila | Potential lead |
|---|---:|---:|---:|---|---:|
| Validation 1 | 2,158 | 1 / 25 | 52 | Jan 1, 2025 01:00 → Jan 1 03:00 | 2 h |
| Validation 2 | 2,158 | N/A | 98 | No positive target | N/A |
| Validation 3 | 2,158 | 20 / 20 | 100 | Dec 31, 2025 09:00 → Jan 1, 2026 04:00 | 19 h |
| Test | 2,167 | 12 / 12 | 15 | Aug 31, 2026 02:00 → Aug 31 18:00 | 16 h |

A positive prediction matches an episode only when its exact target time falls inside that episode. The evaluation reconstructs the available station timeline from current and shifted observations, groups consecutive unhealthy hours and confirms onset using the preceding hour. Missing observations can split runs. The episode CSV includes only runs with at least one eligible positive target. The August onset precedes the first eligible positive target on September 1. Estimated issue time is the end of the input hour, assuming immediate reporting. Data delays could shorten these leads.

Seven of the 15 false flags targeted September 1 from 17:00 through 23:00, after the observed episode ended. They count as seven erroneous hourly forecasts. The remaining eight targeted September 28, October 15, October 22 and November 3.

### Longer horizons

The 48-hour vote produced 70 false hours and the 72-hour vote produced 80, each over 2,167 test rows. Neither horizon had an unhealthy target in this sample. Detection and advance warning at those horizons remain unverified.

## Reading the exports

- **alert_metrics.csv** contains 105 rows covering seven methods, three horizons and five reporting groups. Validation pooled combines all three validation windows. Exclude the pooled rows when summing individual folds. Recall = hits / unhealthy targets. Precision = hits / flags. False-positive rate = false hours / non-unhealthy targets. Warning F1 = 2 × hits / (2 × hits + false hours + misses). This measures the positive class. Earlier three-class macro F1 averages three separate class scores. Blank ratios indicate zero denominators.
- **alert_predictions.csv** contains 25,923 timestamped records. The unhealthy column is observed truth. Each method column is a 0/1 flag. Issue and target timestamps mark the beginning of each hourly interval. Each false hour counts once even when consecutive flags would be displayed as a single notification.
- **alert_episodes.csv** records first matching issue time at hour close, onset confirmation, lead and advance detection. Negative lead indicates a late first signal. Blank lead means there was no matching flag or the onset could not be confirmed.

## Decision and limits

For the prototype, prioritize evaluating the 24-hour majority flag. Its pooled validation recall was 46.67% and precision was 7.75%. The test precision was 44.44%, with a 0.70% false-positive rate. These estimates vary substantially across events. The team had already examined September and selected the three voters after earlier comparisons. The original hourly table also uses interpolation and requires valid targets at every horizon. A prospective check needs later independent episodes, features genuinely available at issue time, and a defined limit for acceptable false warnings. No public warning performance has been established.


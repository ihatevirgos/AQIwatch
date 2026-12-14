# AQI Watch

**PM2.5 risk forecasts and an experimental 24-hour warning for Ortigas, Mandaluyong City**

The historical replay displays Logistic Regression forecasts for 24, 48 and 72 hours ahead. Decision Tree is the other primary classifier. Persistence assumes the current category continues. The separate warning requires at least two unhealthy votes from Linear SVM, Nearest Centroid and LightGBM.

The original six DENR categories are retained for description. The modeled target is the trailing 24-hour PM2.5 average at the target hour, using at least 18 usable hours. The three classes are Good (≤25 µg/m³), Fair (>25 through 35) and Unhealthy or worse (>35). Each forecast describes one target hour. The application displays saved predictions and has no live station feed.

> **Disclaimer.** AQI Watch is an unofficial student research project. It is not an official air quality forecast and does not replace DENR-EMB, PAGASA or local government advisories, and it is not medical advice. Its single low-cost sensor read on average 11.8 µg/m³ lower than the reference-grade Manila monitor over 475 days (r = 0.61).

## Data sources

| Source | What | Access |
|---|---|---|
| [OpenAQ v3](https://openaq.org) | Hourly PM2.5 at the Ortigas station | API key (free) |
| [Open-Meteo archive](https://open-meteo.com) | Temperature, humidity, wind, rainfall | No key |
| [OpenStreetMap / Overpass](https://overpass-api.de) | Roads, industrial areas, fuel stations, bus stops near the station | No key |
| Generated | Hour, weekday, rush-hour period, PH holidays, season | — |

Risk categories use the DENR PM2.5 breakpoints (DAO 2020-14, 24-hour average).

OpenStreetMap counts describe the site. They are constant at one station and were excluded from the 23 inputs.

## Reproduce the December 2026 snapshot

Use Google Colab. Add the shared AQI_Watch folder as a shortcut under My Drive. Keep station data and generated outputs in Drive. The dataset spans 14 August 2024 through 23 November 2026. The calendar contains 19,968 hours. Of 10,834 eligible issue hours, 8,634 were used for training, 33 were excluded by the 72-hour gap, and 2,167 formed the test set.

1. **Preparation.** Use the existing data/model_ready_hourly.csv, data/model_features.json and data/merged_hourly_full.csv. To reproduce preparation from saved inputs, use AQI_Watch_Ortigas_EDA_Merge.ipynb with USE_SAVED_TABLES = True. Only fresh retrieval requires an OpenAQ key. Interpolation_Check.ipynb audits short gaps.
2. **Primary evaluation.** Run notebooks/AQI_Watch_Evaluation.ipynb. It includes the persistence and training steps from AQI_Watch_Modeling.ipynb and AQI_Watch_Model_Training.ipynb. It exports evaluation tables, replay_forecasts.csv and feature_rankings.csv under evaluation/.
3. **Third voter.** Run notebooks/AQI_Watch_Boosting_RBF.ipynb to generate four_models/four_models_predictions.csv. Keep this hourly file for the next step.
4. **Warnings.** Run notebooks/AQI_Watch_Ensemble_Binary.ipynb to generate the metrics, predictions and episode tables in ensemble_binary/. The notebook fits Linear SVM and Nearest Centroid and joins LightGBM predictions by period, horizon and timestamp.
5. **Offline demo.** Download the current data/model_ready_hourly.csv, evaluation/replay_forecasts.csv and ensemble_binary/alert_predictions.csv to their corresponding folders under AQI_Watch on your computer. Run `python app/build_demo.py "PATH_TO_AQI_Watch"` from the repository root with Python 3.10+. Open the resulting AQI-Watch.html in a browser. The builder verifies the presentation snapshot before creating the replay. For different data, review the dates, checks and fixed results in the template first.

6. **Refresh to today.** Run `python app/refresh_forecast.py .` from the repository root. It needs `OPENAQ_API_KEY` in the environment or in notebooks/.env. The script fetches PM2.5 and weather recorded since the snapshot and applies the same cleaning, 3-hour interpolation limit and features. It retrains the evaluated Logistic Regression models and stops unless they reproduce replay_forecasts.csv. It then writes data/recorded_hourly.csv and evaluation/latest_forecasts.csv. The Streamlit calendar shows recorded daily PM2.5, followed by the latest 24, 48 and 72-hour forecast as dashed squares.

## Additional experiments

- AQI_Watch_Alternative_Models.ipynb and AQI_Watch_Five_More_Models.ipynb document the additional classifier comparisons. They can run independently on the prepared inputs.
- AQI_Watch_Episode_Replay.ipynb evaluates earlier weekly splits. See docs/AQI_Watch_Episode_Check.md for the distinction between measured votes and possible outcomes.
- See docs/AQI_Watch_Experiment_Log.md for the vote, binary experiments and metric definitions. The data dictionary and documentation guide are in docs/.

## Interpreting results

At 24 hours, Logistic Regression had 94.46% accuracy and missed all 12 unhealthy targets. The separate ensemble flagged all 12 and produced 15 false-alert hours. These 12 targets belonged to one episode. The ensemble detected 21 of 45 unhealthy validation targets and generated 250 false-alert hours. Zero unhealthy targets at 48 and 72 hours make recall undefined. The ensemble was chosen after examining the test event. Its performance on future episodes is unknown.

## Team workflow

Coordinate shared notebook edits, clear outputs before committing, and document changes to the experiment. Keep credentials, raw data, exported CSVs and the generated HTML containing station records outside Git.

# AQI Watch | Additional episode check
**13 December 2026 · Ortigas · 24-hour unhealthy flag**

## Findings

The original result did not hold in a historical replay with shorter training histories. The three-model majority must miss at least 33 of 38 unhealthy target hours. The same direction of improvement in false alarms is uncertain. A separate prospective test still requires later observations.

| Measure | Original test | Earlier weekly replay |
|---|---:|---:|
| Scored forecasts | 2,167 | 2,013 |
| Unhealthy targets | 12 | 38 |
| Majority hits | 12 | 2 to 5 |
| Recall | 100% | 5.26% to 13.16% |
| False-alert hours | 15 | 123 to 248 |
| False-positive rate | 0.70% | 6.23% to 12.56% |
| Linear SVM false-alert hours | 49 | 147 |
| Scorable episodes warned | 1 of 1 | 1 to 2 of 3 |

The minimum 123 false-alert hours give a maximum reduction of 16.3% versus the SVM's 147 in the replay. The original reduction was 69.4%. The replay could also have produced more false alarms than the SVM. These ranges describe exactly what is possible with a missing third vote. They are not statistical confidence intervals.

## Episode audit

| Start of episode in Manila | Eligible unhealthy targets | SVM hits | Centroid hits | Majority hits | Interpretation |
|---|---:|---:|---:|---:|---|
| 1 Sep 2024, 13:00 | 5 | 2 | 2 | 2 | Both agree on the same two hours. The first matching signal could have arrived 20 hours before onset if readings were available at hour close. |
| 4 Oct 2024, 06:00 | 10 | 0 | 3 | 0 to 3 | The third vote decides three target hours. |
| 10 Oct 2024, 01:00 | 23 | 0 | 0 | 0 | Neither voter signaled for any unhealthy target. |

Sensitivity check: refitting and scoring only rows with a directly measured current PM2.5 value left 1,670 forecasts, 29 unhealthy targets and zero to three possible hits. Both September hits disappeared. This changes both the training and evaluation populations. It does not isolate the cause or remove all possible leakage in other fields.

## Data availability

The final original 24-hour target was November 3, 2026 at 05:00. In the station export through November 24 at 05:00, 292 of the subsequent 504 hourly slots had a usable retrospective label. All 292 were Good or Fair. The 212 missing labels leave conditions unknown. This is a coverage check only. No later episode with verified unhealthy targets was available for a prospective evaluation.

The raw record contained ten observed runs. Two August 2024 events preceded sufficient training history. September 7, 2024 and April 20, 2026 had no eligible 24-hour targets in the model-ready table. The two New Year episodes and the August 2026 episode had already been evaluated. The remaining three were used here. The original project had used those dates for training, so this replay tests earlier fits against later observations within each week. It cannot independently validate the final fitted models.

## Method and change log

- Kept the 23 original inputs, exact 24-hour target, three-class models and two-of-three unhealthy vote. Used the previous fixed SVM and centroid settings. The original 2026 test remains the reference.
- Added expanding weekly evaluation blocks ending immediately before the first original validation issue on December 7, 2024 at 04:00. Training rows must be more than 72 hours before the block. Skip blocks without training examples for every class. Fit all normalization statistics on earlier rows. The earliest scored hour was August 25, 2024 at 01:00. The final one was December 7 at 03:00. Smaller training sets and different event conditions may both affect performance.
- Used current and shifted station labels to identify consecutive observed unhealthy periods. A matching flag must target an unhealthy hour. Issue time is the close of the input hour. Historical interpolation may use later readings, so potential lead times require caution.
- The previous LightGBM export starts in December 2024. The local environment lacked LightGBM for earlier fits. For each row, two yes votes guarantee a flag and two no votes rule one out. Disagreement leaves the vote unresolved. Summing the guaranteed and possible flags separately within the positive and negative groups gives the bounds. The notebook includes the full LightGBM refit for Colab using the prior settings. No predictions from a later fit are substituted.
- For an independent follow-up, freeze the fitted pipelines and the voting rule before collecting additional outcomes. Log forecasts at issue time with inputs actually available then. Include quiet weeks and missing coverage. Compare false-alert hours and episode detection on the same eligible timestamps for SVM and the vote.

